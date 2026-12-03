"""Surveille les ventes de mes cartes selon les donnees de analyse_marche.
- Max 5 encheres simultanees (controle client + verif /api/marketplace/mine)
- Prix de depart calibre sur la mediane ponderee, jamais sous le min du marche
- Duree choisie par pick_duration() : 10 min si la rarete est liquide, sinon 30
  (DURATION_MIN ne sert que de valeur de repli pour les appels sans duree)
DRY_RUN (defaut) : propose les ventes sans rien lister.
AUTO_LISTE=1 dans .env : l algo liste lui-meme les meilleures cartes des que
un slot est libre (meme pricing, meme blacklist, meme anti-doublon) ; les
propositions passent alors directement en statut listed, sans attente de ok."""
import os
import random
import re
import sys
import time
from datetime import datetime, timedelta, timezone

from wiki_api import (ALLOW_WRITES, DRY_RUN, ENV, RARITY_FLOOR, USER_ID,
                      api_get, api_post,
                      check_stop, connect_db, estimate_card, instance_unique,
                      rarity_code,
                      log, now_iso, parse_iso, make_session,
                      auth_ko_recent, recharge_env)

MAX_CONCURRENT = 5
AUTO_LISTE = ENV.get("AUTO_LISTE", "0") == "1"   # 1 = l algo liste seul les meilleures cartes (sans attente de ok)
FILE_MAX = 20               # plafond de la file de propositions en attente
MIN_CONFIDENCE = 0.4        # 0 a 1 : en dessous, on attend plus de donnees
DURATION_MIN = 60
STRATEGY = "optimal"        # quick=0.90, optimal=1.00, patient=1.15
STRAT_FACTOR = {"quick": 0.90, "optimal": 1.00, "patient": 1.15}
LOOP_EVERY = 4 * 60
LOOP_JITTER = 60
LISTING_READY = True
VUS = set()
REPRICE_VUS = set()


DURATIONS_ALLOWED = (10, 30, 60, 180, 360, 720)

def load_blacklist():
    try:
        return {l.strip() for l in open("blacklist.txt", encoding="utf-8-sig") if l.strip()}
    except FileNotFoundError:
        return set()


def free_slots(db, session):
    mine = api_get(session, "/api/marketplace/mine")
    if not mine:
        return 0
    selling = mine.get("selling")
    n_selling = len(selling) if isinstance(selling, list) else mine.get("sellingCount", 0)
    server = mine.get("maxConcurrentAuctions", MAX_CONCURRENT) - n_selling
    ours = db.execute("SELECT COUNT(*) FROM listings WHERE status='active'").fetchone()[0]
    return max(0, min(server, MAX_CONCURRENT - ours))


def market_floor(db, rarity):
    try:
        row = db.execute("SELECT min_recent FROM market_state WHERE rarity=? AND is_shiny=0",
                         (rarity,)).fetchone()
        return row[0] if row and row[0] else None
    except Exception:
        return None


def best_ask(db, rarity):
    """Reference de concurrence ROBUSTE : percentile 25 des prix de depart des
    encheres actives de la rarete, apres retrait des trolls. L'ancien MIN seul
    suivait l'enchere la plus basse du moment : une seule enchere a 6 wb tirait
    NOS prix a ~6 (Porsche 959 Super Rare vendue 6 wb, marche a ~55)."""
    rows = db.execute("""SELECT base_amount FROM auctions_seen
        WHERE status='active' AND rarity=? AND base_amount IS NOT NULL
        ORDER BY base_amount""", (rarity,)).fetchall()
    vals = sorted(float(r[0]) for r in rows if r[0])
    if not vals:
        return None
    med = vals[len(vals) // 2]
    solides = [v for v in vals if v >= 0.4 * med] or vals
    return solides[max(0, int(0.25 * (len(solides) - 1)))]


def pick_duration(db, rarity):
    """Durees courtes (phase de test) : 10 min si la rarete est liquide, sinon 30."""
    if rarity_liq(db, rarity) >= 0.5:
        return 10
    return 30


def rarity_liq(db, rarity):
    cutoff = (datetime.now(timezone.utc) - timedelta(days=14)).isoformat()
    row = db.execute("""SELECT COUNT(*) FROM sales_cache WHERE rarity=? AND settled_at>=?
                     AND (source IS NULL OR source != 'price_history')""",
                     (rarity, cutoff)).fetchone()
    return min(1.0, row[0] / 10.0)


def compute_base_price(db, est, rarity):
    est_v = est["estimate"] * STRAT_FACTOR.get(STRATEGY, 1.0)
    floor = market_floor(db, rarity)
    # plancher absolu par rarete (code normalise : "Super Rare" -> "SR" = 30 wb) :
    # aucune carte ne part plus en dessous, meme sans donnee modele
    rar_floor = RARITY_FLOOR.get(rarity_code(rarity))
    if rar_floor:
        floor = max(floor or 0, rar_floor)
    fails = db.execute("SELECT fails FROM rarity_fails WHERE rarity=?",
                       (rarity,)).fetchone()
    if floor and fails and fails[0] >= 2:
        floor = round(floor * 0.9, 1)
        cle = "floor_" + rarity
        if cle not in VUS:
            VUS.add(cle)
            log("floor_baisse", rarity=rarity, echecs=fails[0],
                note="2 echecs consecutifs -> plancher marche x0.9")
    ask = best_ask(db, rarity)
    price = est_v
    if ask:
        price = min(price, ask * 0.95)
    if floor:
        price = max(price, floor)
    price = max(price, est_v * 0.85)
    return round(max(1, price))


def candidates(db, session, blacklist):
    """Toute la collection (15 pages) : [(card, is_shiny)], stop a la page incomplete."""
    words = [b.lower() for b in blacklist if len(b) >= 3]
    out = []
    for page in range(15):
        d = api_get(session, "/api/my-collection",
                    params={"page": page, "stats": 0, "sort": "rarity"})
        items = (d or {}).get("collection") or []
        for item in items:
            card = item.get("card", {})
            if card.get("id") in blacklist:
                continue
            t = (card.get("wikipedia_title") or card.get("title") or "").lower()
            if t and any(w in t for w in words):
                continue
            # rarete normalisee ("Super Rare" -> "SR") : tout l'aval (best_ask,
            # market_floor, rarity_liq, market_state) est indexe par codes courts
            card["rarity"] = rarity_code(card.get("rarity", "C"))
            out.append((card, bool(item.get("is_shiny"))))
        if len(items) < 50:
            break
    log("collection_scan", cartes=len(out), pages=page + 1)
    return out


_OWN_TS = [0.0]
_OWN_MAP = {}
_OWN_SHINY = {}


def owned_map(session):
    """{card_id modele : id d'exemplaire} — le POST /api/marketplace attend l'id
    d'exemplaire dans le champ card_id (confirme par HAR 201 du site). Cache 300 s.
    Remplit aussi _OWN_SHINY : {(card_id, shiny) : id exemplaire} pour lister le
    bon exemplaire quand la carte existe en version normale ET shiny."""
    if _OWN_MAP and time.time() - _OWN_TS[0] < 300:
        return _OWN_MAP
    m = {}
    ms = {}
    for page in range(15):
        d = api_get(session, "/api/my-collection",
                    params={"page": page, "stats": 0, "sort": "rarity"})
        items = (d or {}).get("collection") or []
        for item in items:
            card = item.get("card", {})
            if card.get("id") and item.get("id"):
                m.setdefault(card["id"], item["id"])
                ms[(card["id"], int(bool(item.get("is_shiny"))))] = item["id"]
        if len(items) < 50:
            break
    _OWN_MAP.clear()
    _OWN_MAP.update(m)
    _OWN_SHINY.clear()
    _OWN_SHINY.update(ms)
    _OWN_TS[0] = time.time()
    return _OWN_MAP


_FILE_PLEINE_TS = [0.0]
_ABSENCES = {}          # auction_id -> nb d'absences consecutives confirmees
ABSENCES_REQUISES = 2   # une absence simple dans une liste API ne prouve rien
_HUMAN_TS = [0.0]
HUMAN_PAUSE = 5 * 60    # pause apres un 403 human_verification_required (captcha site) : retry 5 min apres
CAPTCHA_VU = "captcha_vu.flag"   # mémorise l episode captcha a travers les redemarrages


def marquer_captcha():
    _HUMAN_TS[0] = time.time()
    try:
        with open(CAPTCHA_VU, "w", encoding="utf-8") as f:
            f.write(now_iso())
    except OSError:
        pass


def captcha_recent():
    try:
        ts = os.path.getmtime(CAPTCHA_VU)
    except OSError:
        return 0.0
    return ts if time.time() - ts < 15 * 60 else 0.0


def captcha_resolu_ts():
    try:
        return os.path.getmtime("captcha_resolu.flag")
    except OSError:
        return 0.0


def sales_tick(db, session):
    blacklist = load_blacklist()
    db.execute("DELETE FROM proposals WHERE status='pending' AND card_id IN "
               "(SELECT card_id FROM proposals WHERE status IN ('accepted','listed'))")
    db.execute("DELETE FROM proposals WHERE status='pending' AND card_id IN "
               "(SELECT card_id FROM listings WHERE status='active')")
    db.commit()
    if _HUMAN_TS[0] and captcha_resolu_ts() > _HUMAN_TS[0]:
        _HUMAN_TS[0] = 0.0
        log("captcha_resolu", note="confirmation panneau : reprise des mises en vente")
    if AUTO_LISTE:
        n_auto = db.execute("UPDATE proposals SET status='accepted' WHERE id IN "
                            "(SELECT id FROM proposals WHERE status='pending' ORDER BY score DESC LIMIT ?)",
                            (MAX_CONCURRENT,)).rowcount
        if n_auto:
            db.commit()
            log("auto_ok", n=n_auto,
                note="mode auto : meilleures propositions acceptees sans attente de ok")
    acc = db.execute("""SELECT id, card_id, base_price, duration_min, is_shiny, title FROM proposals
                     WHERE status='accepted'
                     ORDER BY COALESCE(prio,0) DESC, (COALESCE(est,0)-base_price) DESC LIMIT ?""",
                     (MAX_CONCURRENT,)).fetchall()
    mots_bl = [b.lower() for b in blacklist if len(b) >= 3]
    if acc:
        slots = free_slots(db, session)
        own = owned_map(session)
        for pid, cid, price, dur, shiny, titre in acc:
            if slots <= 0:
                break
            t_bl = (titre or "").lower()
            if cid in blacklist or (t_bl and any(w in t_bl for w in mots_bl)):
                # blacklistee APRES son acceptation : on ne la vend pas (la
                # blacklist n'etait verifiee qu'a la generation des propositions)
                db.execute("UPDATE proposals SET status='refusee' WHERE id=?", (pid,))
                db.commit()
                log("listing_skip", card=cid[:8],
                    note="carte blacklistee depuis son acceptation : retiree de la file, pas de mise en vente")
                continue
            if time.time() - _HUMAN_TS[0] < HUMAN_PAUSE:
                log("listing_pause",
                    note="captcha site : mises en vente en pause 5 min, propositions gardees en file")
                break
            if cid not in own:
                db.execute("UPDATE proposals SET status='refusee' WHERE id=?", (pid,))
                db.commit()
                log("listing_skip", card=cid[:8], note="carte non possedee, proposition refusee")
                continue
            res = list_card(session, db, cid, price, dur, bool(shiny))
            if res and not res.get("__error__"):
                db.execute("UPDATE proposals SET status='listed' WHERE id=?", (pid,))
                slots -= 1
            elif time.time() - _HUMAN_TS[0] < HUMAN_PAUSE:
                log("listing_pause", card=cid[:8], note="captcha site : proposition gardee en file")
                continue
            elif res is None:
                log("listing_skip", card=cid[:8], note="pas de reponse, proposition gardee en file")
                continue
            else:
                db.execute("UPDATE proposals SET status='error' WHERE id=?", (pid,))
            db.commit()
    cards = candidates(db, session, blacklist)
    mine = api_get(session, "/api/marketplace/mine")
    selling = mine.get("selling") if isinstance(mine, dict) else None
    busy = set()
    if isinstance(selling, list):
        for s in selling:
            busy.add(s.get("card_id") or (s.get("card") or {}).get("id"))
    busy.discard(None)
    if busy:
        log("sales_tick", note="deja en vente, exclus : " + str(len(busy)))
        cards = [(c, sh) for c, sh in cards if c.get("id") not in busy]
    scored = []
    for c, shiny in cards:
        if not c.get("id"):
            continue
        e = estimate_card(db, c["id"], c.get("rarity", "C"), shiny)
        if e["confidence"] < MIN_CONFIDENCE:
            continue
        liq = rarity_liq(db, c.get("rarity", "C"))
        prow = db.execute("SELECT potential FROM collection_analytics WHERE card_id=?",
                          (c["id"],)).fetchone()
        pot = prow[0] if prow and prow[0] is not None else 50.0
        scored.append((e["estimate"] * (0.25 + 0.75 * liq) * (1.0 - 0.6 * pot / 100.0), e, c, pot, shiny))
    scored.sort(key=lambda t: t[0], reverse=True)

    for s, est, card, pot, shiny in scored:
        if db.execute("SELECT COUNT(*) FROM proposals WHERE status='pending'").fetchone()[0] >= FILE_MAX:
            if time.time() - _FILE_PLEINE_TS[0] > 600:
                _FILE_PLEINE_TS[0] = time.time()
                log("sales_tick", note="file pleine (" + str(FILE_MAX) + "), le reste attend")
            break
        rarity = card.get("rarity", "C")
        price = compute_base_price(db, est, rarity)
        duration = pick_duration(db, rarity)
        dup = db.execute("SELECT 1 FROM proposals WHERE card_id=? AND "
                         "status IN ('pending','accepted','listed')",
                         (card["id"],)).fetchone()
        dup2 = db.execute("SELECT 1 FROM listings WHERE card_id=? AND status='active'",
                          (card["id"],)).fetchone()
        dup_err = db.execute("SELECT 1 FROM proposals WHERE card_id=? AND status='error' "
                             "AND proposed_at>=?",
                             (card["id"], (datetime.now(timezone.utc) -
                                           timedelta(hours=6)).isoformat())).fetchone()
        if dup or dup2 or (AUTO_LISTE and dup_err):
            continue
        db.execute("""INSERT INTO proposals(card_id, title, rarity, est, conf, base_price,
            duration_min, score, proposed_at, status, is_shiny) VALUES(?,?,?,?,?,?,?,?,?,'pending',?)""",
            (card["id"], card.get("wikipedia_title") or card.get("title"),
             rarity, est["estimate"], est["confidence"], price, duration,
             round(s, 1), now_iso(), int(shiny)))
        db.commit()
        log("proposal_queued", card=card["id"][:8], rarity=rarity, est=est["estimate"],
            base_price=price, duration=duration, score=round(s, 1), pot=pot, shiny=int(shiny))



def monitor_listings(db, session):
    """Nos encheres actives : GET /api/marketplace/{id} + recoupement /api/marketplace/mine.
    Une enchere absente de 'selling' cote serveur est finie (vendue, expiree ou annulee)
    -> on archive, on libere le slot, on met les propositions a jour."""
    rows = db.execute("""SELECT auction_id, card_id, listed_at, base_price, duration_min,
        repriced FROM listings WHERE status='active'""").fetchall()
    if not rows:
        return
    mine = api_get(session, "/api/marketplace/mine")
    selling = set()
    if isinstance(mine, dict) and isinstance(mine.get("selling"), list):
        selling = {s.get(k) for s in mine["selling"]
                   for k in ("id", "auction_id") if s.get(k)}
    for aid, card_id, listed_at, base, dur, repriced in rows:
        d = api_get(session, "/api/marketplace/" + aid)
        if isinstance(d, dict) and "auction_shape" not in VUS:
            VUS.add("auction_shape")
            log("auction_get_shape", keys=",".join(sorted(d.keys())), exemple=str(d)[:200])
        a = d.get("auction") if isinstance(d, dict) and isinstance(d.get("auction"), dict) else \
            (d if isinstance(d, dict) else None)
        st_a = a.get("status") if isinstance(a, dict) else None
        debut = parse_iso(listed_at or "")
        if debut and debut.tzinfo is None:
            debut = debut.replace(tzinfo=timezone.utc)
        age_min = ((datetime.now(timezone.utc) - debut).total_seconds() / 60
                   if debut and debut.tzinfo else None)
        fini = bool(st_a and st_a not in ("active", "settled", "settled_sold"))
        if st_a == "active":
            _ABSENCES[aid] = 0   # le serveur confirme l'enchere : compteur d'absences rearme
        if not fini and (a is None or "status" not in a) and age_min is not None:
            if mine is not None:
                # absence dans 'selling' : preuve faible, il faut plusieurs
                # confirmations consecutives avant d'archiver (AUD-09).
                if aid not in selling and age_min > 2:
                    _ABSENCES[aid] = _ABSENCES.get(aid, 0) + 1
                else:
                    _ABSENCES[aid] = 0
                fini = _ABSENCES.get(aid, 0) >= ABSENCES_REQUISES \
                    or age_min > (dur or 0) + 10
            else:
                fini = age_min > (dur or 0) + 60
        if not fini and st_a == "active" and age_min is not None \
                and age_min > (dur or 0) + 10 and mine is not None and aid not in selling:
            fini = True
        if fini:
            final = a.get("final_price") if isinstance(a, dict) else None
            vendu = final is not None or st_a in ("settled_sold", "sold")
            db.execute("UPDATE listings SET status='settled', final_price=? WHERE auction_id=?",
                       (final if vendu else None, aid))
            db.execute("""UPDATE proposals SET status=?, final_price=?, sold_at=?
                          WHERE card_id=? AND status IN ('listed','accepted')""",
                       ("sold" if vendu else "expiree", final if vendu else None,
                        now_iso() if vendu else None, card_id))
            rrow = db.execute("SELECT rarity FROM proposals WHERE card_id=?",
                              (card_id,)).fetchone()
            if rrow and rrow[0]:
                if vendu:
                    db.execute("INSERT INTO rarity_fails(rarity, fails) VALUES(?,0) "
                               "ON CONFLICT(rarity) DO UPDATE SET fails=0", (rrow[0],))
                else:
                    db.execute("""INSERT INTO rarity_fails(rarity, fails) VALUES(?,1)
                                  ON CONFLICT(rarity) DO UPDATE SET fails=fails+1""", (rrow[0],))
            db.commit()
            log("sale_settled", card=card_id[:8], est=base,
                final=(final if vendu else None),
                resultat="vendu" if vendu else "expire",
                gain=(round(final - base, 1) if vendu else None),
                note=(None if vendu else "archivee (absente du serveur ou expiree), slot libere"))
            continue
        if a is None or "status" not in a:
            continue
        if a.get("status") in ("settled", "settled_sold"):
            final = a.get("final_price")
            vendu = final is not None
            db.execute("UPDATE listings SET status='settled', final_price=? WHERE auction_id=?",
                       (final, aid))
            db.execute("""UPDATE proposals SET status=?, final_price=?, sold_at=?
                          WHERE card_id=? AND status IN ('listed','accepted')""",
                       ("sold" if vendu else "expiree", final if vendu else None,
                        now_iso() if vendu else None, card_id))
            rrow = db.execute("SELECT rarity FROM proposals WHERE card_id=?",
                              (card_id,)).fetchone()
            if rrow and rrow[0]:
                db.execute("INSERT INTO rarity_fails(rarity, fails) VALUES(?,0) "
                           "ON CONFLICT(rarity) DO UPDATE SET fails=0", (rrow[0],))
            db.commit()
            log("sale_settled", card=card_id[:8], est=base, final=final,
                resultat="vendu" if vendu else "expire",
                gain=(round(final - base, 1) if vendu else None))
            continue
        end = parse_iso(a.get("end_at") or "")
        start = parse_iso(a.get("created_at") or listed_at)
        if end and end.tzinfo is None:
            end = end.replace(tzinfo=timezone.utc)
        if start and start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        if end and start and not repriced and a.get("current_bid") is None:
            if now >= start + (end - start) / 2 and aid not in REPRICE_VUS:
                REPRICE_VUS.add(aid)
                log("reprice_due", auction=aid[:8], note="pas d'offre a mi-duree")
                # POST /api/marketplace/{id}/reprice : payload a confirmer aussi


def list_card(session, db, card_id: str, base_price: float, duration_min: int = DURATION_MIN,
              is_shiny: bool = False):
    own = owned_map(session)
    copy_id = _OWN_SHINY.get((card_id, int(bool(is_shiny)))) or own.get(card_id)
    if not copy_id:
        log("listing_skip", card=card_id[:8], note="carte non possedee (garde), pas de POST")
        return {"__error__": "not_owned", "error": "carte non possedee"}
    if duration_min not in DURATIONS_ALLOWED:
        duration_min = min(DURATIONS_ALLOWED, key=lambda d: abs(d - duration_min))
    base = max(1, int(round(base_price)))
    payload = {"card_id": copy_id, "base_amount": base, "duration_minutes": duration_min}
    res = api_post(session, "/api/marketplace", payload)
    if isinstance(res, dict) and ("human" in str(res.get("error", "")).lower()
                                  or "human" in str(res.get("code", "")).lower()
                                  or "anti-bot" in str(res.get("error", "")).lower()):
        marquer_captcha()
        log("human_check_requis", card=card_id[:8],
            note="captcha site : resous-le sur wiki-masters.com, retry auto dans 5 min ou clique Resolu sur le panneau")
    if res and not res.get("__error__") and not (res.get("id") or res.get("auction_id")):
        log("listing_rejected", card=card_id[:8], status=res.get("status"), detail=str(res)[:160])
        res = dict(res)
        res["__error__"] = res.get("error") or "post_rejected"
        if "poss" in str(res.get("error", "")):
            _OWN_TS[0] = 0.0
            _OWN_MAP.clear()
            _OWN_SHINY.clear()
    if res and not res.get("__error__"):
        db.execute(
            "INSERT OR REPLACE INTO listings(auction_id, card_id, listed_at, base_price, duration_min, status) VALUES(?,?,?,?,?,?)",
            ((res.get("id") or res.get("auction_id") or ""), card_id, now_iso(), base, duration_min, "active"))
        db.commit()
    return res


def ensure_sales_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS proposals(
        id INTEGER PRIMARY KEY AUTOINCREMENT, card_id TEXT, title TEXT, rarity TEXT,
        est REAL, conf REAL, base_price REAL, duration_min INTEGER, score REAL,
        proposed_at TEXT, status TEXT)""")
    cols = {r[1] for r in db.execute("PRAGMA table_info(proposals)").fetchall()}
    if "final_price" not in cols:
        db.execute("ALTER TABLE proposals ADD COLUMN final_price REAL")
    if "sold_at" not in cols:
        db.execute("ALTER TABLE proposals ADD COLUMN sold_at TEXT")
    if "is_shiny" not in cols:
        db.execute("ALTER TABLE proposals ADD COLUMN is_shiny INTEGER DEFAULT 0")
    if "prio" not in cols:
        db.execute("ALTER TABLE proposals ADD COLUMN prio INTEGER DEFAULT 0")
    db.execute("""CREATE TABLE IF NOT EXISTS rarity_fails(
        rarity TEXT PRIMARY KEY, fails INTEGER DEFAULT 0)""")
    db.commit()


def list_proposals(db):
    rows = db.execute("SELECT card_id, title, rarity, est, conf, base_price, duration_min, "
                      "score FROM proposals WHERE status='pending' ORDER BY score DESC").fetchall()
    print("propositions en attente :", len(rows))
    for cid, title, rarity, est, conf, price, dur, score in rows:
        print("{:<38} {:3} est={:<7} conf={:<5} base={:<6} dur={:<4} score={:<6} ok {}"
              .format((title or "?")[:38], rarity, est, conf, price, dur, score, cid[:6]))
    hist = db.execute("SELECT status, COUNT(*) FROM proposals GROUP BY status").fetchall()
    print("historique :", ", ".join(s + "=" + str(n) for s, n in hist))


def _unique_prefix(db, prefix, action):
    """Exige une correspondance unique (AUD-16) : un prefixe ambigu ne touche
    aucune carte et affiche les candidates avec un identifiant plus long."""
    rows = db.execute("SELECT card_id, title FROM proposals "
                      "WHERE status='pending' AND card_id LIKE ? ORDER BY score DESC",
                      (prefix + "%",)).fetchall()
    if len(rows) > 1:
        print("prefixe ambigu (" + str(len(rows)) + " cartes) : rien n'est " + action
              + ". Refine avec un prefixe plus long :")
        for cid, title in rows:
            print("  ", cid, (title or "?")[:40])
        return None
    return rows


def approve(db, session, prefix):
    rows = db.execute("SELECT card_id, title, base_price, duration_min, is_shiny FROM proposals "
                      "WHERE status='pending' AND card_id LIKE ? ORDER BY score DESC",
                      (prefix + "%",)).fetchall()
    if not rows:
        print("aucune proposition en attente pour :", prefix)
        return
    if len(rows) > 1:
        if _unique_prefix(db, prefix, "faite") is None:
            return
    slots = free_slots(db, session)
    for cid, title, price, dur, shiny in rows:
        if slots <= 0:
            print("plus de slot libre : relance 'ok' apres une vente")
            return
        log("manual_listing", card=cid[:8], base_price=price, duration=dur, shiny=shiny)
        res = list_card(session, db, cid, price, dur, bool(shiny))
        if res and not res.get("__error__"):
            db.execute("UPDATE proposals SET status='listed' WHERE card_id=?", (cid,))
            print("liste :", title, "| base", price, "wb |", dur, "min")
            slots -= 1
        elif res is None:
            print("pas de reponse : proposition gardee, retente plus tard")
            continue
        else:
            db.execute("UPDATE proposals SET status='error' WHERE card_id=?", (cid,))
            print("rejet serveur :", title, "->", str(res)[:140])
        db.commit()


def reject(db, prefix):
    if _unique_prefix(db, prefix, "faite") is None:
        return
    cur = db.execute("UPDATE proposals SET status='refusee' "
                     "WHERE status='pending' AND card_id LIKE ?", (prefix + "%",))
    db.commit()
    print("refusees :", cur.rowcount)


def check_notifications(session):
    res = api_get(session, "/api/notifications")
    if not isinstance(res, dict):
        return
    items = None
    for key in ("notifications", "items", "data", "results"):
        if isinstance(res.get(key), list):
            items = res[key]
            break
    if items is None:
        if "shape" not in VUS:
            VUS.add("shape")
            log("notifications_shape", keys=",".join(sorted(res.keys())))
        return
    for n in items:
        nid = str(n.get("id"))
        if nid in VUS:
            continue
        if "keys" not in VUS:
            VUS.add("keys")
            log("notification_keys", keys=",".join(sorted(n.keys())),
                exemple=str(n)[:200])
        data = n.get("data") or {}
        tit = str(data.get("title") or n.get("title") or "")
        msg = str(data.get("message") or n.get("message") or "")
        VUS.add(nid)
        tp = str(n.get("type") or "?")
        extra = {}
        if tp == "marketplace_auction_sold":
            mp = re.search(r"pour (\d+(?:[.,]\d+)?) wikibidous", msg)
            if mp:
                extra["prix"] = float(mp.group(1).replace(",", "."))
        log("notification", id=nid[:10],
            type=tp, msg=(tit + " | " + msg)[:110],
            quand=str(n.get("created_at") or ""), **extra)


def main():
    db = connect_db()
    ensure_sales_tables(db)
    if len(sys.argv) > 1:
        cmd = sys.argv[1]
        if cmd == "liste":
            list_proposals(db)
        elif cmd == "ok" and len(sys.argv) > 2:
            approve(db, make_session(), sys.argv[2])
        elif cmd == "non" and len(sys.argv) > 2:
            reject(db, sys.argv[2])
        else:
            print("usage : python ventes_auto.py [liste | ok <prefixe> | non <prefixe>]")
        return
    lock = instance_unique("ventes_auto")
    if lock is None:
        print("ventes_auto deja en marche : cette instance s arrete")
        return
    session = make_session()
    if AUTO_LISTE:
        print("=== Ventes auto - mode AUTO (AUTO_LISTE=1) : les meilleures cartes sont liste seules en continu ===")
    else:
        print("=== Ventes auto - mode propositions : rien n est liste sans ton ok ===")
    if captcha_recent():
        _HUMAN_TS[0] = captcha_recent()
        log("captcha_persiste",
            note="captcha recent : mises en vente en pause encore quelques minutes, pas de POST au demarrage")
    bal = api_get(session, "/api/wikibidous")
    if bal is None:
        print("!! Session expiree : refais un cookie frais dans .env")
        return
    log("session_ok", balance=bal.get("balance"))
    _recree_ts = [0.0]
    try:
        while True:
            if auth_ko_recent() and time.time() - _recree_ts[0] > 120:
                _recree_ts[0] = time.time()
                if recharge_env():
                    log("session_recree", note="token .env recharge + nouvelle session")
                else:
                    log("session_recree", note=".env inchange : nouvelle session ; si ca persiste, relance refresh_cookie.py")
                session = make_session()
            if check_stop():
                log("stopped", note="stop.txt : robot en pause (propositions conservees)")
            else:
                sales_tick(db, session)
                monitor_listings(db, session)
                check_notifications(session)
            marque = captcha_resolu_ts()
            fin = time.time() + LOOP_EVERY + random.uniform(-LOOP_JITTER, LOOP_JITTER)
            while time.time() < fin:
                time.sleep(min(5, max(1, fin - time.time())))
                if captcha_resolu_ts() > marque:
                    break
    except KeyboardInterrupt:
        log("stopped")


if __name__ == "__main__":
    main()
