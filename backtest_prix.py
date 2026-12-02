"""Backtest walk-forward chronologique : qui predit le mieux les vraies ventes ?

Pour chaque vente (carte c, instant t, prix p) du plus vieux au plus recent,
chaque modele predit en ne voyant QUE les donnees anterieures a t (zero
look-ahead : les historiques sont mis a jour APRES la prediction).

Modeles compares :
  1. baseline_derniere : dernier prix de vente connu de la carte
  2. baseline_rarete   : mediane ponderee des ventes de la rarete
  3. cascade           : replication fidele d'estimate_card (wiki_api.py) a t
  4. pooling           : modele_prix2.predict (P50 + fourchette P10-P90)

Metriques (rapport fiabilite 2026-12-02) : MAPE, erreur mediane, pinball P50,
couverture de l'intervalle P10-P90. Regle du jeu : le pooling doit battre les
baselines avant tout branchement dans estimate_card.

Lecture seule, aucun reseau. Usage : python backtest_prix.py [bot.db]
"""
import math
import sqlite3
import statistics
import sys

from wiki_api import ASK_DISCOUNT, HALF_LIFE_DAYS, RARITY_FLOOR, parse_iso

import modele_prix2

MIN_HISTO = 30      # ventes minimum avant la premiere evaluation
MIN_PRIX = 0.5      # les prix inferieurs sont traites comme du bruit


def _w(age_days):
    return 0.5 ** (max(age_days, 0.0) / HALF_LIFE_DAYS)


def charge(chemin):
    db = sqlite3.connect(chemin)
    rows = db.execute("SELECT card_id, rarity, final_price, settled_at, is_shiny "
                      "FROM sales_cache WHERE final_price IS NOT NULL AND final_price > 0 "
                      "AND settled_at IS NOT NULL").fetchall()
    db.close()
    ev = []
    for cid, rarete, price, settled, shiny in rows:
        t = parse_iso(settled or "")
        if t is None:
            continue
        ev.append((t, cid, rarete or "?", float(price), shiny or 0))
    ev.sort(key=lambda e: e[0])
    return ev


def med_ponderee(pairs):
    if not pairs:
        return None
    pairs = sorted(pairs)
    tot = sum(w for _, w in pairs)
    if tot <= 0:
        return None
    cum = 0.0
    for price, w in pairs:
        cum += w
        if cum >= tot / 2:
            return price
    return pairs[-1][0]


def cascade_a_t(hist_carte, hist_rarete, rarete, t):
    """Replication fidele de estimate_card a l'instant t (niveaux 1 -> 2 -> plancher).
    Le niveau hedonique est ignore : gate (conf 0.35 < 0.4) il ne conduit deja rien."""
    if hist_carte:
        pairs = [(price, _w((t - s).total_seconds() / 86400.0)) for s, price in hist_carte]
        if len(pairs) >= 5:
            ps = sorted(pp for pp, _ in pairs)
            q1, q3 = ps[len(ps) // 4], ps[(3 * len(ps)) // 4]
            iqr = q3 - q1
            kept = [(pp, w) for pp, w in pairs if q1 - 1.5 * iqr <= pp <= q3 + 1.5 * iqr]
            if kept:
                pairs = kept
        med = med_ponderee(pairs)
        if med:
            trend = 1.0
            if len(pairs) >= 4:
                rec = statistics.mean(pp for pp, _ in pairs[:2])
                old = statistics.mean(pp for pp, _ in pairs[-2:])
                if old > 0:
                    trend = max(0.85, min(1.20, rec / old))
            return med * trend
    fenetre = [(price, _w((t - s).total_seconds() / 86400.0))
               for s, price in hist_rarete if (t - s).total_seconds() <= 30 * 86400.0]
    med_r = med_ponderee(fenetre)
    if med_r:
        return med_r * ASK_DISCOUNT
    return RARITY_FLOOR.get(rarete, 5)


def main():
    chemin = sys.argv[1] if len(sys.argv) > 1 else "bot.db"
    ev = charge(chemin)
    if len(ev) < MIN_HISTO:
        print("Pas assez de ventes dans " + chemin + " (" + str(len(ev))
              + ") pour un backtest fiable.")
        return 1
    print("=== BACKTEST WALK-FORWARD : " + str(len(ev)) + " ventes rejouees dans l'ordre chronologique ===")
    noms = ("baseline_derniere", "baseline_rarete", "cascade", "pooling")
    res = {n: {"n": 0, "apes": [], "mae": 0.0, "cov": 0, "cov_n": 0} for n in noms}
    hist_carte, hist_rarete, logs_r = {}, {}, {}
    tous_logs = []
    modele = None
    for t, cid, rarete, price, shiny in ev:
        if modele is None and len(tous_logs) >= MIN_HISTO:
            modele = modele_prix2.priors_depuis(logs_r, tous_logs)
        if modele is not None:
            h = hist_carte.get(cid) or []
            lp = math.log(max(price, MIN_PRIX))
            q = modele_prix2.predict(modele, h, rarete, t)
            preds = {
                "baseline_derniere": h[-1][1] if h else None,
                "baseline_rarete": med_ponderee(
                    [(pp, _w((t - s).total_seconds() / 86400.0))
                     for s, pp in (hist_rarete.get(rarete) or [])]) or None,
                "cascade": cascade_a_t(h, hist_rarete.get(rarete) or [], rarete, t),
                "pooling": q["p50"],
            }
            for nom, pred in preds.items():
                if not pred or pred <= 0:
                    continue
                m = res[nom]
                m["n"] += 1
                m["apes"].append(abs(pred - price) / max(price, MIN_PRIX))
                m["mae"] += abs(price - pred)
                if nom == "pooling":
                    m["cov_n"] += 1
                    if q["p10"] <= price <= q["p90"]:
                        m["cov"] += 1
        hist_carte.setdefault(cid, []).append((t, price))
        hist_rarete.setdefault(rarete, []).append((t, price))
        lp = math.log(max(price, MIN_PRIX))
        logs_r.setdefault(rarete, []).append(lp)
        tous_logs.append(lp)

    print("")
    print("{:<20} {:>7} {:>9} {:>10} {:>12} {:>10}".format(
        "modele", "n_eval", "MAPE", "err. med.", "pinball P50", "couv. P10-P90"))
    for nom in noms:
        m = res[nom]
        if not m["n"]:
            print("{:<20} {:>7} {:>9} {:>10} {:>12} {:>10}".format(nom, 0, "-", "-", "-", "-"))
            continue
        m["apes"].sort()
        err_med = m["apes"][len(m["apes"]) // 2] * 100.0
        cov = "{:.1f}%".format(100.0 * m["cov"] / m["cov_n"]) if m["cov_n"] else "-"
        print("{:<20} {:>7} {:>8.1f}% {:>9.1f}% {:>12.2f} {:>10}".format(
            nom, m["n"], 100.0 * sum(m["apes"]) / m["n"], err_med, m["mae"] / m["n"], cov))

    evals = {n: res[n] for n in noms if res[n]["n"]}
    if "pooling" in evals and len(evals) > 1:
        mape_p = sum(evals["pooling"]["apes"]) / evals["pooling"]["n"]
        autres = {n: sum(m["apes"]) / m["n"] for n, m in evals.items() if n != "pooling"}
        meilleur = min(autres, key=autres.get)
        if mape_p < autres[meilleur]:
            print("")
            print("VERDICT : le pooling BAT tous les concurrents (MAPE {:.1f}% vs {:.1f}% pour {}).".format(
                100 * mape_p, 100 * autres[meilleur], meilleur))
            print("Prochaine etape (P3 du rapport) : features dynamiques, puis branchement P4.")
        else:
            print("")
            print("VERDICT : le pooling NE bat PAS encore {} (MAPE {:.1f}% vs {:.1f}%).".format(
                meilleur, 100 * mape_p, 100 * autres[meilleur]))
            print("La cascade actuelle reste en place. A rejouer quand il y aura plus de ventes.")
            print("Pistes : ajuster K_PRIOR, la demi-vie, ou ajouter le momentum pageviews (P3).")
    print("")
    print("=== FIN (copie-colle ce texte dans le chat) ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
