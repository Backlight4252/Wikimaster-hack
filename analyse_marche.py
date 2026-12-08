import math
import random
import sys
import time
from datetime import datetime, timedelta, timezone

from wiki_api import (api_get, check_stop, compute_market_state, connect_db,
                      estimate_card, instance_unique, log, make_session, now_iso,
                      start_watchdog,
                      auth_ko_recent, recharge_env, rarity_code, ENV,
                      parse_iso)

MIN_CONFIDENCE = 0.4
SCAN_PAGES = 6
COLLECTION_LIMIT = 50
LOOP_MIN, LOOP_MAX = 180, 300
# Plafond potentiel 60 pour les categories de sets encore en production
# (choix 07/12, recherche : risque de reimpression). Rempli quand on connait
# les categories actives, ex. SETS_EN_PRODUCTION="core set 2027".
SETS_EN_PRODUCTION = {s.strip().lower() for s in
                      (ENV.get("SETS_EN_PRODUCTION", "") or "").split(",") if s.strip()}
POTENTIEL_PLAFOND_PRODUCTION = 60.0

RARITY_PTS = {"C": 0.2, "PC": 0.4, "R": 0.6, "SR": 0.8, "UR": 0.9, "L": 1.0}


def ensure_tables(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS collection_analytics(
        card_id TEXT PRIMARY KEY, title TEXT, rarity TEXT, is_shiny INTEGER,
        atk INTEGER, def INTEGER, q_score REAL, pageviews INTEGER, category TEXT,
        copies INTEGER, first_seen TEXT, last_seen TEXT,
        est_first REAL, est_now REAL, conf REAL, source TEXT,
        potential REAL, recommendation TEXT, reason TEXT, updated_at TEXT);
    CREATE TABLE IF NOT EXISTS market_state_history(
        snapshot_date TEXT, rarity TEXT, is_shiny INTEGER, median REAL, n INTEGER,
        PRIMARY KEY(snapshot_date, rarity, is_shiny));
    CREATE TABLE IF NOT EXISTS collection_value_history(
        snapshot_date TEXT PRIMARY KEY, total REAL, n_cards INTEGER);
    CREATE TABLE IF NOT EXISTS pageviews_history(
        jour TEXT, card_id TEXT, pageviews INTEGER,
        PRIMARY KEY(jour, card_id));
    """)
    cols = [c[1] for c in db.execute("PRAGMA table_info(auctions_seen)")]
    for col in ("pageviews", "q_score"):
        if col not in cols:
            db.execute("ALTER TABLE auctions_seen ADD COLUMN " + col)
    db.commit()


# ---------------------------------------------------------------- marche

def upsert_auction(db, a):
    dur = None
    t0, t1 = parse_iso(a.get("created_at") or ""), parse_iso(a.get("end_at") or "")
    if t0 and t1:
        dur = (t1 - t0).total_seconds() / 60.0
    card = a.get("card") or {}
    db.execute("""INSERT INTO auctions_seen(auction_id, card_id, seller_id, rarity, is_shiny,
        base_amount, last_bid, duration_min, first_seen, last_seen, end_at, status, final_price, settled_at,
        pageviews, q_score)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(auction_id) DO UPDATE SET
            card_id=excluded.card_id, seller_id=excluded.seller_id, rarity=excluded.rarity,
            is_shiny=excluded.is_shiny, base_amount=excluded.base_amount, last_bid=excluded.last_bid,
            duration_min=excluded.duration_min, last_seen=excluded.last_seen, end_at=excluded.end_at,
            status=excluded.status, final_price=excluded.final_price, settled_at=excluded.settled_at,
            pageviews=excluded.pageviews, q_score=excluded.q_score""",
        (a.get("id"), a.get("card_id"), a.get("seller_id"),
         # rarete normalisee en code court ("Super Rare" -> "SR") : les cles
         # auctions_seen/market_state restent coherentes pour best_ask/market_floor
         rarity_code(a.get("snapshot_rarity") or a.get("rarity")), int(bool(a.get("is_shiny"))),
         a.get("base_amount"), a.get("current_bid"), dur,
         now_iso(), now_iso(), a.get("end_at"), a.get("status"),
         a.get("final_price"), a.get("settled_at"),
         card.get("pageviews"), card.get("q_score")))



def settle_if_done(db, a):
    price = a.get("final_price")
    if not price or not a.get("settled_at"):
        return
    db.execute("""INSERT OR IGNORE INTO sales_cache(sale_id, card_id, final_price, settled_at,
        rarity, is_shiny, fetched_at, source) VALUES(?,?,?,?,?,?,?,'live')""",
        (a.get("id"), a.get("card_id"), price, a.get("settled_at"),
         rarity_code(a.get("snapshot_rarity") or a.get("rarity")), int(bool(a.get("is_shiny"))), now_iso()))
    db.commit()


def market_scan(db, session):
    seen = 0
    for page in range(1, SCAN_PAGES + 1):
        res = api_get(session, "/api/marketplace", {"page": page, "limit": 50, "sort": "recent"})
        if not res:
            break
        for a in res.get("auctions") or []:
            upsert_auction(db, a)
            settle_if_done(db, a)
            seen += 1
        # commit par page (08/12) : sans lui la transaction d'ecriture restait
        # ouverte pendant l'api_get + sleep de la page suivante -> verrou tenu
        # tout le scan (scans lents ~2 min le 08/12 21:04/21:14/21:35 :
        # 'database is locked' chez ventes_auto (maj_auction_live) et le
        # panneau (do_validate, ecrire_solde) malgre busy_timeout 15 s)
        db.commit()
        if not res.get("hasMore"):
            break
        time.sleep(random.uniform(1.0, 2.0))
    db.commit()
    log("market_scan", listings=seen)


def ending_scan(db, session):
    pages = 0
    for page in range(1, 3):
        res = api_get(session, "/api/marketplace",
                      {"page": page, "limit": 50, "sort": "ending_soon"})
        if not res:
            log("ending_scan", note="sort ending_soon indisponible")
            return
        for a in res.get("auctions") or []:
            upsert_auction(db, a)
            settle_if_done(db, a)
            pages += 1
        # commit par page (08/12) : meme motif que market_scan, ne pas tenir
        # le verrou d'ecriture pendant l'api_get/sleep de la page suivante
        db.commit()
        if not res.get("hasMore"):
            break
        time.sleep(random.uniform(1.0, 2.0))
    db.commit()
    log("ending_scan", listings=pages)


def snapshot_market_state(db):
    today = datetime.now(timezone.utc).date().isoformat()
    for rarity, shiny, med, n in db.execute(
            "SELECT rarity, is_shiny, median, n FROM market_state").fetchall():
        db.execute("INSERT OR REPLACE INTO market_state_history(snapshot_date, rarity, is_shiny, median, n) "
                   "VALUES(?,?,?,?,?)", (today, rarity, shiny, med, n))
    db.commit()


# ------------------------------------------------------------- collection

def get_balance(session):
    res = api_get(session, "/api/wikibidous")
    if isinstance(res, dict):
        for k in ("balance", "wikibidous", "amount", "value"):
            if isinstance(res.get(k), (int, float)):
                return res[k]
    return None


def fetch_collection(session):
    """Retourne {"cards": [...], "complete": bool, "pages": int, "error": str|None}.
    'complete' = preuve de fin de pagination (page incomplete OU hasMore=False).
    Une erreur reseau en milieu de pagination rend le resultat INCOMPLET :
    l'appelant ne doit pas le traiter comme un inventaire valide."""
    cards, page = [], 0
    while True:
        res = api_get(session, "/api/my-collection", {"sort": "rarity", "page": page, "stats": 0})
        if not res:
            log("collection_incomplete", page=page, note="erreur reseau : import non termine")
            return {"cards": cards, "complete": False, "pages": page, "error": "network"}
        items = res if isinstance(res, list) else None
        if items is None:
            for key in ("cards", "items", "results", "collection", "data"):
                if isinstance(res.get(key), list):
                    items = res[key]
                    break
        if not items:
            keys = ",".join(sorted(res.keys())) if isinstance(res, dict) else type(res).__name__
            log("collection_shape_unexpected", keys=keys)
            return {"cards": cards, "complete": False, "pages": page,
                    "error": "shape_unexpected"}
        cards.extend(items)
        page += 1
        if len(items) < COLLECTION_LIMIT:
            return {"cards": cards, "complete": True, "pages": page, "error": None}
        if isinstance(res, dict) and res.get("hasMore") is False:
            return {"cards": cards, "complete": True, "pages": page, "error": None}
        time.sleep(random.uniform(1.0, 2.0))


def rarity_liquidity(db, rarity, shiny):
    row = db.execute("SELECT n FROM market_state WHERE rarity=? AND is_shiny=?",
                     (rarity, shiny)).fetchone()
    if not row:
        row = db.execute("SELECT n FROM market_state WHERE rarity=? AND is_shiny=0",
                         (rarity,)).fetchone()
    return min(1.0, (row[0] if row else 0) / 5.0)


def rarity_trend(db, rarity, shiny):
    now = datetime.now(timezone.utc)
    recent = db.execute("SELECT median FROM market_state_history WHERE snapshot_date>=? "
                        "AND rarity=? AND is_shiny=? ORDER BY snapshot_date DESC LIMIT 1",
                        ((now - timedelta(days=3)).date().isoformat(), rarity, shiny)).fetchone()
    old = db.execute("SELECT median FROM market_state_history WHERE snapshot_date<=? "
                     "AND rarity=? AND is_shiny=? ORDER BY snapshot_date DESC LIMIT 1",
                     ((now - timedelta(days=10)).date().isoformat(), rarity, shiny)).fetchone()
    if not recent or not old or not old[0]:
        return 0.5
    return max(0.0, min(1.0, 0.5 + (recent[0] - old[0]) / (2 * old[0])))


def _rarete_pop(db, rarity, shiny):
    """Rarete pop-ajustee (choix 07/12, recherche : population + velocite) :
    60 % sur la part de la rarete dans le VOLUME de ventes 30 j (une rarete qui
    vend peu = rare), 40 % sur les points de classe (RARITY_PTS, ancre stable).
    None si pas de donnees -> potential_score retombe sur RARITY_PTS."""
    try:
        tot = db.execute("SELECT COALESCE(SUM(n),0) FROM market_state").fetchone()[0]
        n_r = db.execute("SELECT COALESCE(SUM(n),0) FROM market_state WHERE rarity=?",
                         (rarity,)).fetchone()[0]
    except Exception:
        return None
    if tot <= 0:
        return None
    r_pop = max(0.0, 1.0 - (n_r / tot))
    return round(max(0.05, min(1.0, 0.6 * r_pop + 0.4 * RARITY_PTS.get(rarity_code(rarity), 0.3))), 2)


def potential_score(pv, q, rarity, shiny, liq, trend, rarity_pop=None):
    pv_score = min(1.0, math.log10(max(pv or 0, 0) + 1) / 4.0)
    q_s = min(1.0, (q or 0) / 100.0)
    # ponderations recherche (07/12) : pop 30 / rarete 25 / qualite 20 /
    # liquidite 15 / tendance 10 (avant 30/20/20/20/10)
    r = min(1.0, (rarity_pop if rarity_pop is not None
                  else RARITY_PTS.get(rarity_code(rarity), 0.3)) + (0.1 if shiny else 0.0))
    return round(100 * (0.30 * pv_score + 0.20 * q_s + 0.25 * r + 0.15 * liq + 0.10 * trend), 1)


def decide(est, conf, copies, potential, trend, liq, gain=None, prev=None, protegee=False):
    """Reco sans seuil de prix : on vend ce qui n'a plus de potentiel, on garde le reste.
    Choix 07/12 : bandes d'hysteresis ±5 (une carte qui passe 'sell' a 39 n'en
    sort qu'a 45), sortie echelonnee des doublons (1 maintenant, 2 a +50 %,
    3 a +100 %), lots pour le petit stock (< 10 wb) et deffausse des cartes
    sans interet (est <= 4 et rarete quasi invendable ; shiny et L/UR protegees)."""
    if est is None:
        return "hold", "no-data"
    if conf < MIN_CONFIDENCE:
        return "hold", "low-confidence"
    if est <= 4 and liq < 0.4 and not protegee:
        return "defausser", "sans-interet(est<=4, liq<2-ventes)"
    if copies > 1:
        palier = 1
        if gain is not None and gain >= 2.0:
            palier = 3
        elif gain is not None and gain >= 1.5:
            palier = 2
        return "sell", "doublon-echelonne(%d)" % palier
    if potential >= (65 if prev == "hold" else 70) and trend >= 0.55:
        return "hold", "strong-potential-rising"
    if potential < (45 if prev == "sell" else 40):
        return "sell", "low-potential"
    if est < 10:
        return "sell-lot", "petit-stock(<10wb)"
    return "watch", "watch-margin"


def _flat_card(e):
    if isinstance(e, dict) and isinstance(e.get("card"), dict) and "item_id" not in e:
        e = {**e["card"], "card": e["card"], "item_id": e.get("id"),
             "is_shiny": e.get("is_shiny"), "count": e.get("count"),
             "obtained_at": e.get("obtained_at")}
    return e


def refresh_collection(db, session):
    res = fetch_collection(session)
    if not res["complete"]:
        # import partiel : on garde le dernier etat valide, aucun snapshot,
        # aucune reecriture de collection_analytics (AUD-08).
        log("collection_import_incomplet", pages=res["pages"], erreur=res["error"],
            note="dernier etat conserve, aucun snapshot ecrit")
        return
    cards = res["cards"]
    if not cards:
        return
    by_id = {}
    for c in cards:
        c = _flat_card(c)
        cid = c.get("id") or c.get("card_id")
        if not cid:
            continue
        e = by_id.setdefault(cid, {"card": c, "copies": 0})
        e["copies"] += 1
        e["copies"] = max(e["copies"], c.get("count") or c.get("quantity") or 1)
    total = 0.0
    for cid, e in by_id.items():
        c, copies = e["card"], e["copies"]
        rarity, shiny = c.get("rarity", "C"), int(bool(c.get("is_shiny")))
        est = estimate_card(db, cid, rarity, bool(shiny))
        liq = rarity_liquidity(db, rarity, shiny)
        trend = rarity_trend(db, rarity, shiny)
        rpop = _rarete_pop(db, rarity, shiny)
        pot = potential_score(c.get("pageviews"), c.get("q_score"), rarity, shiny, liq, trend,
                              rarity_pop=rpop)
        # plafond sets en production (risque reimpression)
        categorie = str(c.get("category") or "").lower()
        if SETS_EN_PRODUCTION and any(s in categorie for s in SETS_EN_PRODUCTION):
            pot = min(pot, POTENTIEL_PLAFOND_PRODUCTION)
        row = db.execute("SELECT first_seen, est_first, recommendation FROM collection_analytics WHERE card_id=?",
                         (cid,)).fetchone()
        first_seen = row[0] if row else now_iso()
        est_first = row[1] if row and row[1] is not None else est["estimate"]
        prev_rec = row[2] if row else None
        gain = (est["estimate"] / est_first) if est_first else None
        protegee = bool(shiny) or rarity in ("UR", "L")
        rec, reason = decide(est["estimate"], est["confidence"], copies, pot, trend, liq,
                             gain=gain, prev=prev_rec, protegee=protegee)
        if rec == "defausser":
            log("defausse_reco", card=cid[:8],
                titre=str(c.get("wikipedia_title") or c.get("title") or "?")[:40],
                est=est["estimate"], shiny=shiny,
                note="a défausser sur le site (carte sans intérêt, shiny/L/UR protégées)")
        db.execute("INSERT OR REPLACE INTO pageviews_history(jour, card_id, pageviews) "
                   "VALUES(?,?,?)", (datetime.now(timezone.utc).date().isoformat(),
                                     cid, c.get("pageviews") or 0))
        total += (est["estimate"] or 0) * copies
        db.execute("""INSERT OR REPLACE INTO collection_analytics(card_id, title, rarity, is_shiny,
            atk, def, q_score, pageviews, category, copies, first_seen, last_seen,
            est_first, est_now, conf, source, potential, recommendation, reason, updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (cid, c.get("wikipedia_title") or c.get("title"), rarity, shiny, c.get("atk"),
             c.get("def"), c.get("q_score"), c.get("pageviews"), c.get("category"), copies,
             first_seen, now_iso(), est_first, est["estimate"], est["confidence"],
             est["source"], pot, rec, reason, now_iso()))
    db.commit()
    # purge des cartes qui ne sont plus possedees (vendues, transferees) :
    # sinon elles restent a jamais dans collection_analytics et polluent
    # "top valeurs" (est x copies) et "croissance" du panneau (ex. une carte
    # vendue le 02/12 restait n.1 du portefeuille le 06/12)
    possedes = set(by_id)
    absentes = [r[0] for r in db.execute("SELECT card_id FROM collection_analytics").fetchall()
                if r[0] not in possedes]
    if absentes:
        db.executemany("DELETE FROM collection_analytics WHERE card_id=?",
                       [(c,) for c in absentes])
        db.commit()
        log("collection_purge", cartes=len(absentes),
            note="cartes non possedees retirees du portefeuille")
    db.execute("INSERT OR REPLACE INTO collection_value_history(snapshot_date, total, n_cards) "
               "VALUES(?,?,?)", (datetime.now(timezone.utc).date().isoformat(),
                                 round(total, 1), len(by_id)))
    db.commit()
    log("collection_refresh", cards=len(by_id), total_value=round(total, 1))


# ---------------------------------------------------------------- rapports

def report(db):
    print("=== Portefeuille ===")
    for rec, n, val in db.execute("SELECT recommendation, COUNT(*), SUM(est_now*copies) "
                                  "FROM collection_analytics GROUP BY recommendation").fetchall():
        print(f"{rec:<8} n={n:<4} valeur={round(val or 0, 1)} wb")
    total = db.execute("SELECT SUM(est_now*copies) FROM collection_analytics").fetchone()[0] or 0
    print(f"Valeur totale estimee : {round(total, 1)} wb")
    print("\n--- Top 10 valeur ---")
    for t, r, s, est, pot, rec in db.execute(
            "SELECT title, rarity, is_shiny, est_now, potential, recommendation "
            "FROM collection_analytics ORDER BY est_now*copies DESC LIMIT 10"):
        print(f"{(t or '?')[:40]:<42} {r}{'*' if s else ' '} est={est} pot={pot} {rec}")
    print("\n--- Stock mort (estimation faible, potentiel < 40) ---")
    for t, r, est in db.execute(
            "SELECT title, rarity, est_now FROM collection_analytics "
            "WHERE potential < 40 ORDER BY est_now ASC LIMIT 10"):
        print(f"{(t or '?')[:40]:<42} {r} est={est}")
    print("\n--- A surveiller (proches du seuil) ---")
    for t, r, est, pot in db.execute(
            "SELECT title, rarity, est_now, potential FROM collection_analytics "
            "WHERE recommendation='watch' ORDER BY est_now DESC LIMIT 10"):
        print(f"{(t or '?')[:40]:<42} {r} est={est} pot={pot}")
    print("\n--- Valeur du portefeuille (14 derniers jours) ---")
    for d, tot, n in db.execute("SELECT snapshot_date, total, n_cards FROM "
                                "collection_value_history ORDER BY snapshot_date DESC LIMIT 14"):
        print(f"{d}  {tot} wb  ({n} cartes)")


def card_detail(db, prefix):
    row = db.execute("SELECT * FROM collection_analytics WHERE card_id LIKE ?",
                     (prefix + "%",)).fetchone()
    if not row:
        print("Carte introuvable :", prefix)
        return
    cols = [d[0] for d in db.execute("SELECT * FROM collection_analytics LIMIT 1").description]
    for k, v in zip(cols, row):
        print(f"{k:<16} {v}")


def main():
    if len(sys.argv) > 1:
        db = connect_db()
        ensure_tables(db)
        if sys.argv[1] == "report":
            report(db)
        elif sys.argv[1] == "card" and len(sys.argv) > 2:
            card_detail(db, sys.argv[2])
        elif sys.argv[1] == "watchlist":
            for t, r, est, pot, reason in db.execute(
                    "SELECT title, rarity, est_now, potential, reason FROM collection_analytics "
                    "WHERE recommendation IN ('watch','sell') ORDER BY est_now DESC"):
                print(f"{(t or '?')[:40]:<42} {r} est={est} pot={pot} {rec_reason(reason)}")
        return

    lock = instance_unique("analyse_marche")
    if lock is None:
        print("analyse_marche deja en marche : cette instance s arrete")
        return
    start_watchdog(20)  # kill + relance si aucun log pendant 20 min
    db = connect_db()
    ensure_tables(db)
    session = make_session()
    print("=== Analyse collection + marche (lecture seule) ===")
    while True:
        if check_stop():
            log("stopped", note="stop.txt : robot en pause")
        else:
            balance = get_balance(session)
            if balance is None:
                if auth_ko_recent():
                    if recharge_env():
                        log("session_recree", note="token .env recharge + nouvelle session")
                    else:
                        log("session_recree", note=".env inchange : nouvelle session ; si ca persiste, relance refresh_cookie.py")
                    session = make_session()
                    time.sleep(30)
                    continue
                log("session_expired")
                break
            log("session_ok", balance=balance)
            market_scan(db, session)
            ending_scan(db, session)
            compute_market_state(db)
            snapshot_market_state(db)
            refresh_collection(db, session)
        time.sleep(random.uniform(LOOP_MIN, LOOP_MAX))


def rec_reason(reason):
    return reason


if __name__ == "__main__":
    main()
