"""Modele de prix v2 : pooling bayesien partiel + quantiles P10/P50/P90.

En PARALLELE de la cascade estimate_card (wiki_api.py) : il ne remplace rien
tant que le backtest walk-forward (backtest_prix.py) n'a pas prouve qu'il
battait les baselines sur les vraies ventes.

Principe (rapport fiabilite 2026-12-02) : les cartes pauvres en ventes partent
du prior de leur rarete (empirical Bayes), le poids des ventes propres de la
carte augmente automatiquement avec leur precision, et la sortie est une
fourchette honnete (P10/P50/P90), jamais un point unique.
"""
import math

from wiki_api import HALF_LIFE_DAYS, parse_iso

Z90 = 1.2816      # quantiles 10 % / 90 % de la loi normale
K_PRIOR = 2.0     # force du prior, en "ventes equivalentes"
SD_MIN = 0.15     # dispersion minimale en log-prix (au moins +-15 % autour de P50)


def _w(age_days, half_life):
    return 0.5 ** (max(age_days, 0.0) / half_life)


def _ecart(vs, m):
    if len(vs) < 2:
        return 0.0
    return math.sqrt(sum((v - m) ** 2 for v in vs) / (len(vs) - 1))


def priors_depuis(logs_par_rarete, tous_les_logs):
    """Construit les priors par rarete a partir de listes de log-prix.
    En backtest on ne passe QUE les ventes anterieures a t (zero look-ahead)."""
    gmean = sum(tous_les_logs) / len(tous_les_logs)
    gstd = max(_ecart(tous_les_logs, gmean), 0.25)
    priors = {}
    for rarete, vs in logs_par_rarete.items():
        m = sum(vs) / len(vs)
        priors[rarete] = {"mean": m, "std": max(_ecart(vs, m), SD_MIN), "n": len(vs)}
    return {"priors": priors, "global": {"mean": gmean, "std": gstd},
            "k": K_PRIOR, "z": Z90, "half_life": HALF_LIFE_DAYS}


def entrainer(db):
    """Priors sur TOUTES les ventes connues (usage production, hors backtest)."""
    rows = db.execute("SELECT rarity, final_price FROM sales_cache "
                      "WHERE final_price IS NOT NULL AND final_price > 0").fetchall()
    logs = {}
    for rarete, price in rows:
        logs.setdefault(rarete or "?", []).append(math.log(max(price, 0.5)))
    tous = [v for vs in logs.values() for v in vs]
    if not tous:
        return None
    return priors_depuis(logs, tous)


def predict(prior, hist_carte, rarete, t):
    """Fourchette de prix a l'instant t.
    hist_carte = [(datetime, prix)] des ventes ANTERIEURES a t (le backtest
    garantit zero look-ahead ; en production, predict_db filtre par SQL).
    Retourne {p10, p50, p90, n, w_eff, source}."""
    p = prior["priors"].get(rarete) or prior["global"]
    half_life = prior.get("half_life", HALF_LIFE_DAYS)
    if hist_carte:
        pairs = [(price, _w((t - s).total_seconds() / 86400.0, half_life))
                 for s, price in hist_carte]
        if len(pairs) >= 5:
            ps = sorted(pp for pp, _ in pairs)
            q1, q3 = ps[len(ps) // 4], ps[(3 * len(ps)) // 4]
            iqr = q3 - q1
            kept = [(pp, w) for pp, w in pairs if q1 - 1.5 * iqr <= pp <= q3 + 1.5 * iqr]
            if kept:
                pairs = kept
        w_eff = sum(w for _, w in pairs)
        logs = [math.log(max(pp, 0.5)) for pp, _ in pairs]
        m_log = sum(math.log(max(pp, 0.5)) * w for pp, w in pairs) / w_eff
        card_sd = _ecart(logs, sum(logs) / len(logs)) if len(logs) >= 5 else p["std"]
        k, z = prior["k"], prior["z"]
        post_mean = (w_eff * m_log + k * p["mean"]) / (w_eff + k)
        sd_post = max((w_eff * max(card_sd, SD_MIN) + k * p["std"]) / (w_eff + k), SD_MIN)
        return {"p10": math.exp(post_mean - z * sd_post), "p50": math.exp(post_mean),
                "p90": math.exp(post_mean + z * sd_post),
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
        rows = db.execute("SELECT final_price, settled_at FROM sales_cache "
                          "WHERE card_id=? AND final_price > 0 ORDER BY settled_at",
                          (card_id,)).fetchall()
    else:
        rows = db.execute("SELECT final_price, settled_at FROM sales_cache "
                          "WHERE card_id=? AND final_price > 0 AND settled_at < ? "
                          "ORDER BY settled_at", (card_id, t.isoformat())).fetchall()
    hist = [(parse_iso(s or ""), float(pp)) for pp, s in rows if parse_iso(s or "")]
    return predict(model, hist, rarete, t)
