"""Analyse horaire des ventes : a quelle heure (UTC et France) partent les cartes ?
Lit sales_cache (bot.db), affiche un histogramme par heure + prix moyen, et designe
les heures chaudes. Lecture seule, aucun appel reseau."""
import sqlite3
import sys
from collections import defaultdict
from datetime import datetime, timezone, timedelta

DB = "bot.db"
FR_TZ = timezone(timedelta(hours=1))  # hiver ; l'ete ce sera +2


def main():
    db = sqlite3.connect(DB)
    cols = [c[1] for c in db.execute("PRAGMA table_info(sales_cache)")]
    filtre = "AND source='live'" if "source" in cols else ""
    rows = db.execute("SELECT final_price, settled_at, rarity FROM sales_cache "
                      "WHERE settled_at IS NOT NULL AND final_price IS NOT NULL "
                      + filtre).fetchall()
    db.close()
    if not rows:
        print("Aucune vente LIVE dans sales_cache (les ventes de la sonde price-history")
        print("sont exclues : leurs horaires sont artificiels, fixes a 12h UTC).")
        print("Relance analyse_marche.py : il alimente les ventes live a chaque scan.")
        return
    utc = defaultdict(lambda: [0, 0.0])
    fr = defaultdict(int)
    rar = defaultdict(lambda: defaultdict(int))
    for price, settled, rarity in rows:
        try:
            dt = datetime.fromisoformat(str(settled).replace("Z", "+00:00"))
        except ValueError:
            continue
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        h = dt.astimezone(timezone.utc).hour
        utc[h][0] += 1
        utc[h][1] += float(price)
        fr[dt.astimezone(FR_TZ).hour] += 1
        if rarity:
            rar[rarity][h] += 1
    total = sum(v[0] for v in utc.values())
    print("=== ANALYSE HORAIRE DES VENTES (" + str(total) + " ventes LIVE uniquement) ===")
    print("(exclut les ventes de la sonde price-history, horaires artificiels)")
    print("")
    print(" heure UTC | ventes | % | prix moyen | graphique")
    mx = max(v[0] for v in utc.values()) or 1
    for h in range(24):
        n, s = utc.get(h, [0, 0.0])
        if not n:
            print("    " + str(h).rjust(2) + "     |      0 |  0 |          - |")
            continue
        bar = "#" * round(40 * n / mx)
        print("    " + str(h).rjust(2) + "     | " + str(n).rjust(5) + " | " + str(round(100 * n / total)).rjust(2) + " | "
              + str(round(s / n, 1)).rjust(9) + " | " + bar)
    print("")
    chaud = sorted(utc.items(), key=lambda kv: -kv[1][0])[:3]
    print("Heures chaudes (UTC) : " + ", ".join(str(h) + "h (" + str(v[0]) + " ventes)" for h, v in chaud))
    print("En heure France (hiver, UTC+1) : " + ", ".join(str((h + 1) % 24) + "h" for h, _ in chaud))
    print("")
    print("Par rarete, heures les plus actives :")
    for r, hh in sorted(rar.items(), key=lambda kv: -sum(kv[1].values())):
        best = sorted(hh.items(), key=lambda kv: -kv[1])[:2]
        print("  " + r.ljust(4) + " : " + ", ".join(str(h) + "h UTC (" + str(n) + ")" for h, n in best))
    print("")
    print("Conseil : lister plutot juste AVANT les heures chaudes (durations courtes 10-30 min).")
    print("=== FIN (copie-colle ce texte dans le chat) ===")
    input("Appuie sur Entree pour fermer...")


if __name__ == "__main__":
    sys.exit(main())
