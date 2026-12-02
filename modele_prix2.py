"""Modele de prix v2 (P3) : pooling bayesien partiel + tendance + quantiles.

En PARALLELE de la cascade estimate_card (wiki_api.py) : il ne remplace rien
tant que le backtest walk-forward (backtest_prix.py) n'a pas prouve qu'il
battait les baselines sur les vraies ventes.

Principe (rapport fiabilite 2026-12-02) : les cartes pauvres en ventes partent
du prior de leur rarete (empirical Bayes), le poids des ventes propres de la
carte augmente automatiquement avec leur precision, et la sortie est une
fourchette honnete (P10/P50/P90), jamais un point unique.

P3 (lecons du backtest reel 1660 ventes, MAPE pooling 175.9 % vs cascade 125.6 %) :
  1. tendance (comme la cascade) : les 2 ventes les plus recentes vs les 2 plus
     anciennes, clamp 0.85-1.20, appliquee en log-space (decale P10/P50/P90) ;
  2. prior sur une fenetre de 30 jours au lieu de all-time (les vieux prix ne
     doivent pas fixer le niveau du marche d'aujourd'hui) ;
  3. K adaptatif : une carte stable et distinctive (faible dispersion propre)
     est moins tiree vers la moyenne de sa rarete ; une carte tres disperee l'est
     davantage. Le defaut (dispersion carte = dispersion rarete) reste K_PRIOR.
"""
import math

from wiki_api import HALF_LIFE_DAYS, parse_iso

Z90 = 1.2816        # quantiles 10 % / 90 % de la loi normale
K_PRIOR = 2.0       # force de base du prior, en "ventes equivalentes"
RATIO_MIN = 0.25    # k adaptatif : borne basse du ratio de dispersions
RATIO_MAX = 3.0     # k adaptatif : borne haute du ratio de dispersions
SD_MIN = 0.15       # dispersion minimale en log-prix (au moins +-15 % autour de P50)
FENETRE_JOURS = 30.0  # le prior ne voit que les ventes des 30 derniers jours


def _w(age_days, half_life):
    return 0.5 ** (max(age_days, 0.0) / half_life)


def _ecart(vs, m):
    if len(vs) < 2:
        return 0.0
    return math.sqrt(sum((v - m) ** 2 for v in vs) / (len(vs) - 1))


def priors_depuis(ventes, t_ref):
    """Construit les priors par rarete. ventes = [(datetime, rarete, log_prix)],
    t_ref = instant de reference. Seules les ventes de la fenetre FENETRE_JOURS
    avant t_ref servent au prior (zero look-ahead) ; si la fenetre est trop
    pauvre (< 20 ventes), on retombe sur tout l'historique passe."""
    ages = [(t_ref - v[0]).total_seconds() / 86400.0 for v in ventes]
    recents = [v for v, a in zip(ventes, ages) if 0.0 <= a <= FENETRE_JOURS]
    base = recents if len(recents) >= 20 else ventes
    logs_par_rarete = {}
    for _, rarete, lp in base:
        logs_par_rarete.setdefault(rarete, []).append(lp)
    tous = [lp for _, _, lp in base]
    gmean = sum(tous) / len(tous)
    priors = {}
    for rarete, vs in logs_par_rarete.items():
        m = sum(vs) / len(vs)
        priors[rarete] = {"mean": m, "std": max(_ecart(vs, m), SD_MIN), "n": len(vs)}
    return {"priors": priors, "global": {"mean": gmean, "std": max(_ecart(tous, gmean), 0.25)},
            "z": Z90, "half_life": HALF_LIFE_DAYS,
            "k_base": K_PRIOR, "ratio_min": RATIO_MIN, "ratio_max": RATIO_MAX}


def entrainer(db):
    """Priors sur TOUTES les ventes connues, fenetre = 30 derniers jours
    (usage production, hors backtest)."""
    from datetime import datetime, timezone
    rows = db.execute("""SELECT rarity, final_price, settled_at FROM sales_cache
                      WHERE final_price IS NOT NULL AND final_price > 0
                      AND (source IS NULL OR source != 'price_history')""").fetchall()
    ventes = []
    for rarete, price, settled in rows:
        dt = parse_iso(settled or "")
        if dt is None:
            continue
        ventes.append((dt, rarete or "?", math.log(max(price, 0.5))))
    if not ventes:
        return None
    ventes.sort(key=lambda v: v[0])
    return priors_depuis(ventes, datetime.now(timezone.utc))


def predict(prior, hist_carte, rarete, t):
    """Fourchette de prix a l'instant t.
    hist_carte = [(datetime, prix)] des ventes ANTERIEURES a t, dans un ordre
    quelconque (trie ici). Le backtest garantit zero look-ahead ; en production,
    predict_db filtre par SQL.
    Retourne {p10, p50, p90, n, w_eff, source}."""
    p = prior["priors"].get(rarete) or prior["global"]
    half_life = prior.get("half_life", HALF_LIFE_DAYS)
    if hist_carte:
        tri = sorted(hist_carte, key=lambda e: e[0])
        pairs = [(dt, price, _w((t - dt).total_seconds() / 86400.0, half_life))
                 for dt, price in tri]
        if len(pairs) >= 5:
            ps = sorted(pp for _, pp, _ in pairs)
            q1, q3 = ps[len(ps) // 4], ps[(3 * len(ps)) // 4]
            iqr = q3 - q1
            kept = [(dt, pp, w) for dt, pp, w in pairs if q1 - 1.5 * iqr <= pp <= q3 + 1.5 * iqr]
            if kept:
                pairs = kept
        w_eff = sum(w for _, _, w in pairs)
        logs = [math.log(max(pp, 0.5)) for _, pp, _ in pairs]
        m_log = sum(math.log(max(pp, 0.5)) * w for _, pp, w in pairs) / w_eff
        card_sd = _ecart(logs, sum(logs) / len(logs)) if len(logs) >= 5 else p["std"]
        k_base = prior.get("k_base", K_PRIOR)
        ratio = max(prior.get("ratio_min", RATIO_MIN),
                    min(prior.get("ratio_max", RATIO_MAX), (card_sd / p["std"]) ** 2))
        k = k_base * ratio
        post_mean = (w_eff * m_log + k * p["mean"]) / (w_eff + k)
        trend = 1.0
        if len(pairs) >= 4:
            recent = sum(pp for _, pp, _ in pairs[-2:]) / 2.0
            old = sum(pp for _, pp, _ in pairs[:2]) / 2.0
            if old > 0:
                trend = max(0.85, min(1.20, recent / old))
        post_mean += math.log(trend)
        sd_post = max((w_eff * max(card_sd, SD_MIN) + k * p["std"]) / (w_eff + k), SD_MIN)
        return {"p10": math.exp(post_mean - prior["z"] * sd_post), "p50": math.exp(post_mean),
                "p90": math.exp(post_mean + prior["z"] * sd_post),
                "n": len(pairs), "w_eff": round(w_eff, 2), "source": "pooling"}
    sd = max(p["std"], SD_MIN)
    return {"p10": math.exp(p["mean"] - prior["z"] * sd), "p50": math.exp(p["mean"]),
            "p90": math.exp(p["mean"] + prior["z"] * sd),
            "n": 0, "w_eff": 0.0, "source": "prior(" + rarete + ")"}


def predict_db(model, db, card_id, rarete, t=None):
    """Adaptateur production : lit les ventes de la carte dans bot.db puis predict."""
    from datetime import datetime, timezone
    if t is None:
        t = datetime.now(timezone.utc)
        rows = db.execute("""SELECT final_price, settled_at FROM sales_cache
                          WHERE card_id=? AND final_price > 0
                          AND (source IS NULL OR source != 'price_history')
                          ORDER BY settled_at""", (card_id,)).fetchall()
    else:
        rows = db.execute("""SELECT final_price, settled_at FROM sales_cache
                          WHERE card_id=? AND final_price > 0 AND settled_at < ?
                          AND (source IS NULL OR source != 'price_history')
                          ORDER BY settled_at""", (card_id, t.isoformat())).fetchall()
    hist = [(parse_iso(s or ""), float(pp)) for pp, s in rows if parse_iso(s or "")]
    return predict(model, hist, rarete, t)
