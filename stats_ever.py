"""Stats_ever - cumuls "depuis toujours" du bot et snapshot quotidien.

Repond aux questions : combien de cartes tirees, combien vendues, combien le
bot a fait gagner, et comment ca se compare a une utilisation normale (sans
bot : solde fige au depart, aucun gain).

Sources (lecture seule) :
  - log.jsonl        : card_pulled (tirages), sale_settled resultat=vendu
  - bot.db flux_wb   : wb entrants/sortants CONFIRMES par le serveur
  - bot.db collection_value_history : valeur estimee de la collection
  - dernier tresorie_ok : solde actuel

Ecrit UNE ligne par jour dans la table stats_ever (bot.db), ecrasee si le
jour est deja passe : l'historique s'accumule pour comparer les jours entre
eux et voir la tendance. Aucune ecriture distante, aucun POST.

Usage :
  python stats_ever.py          -> rapport + snapshot du jour
  python stats_ever.py silencieux -> snapshot seul (pour la chaine)
"""
import json
import sqlite3
import sys
import time
from datetime import datetime, timezone

import wiki_api as w

DEPART_WB = 100.0          # solde de depart sans bot (baseline "normal")
NOTE_FLUX = ("wb confirmes serveur depuis l'activation du flux (02/12) : "
             "les ventes anterieures ne sont pas dans le total")

TABLE_SQL = ("CREATE TABLE IF NOT EXISTS stats_ever("
             "jour TEXT PRIMARY KEY, tirees INTEGER, vendues INTEGER,"
             " wb_ventes REAL, wb_achats REAL, gain_net REAL,"
             " solde REAL, patrimoine REAL, maj TEXT)")


def charger_log():
    """Compteurs cumules depuis log.jsonl (le log le plus ancien du projet)."""
    tirees = vendues = 0
    wb_ventes_log = 0.0
    solde = None
    premier_ts = dernier_ts = None
    try:
        with open(w.LOG_FILE, encoding="utf-8") as f:
            for ligne in f:
                try:
                    d = json.loads(ligne)
                except Exception:
                    continue
                e = d.get("event")
                ts = d.get("ts")
                if ts:
                    if premier_ts is None:
                        premier_ts = ts
                    dernier_ts = ts
                if e == "card_pulled":
                    tirees += 1
                elif e == "sale_settled" and d.get("resultat") == "vendu":
                    vendues += 1
                    try:
                        wb_ventes_log += float(d.get("final") or 0)
                    except (TypeError, ValueError):
                        pass
                elif e == "tresorie_ok" and d.get("solde") is not None:
                    solde = d.get("solde")
    except FileNotFoundError:
        pass
    return {"tirees": tirees, "vendues": vendues, "wb_ventes_log": wb_ventes_log,
            "solde": solde, "premier_ts": premier_ts, "dernier_ts": dernier_ts}


def charger_db():
    cnx = sqlite3.connect("file:" + w.DB_FILE + "?mode=ro", uri=True, timeout=5)
    flux = {t: (n, round(s or 0, 1)) for t, n, s in cnx.execute(
        "SELECT type_n, count(*), sum(montant) FROM flux_wb GROUP BY type_n").fetchall()}
    pat = None
    try:
        pat = cnx.execute("SELECT total FROM collection_value_history "
                          "ORDER BY snapshot_date DESC LIMIT 1").fetchone()
        pat = pat[0] if pat else None
    except Exception:
        pass
    cnx.close()
    wb_ventes = flux.get("vente", (0, 0.0))[1]
    wb_achats = sum(v[1] for t, v in flux.items() if v[1] < 0 or t in ("achat", "pack"))
    return {"wb_ventes": wb_ventes, "wb_achats": abs(wb_achats),
            "n_ventes_flux": flux.get("vente", (0, 0))[0],
            "n_achats_flux": flux.get("achat", (0, 0))[0], "patrimoine": pat}


def snapshot(db, jour, s):
    db.execute(TABLE_SQL)
    db.execute("INSERT OR REPLACE INTO stats_ever(jour, tirees, vendues, wb_ventes,"
               " wb_achats, gain_net, solde, patrimoine, maj) VALUES(?,?,?,?,?,?,?,?,?)",
               (jour, s["tirees"], s["vendues"], s["wb_ventes"], s["wb_achats"],
                s["gain_net"], s["solde"], s["patrimoine"], w.now_iso()))
    db.commit()


def historique(db, limite=14):
    return db.execute("SELECT jour, tirees, vendues, gain_net, solde, patrimoine "
                      "FROM stats_ever ORDER BY jour DESC LIMIT ?", (limite,)).fetchall()


def rapport(s, hist=()):
    j = s["jours"] or 1
    print("═" * 62)
    print("DEPUIS TOUJOURS (debut du log : %s)" % (s["premier_ts"] or "?")[:10])
    print("  Cartes tirees (packs)   : %d" % s["tirees"])
    print("  Cartes vendues          : %d confirmees serveur (%d vues dans le log local)"
          % (s["n_ventes_flux"], s["vendues"]))
    print("  WB gagnes (ventes)      : %+.1f" % s["wb_ventes"])
    print("  WB depenses (achats)    : -%.1f" % s["wb_achats"])
    print("  GAIN NET                : %+.1f wb" % s["gain_net"])
    print("  Solde actuel            : %s wb" % s["solde"])
    print("  Patrimoine (collection) : %s wb" % s["patrimoine"])
    print("  Rythme                  : %.1f cartes tirees/j, %.1f vendues/j,"
          " %+.1f wb/j" % (s["tirees"] / j, s["n_ventes_flux"] / j, s["gain_net"] / j))
    print()
    print("COMPARAISON avec une utilisation normale (sans bot) :")
    print("  sans bot : solde fige a %.0f wb, 0 tirage, 0 vente, gain 0" % DEPART_WB)
    print("  avec bot : %+.1f wb de flux net + collection estimee %s wb" %
          (s["gain_net"], s["patrimoine"]))
    print("  -> le bot a rapporte l'equivalent de x%.1f le solde de depart"
          % (s["gain_net"] / DEPART_WB))
    if hist:
        print()
        print("HISTORIQUE (jour | tirees | vendues | gain net | solde | patrimoine) :")
        for h in hist:
            print("  %s | %5d | %5d | %8.1f | %7s | %8s" % h)
    print("═" * 62)


def calculer():
    log = charger_log()
    dbd = charger_db()
    jours = None
    if log["premier_ts"]:
        try:
            t0 = datetime.fromisoformat(log["premier_ts"])
            jours = max(1.0, (time.time() - t0.timestamp()) / 86400.0)
        except ValueError:
            pass
    gain_net = round(dbd["wb_ventes"] - dbd["wb_achats"], 1)
    return {"tirees": log["tirees"], "vendues": log["vendues"],
            "wb_ventes": dbd["wb_ventes"], "wb_achats": dbd["wb_achats"],
            "gain_net": gain_net, "solde": log["solde"],
            "patrimoine": dbd["patrimoine"], "jours": jours,
            "premier_ts": log["premier_ts"], "dernier_ts": log["dernier_ts"],
            "n_ventes_flux": dbd["n_ventes_flux"], "n_achats_flux": dbd["n_achats_flux"],
            "wb_ventes_log": log["wb_ventes_log"]}


def main():
    silencieux = len(sys.argv) > 1 and sys.argv[1] == "silencieux"
    s = calculer()
    jour = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    db = w.connect_db()
    snapshot(db, jour, s)
    hist = historique(db)
    db.close()
    w.log("stats_ever", jour=jour, tirees=s["tirees"], vendues=s["vendues"],
          gain_net=s["gain_net"], solde=s["solde"], patrimoine=s["patrimoine"],
          note=NOTE_FLUX)
    if not silencieux:
        rapport(s, hist)


if __name__ == "__main__":
    main()
