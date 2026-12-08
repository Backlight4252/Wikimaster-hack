"""Phase A : historique de prix reel par carte (price-history).
Lecture seule. Resumable : relance = reprise. Cartes probees < 7 j ignorees."""
import random
import time
from datetime import datetime, timedelta, timezone

from wiki_api import api_get, connect_db, log, make_session

PAUSE = (0.5, 1.2)
PROBE_TTL_J = 7


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def sources_ids(db):
    ids = {}
    for t in ("collection_analytics", "estimates", "sales_cache"):
        try:
            cols = [c[1] for c in db.execute("PRAGMA table_info(" + t + ")")]
            if "card_id" not in cols:
                print(" ", t, ": pas de colonne card_id, ignore")
                continue
            rows = db.execute("SELECT DISTINCT card_id FROM " + t
                              + " WHERE card_id IS NOT NULL AND card_id != ''").fetchall()
            for (cid,) in rows:
                ids.setdefault(cid, set()).add(t)
        except Exception as e:
            print(" ", t, ": erreur", e)
    return ids


def main():
    db = connect_db()
    db.execute("""CREATE TABLE IF NOT EXISTS price_history(
        card_id TEXT, rarity TEXT, bucket TEXT, start TEXT,
        avg REAL, min REAL, max REAL, count INTEGER, computed_at TEXT,
        PRIMARY KEY(card_id, rarity, bucket, start))""")
    db.execute("""CREATE TABLE IF NOT EXISTS price_probe(
        card_id TEXT PRIMARY KEY, probed_at TEXT, has_data INTEGER)""")
    db.commit()

    ids = sources_ids(db)
    print("cartes candidates :", len(ids))
    print("duree estimee ~", len(ids) * 3 // 60, "min (Ctrl+C possible, relance = reprise)\n")

    session = make_session()
    lim = (datetime.now(timezone.utc) - timedelta(days=PROBE_TTL_J)).isoformat()
    deja = {r[0] for r in db.execute("SELECT card_id FROM price_probe WHERE probed_at >= ?", (lim,))}
    todo = [c for c in sorted(ids) if c not in deja]
    print("a sonder :", len(todo), "| deja recentes :", len(deja))

    ok = vide = 0
    for i, cid in enumerate(todo, 1):
        res = api_get(session, "/api/marketplace/cards/" + cid + "/price-history")
        if res is None:
            print("!! Session expiree : python refresh_cookie.py puis relance.")
            log("history_stopped", done=i - 1)
            return
        by = (res or {}).get("by_rarity") or {}
        comp = (res or {}).get("computed_at") or ""
        n = 0
        for rarity, buckets in by.items():
            if not isinstance(buckets, dict):
                continue
            for bucket in ("weekly", "monthly"):
                for row in buckets.get(bucket) or []:
                    db.execute("INSERT OR REPLACE INTO price_history VALUES(?,?,?,?,?,?,?,?,?)",
                               (cid, rarity, bucket, row.get("start"), row.get("avg"),
                                row.get("min"), row.get("max"), row.get("count"), comp))
                    n += 1
        db.execute("INSERT OR REPLACE INTO price_probe VALUES(?,?,?)",
                   (cid, now_iso(), 1 if n else 0))
        db.commit()
        ok += 1 if n else 0
        vide += 0 if n else 1
        if i % 25 == 0 or i == len(todo):
            print("[" + str(i) + "/" + str(len(todo)) + "] avec donnees=" + str(ok) + " vides=" + str(vide))
        log("history_probe", done=i, total=len(todo), sales_rows=n)
        time.sleep(random.uniform(*PAUSE))

    print("\n=== termine :", ok, "cartes avec ventes reelles,", vide, "sans ===")
    top = db.execute("""SELECT card_id, rarity, COUNT(*) c FROM price_history
        WHERE bucket='weekly' GROUP BY card_id, rarity ORDER BY c DESC LIMIT 5""").fetchall()
    for cid, r, c in top:
        print(" ", cid[:8], r, "semaines de ventes :", c)
    print("\nsales_cache (colonnes, pour le branchement estimate) :")
    print([c[1] for c in db.execute("PRAGMA table_info(sales_cache)")])
    log("history_done", with_data=ok, empty=vide)


if __name__ == "__main__":
    main()
