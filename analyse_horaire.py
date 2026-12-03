"""Analyse horaire des ventes : a quelle heure (UTC et France) partent les cartes ?
Lit sales_cache (bot.db), affiche un histogramme par heure + prix moyen, et designe
les heures chaudes. Lecture seule, aucun appel reseau.
Tourne aussi en arriere-plan (chaine 6 h du lanceur) : le rapport est ecrit dans
analyse_horaire.log + log.jsonl (event horaire_resume), sans attente clavier."""
import sqlite3
import sys
from collections import defaultdict
from datetime import datetime, timezone, timedelta

DB = "bot.db"
LOG = "analyse_horaire.log"
FR_TZ = timezone(timedelta(hours=1))  # hiver ; l'ete ce sera +2


def main():
    lignes = []
    out = lignes.append
    db = sqlite3.connect(DB)
    cols = [c[1] for c in db.execute("PRAGMA table_info(sales_cache)")]
    filtre = "AND source='live'" if "source" in cols else ""
    rows = db.execute("SELECT final_price, settled_at, rarity FROM sales_cache "
                      "WHERE settled_at IS NOT NULL AND final_price IS NOT NULL "
                      + filtre).fetchall()
    db.close()
    chaud = []
    total = 0
    if not rows:
        out("Aucune vente LIVE dans sales_cache (les ventes de la sonde price-history")
        out("sont exclues : leurs horaires sont artificiels, fixes a 12h UTC).")
        out("Relance analyse_marche.py : il alimente les ventes live a chaque scan.")
    else:
        utc = defaultdict(lambda: [0, 0.0])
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
            if rarity:
                rar[rarity][h] += 1
        total = sum(v[0] for v in utc.values())
        out("=== ANALYSE HORAIRE DES VENTES (" + str(total) + " ventes LIVE uniquement) ===")
        out("(exclut les ventes de la sonde price-history, horaires artificiels)")
        out("")
        out(" heure UTC | ventes | % | prix moyen | graphique")
        mx = max(v[0] for v in utc.values()) or 1
        for h in range(24):
            n, s = utc.get(h, [0, 0.0])
            if not n:
                out("    " + str(h).rjust(2) + "     |      0 |  0 |          - |")
                continue
            bar = "#" * round(40 * n / mx)
            out("    " + str(h).rjust(2) + "     | " + str(n).rjust(5) + " | "
                + str(round(100 * n / total)).rjust(2) + " | "
                + str(round(s / n, 1)).rjust(9) + " | " + bar)
        out("")
        chaud = sorted(utc.items(), key=lambda kv: -kv[1][0])[:3]
        out("Heures chaudes (UTC) : " + ", ".join(str(h) + "h (" + str(v[0]) + " ventes)" for h, v in chaud))
        out("En heure France (hiver, UTC+1) : " + ", ".join(str((h + 1) % 24) + "h" for h, _ in chaud))
        out("")
        out("Par rarete, heures les plus actives :")
        for r, hh in sorted(rar.items(), key=lambda kv: -sum(kv[1].values())):
            best = sorted(hh.items(), key=lambda kv: -kv[1])[:2]
            out("  " + r.ljust(4) + " : " + ", ".join(str(h) + "h UTC (" + str(n) + ")" for h, n in best))
        out("")
        out("Conseil : lister plutot juste AVANT les heures chaudes (durations courtes 10-30 min).")
        if total < 30:
            out("NB : moins de 30 ventes live -> profil horaire non significatif, on attend.")
        out("=== FIN ===")
    texte = "\n".join(lignes)
    print(texte)
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("\n===== " + datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
                    + " UTC =====\n" + texte + "\n")
        import wiki_api
        wiki_api.log("horaire_resume", ventes=total,
                     heures_chaudes=",".join(str(h) + "h" for h, _ in chaud))
    except Exception as e:
        print("log impossible : " + str(e))
    try:
        if sys.stdin.isatty():
            input("Appuie sur Entree pour fermer...")
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
