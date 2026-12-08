"""Sniper V2 : achete des cartes sous-evaluees aux encheres, en mode prudent.

Portillon : DORMANT tant que le solde < SNIPER_SOLDE_MIN (100 wb par defaut) ;
aucune mise, un simple log periodique. Au-dessus du portillon :
  - cibles : encheres actives finissant dans moins de 10 min (sort=ending_soon)
  - conditions de mise : conf >= 0.5, prix courant <= estimation x (1 - marge)
    (marge 40 % par defaut), mise <= SNIPER_MAX_BID (5 wb), mise <= solde
  - la mise est PLANIFIEE SNIPER_DELAI_MISE (15 s) avant la fin de l enchere :
    au moment T elle est re-verifiee (statut, temps restant, surenchere,
    marge, plafond) puis envoyee ; une cible fermee part en cible_perimee
  - jamais deux fois sur la meme enchere (sniper_seen + sniper_plan)
Format du POST de mise CONFIRME par HAR (clean_ du 26-12-02 19:04) :
POST /api/marketplace/{id}/bid {"amount": N}. DESACTIVE PAR DEFAUT : il faut
SNIPER_BID_OK=1 dans .env (opt-in dedie, distinct du verrou global) pour
autoriser les mises ; sinon le robot reste en veille log-only (would_bid).
"""
import random
import sys
import time
import traceback
from datetime import datetime, timedelta, timezone

import wiki_api
from wiki_api import (ALLOW_WRITES, ENV, USER_ID, api_get, api_post, check_stop,
                      connect_db, estimate_card, instance_unique, now_iso,
                      parse_iso, make_session, auth_ko_recent, recharge_env,
                      start_watchdog)

SNIPER_SOLDE_MIN = int(ENV.get("SNIPER_SOLDE_MIN", "100"))
SNIPER_MAX_BID = int(ENV.get("SNIPER_MAX_BID", "5"))
SNIPER_MARGE = float(ENV.get("SNIPER_MARGE", "0.40"))
SNIPER_CONF_MIN = 0.5
SNIPER_FIN_MIN = 10
SNIPER_DELAI_MISE = 15
LOOP_EVERY = 120
LOOP_JITTER = 30
# Double opt-in explicite : SNIPER_BID_OK vaut 0 par defaut. Lever le verrou
# global WIKI_ALLOW_WRITES ne suffit JAMAIS a autoriser les mises.
BID_OK = ENV.get("SNIPER_BID_OK", "0") == "1"
_DORMANT_TS = [0.0]
_recree_ts = [0.0]
_VIDE_TS = [0.0]
_VUS = set()
DELAI_MIN_S = 45


def log(event, **kw):
    wiki_api.log("sniper_" + event, **kw)


def ensure_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS sniper_seen(
        auction_id TEXT PRIMARY KEY, card_id TEXT, titre TEXT,
        est REAL, courant REAL, mise INTEGER, solde REAL, ts TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS sniper_plan(
        auction_id TEXT PRIMARY KEY, card_id TEXT, titre TEXT,
        mise INTEGER, end_at TEXT, bid_at REAL, ts TEXT)""")
    db.commit()


def solde_wb(session):
    d = api_get(session, "/api/wikibidous") or {}
    return d.get("balance")


def scan_finissantes(session):
    now = datetime.now(timezone.utc)
    out = []
    for page in range(1, 3):
        d = api_get(session, "/api/marketplace",
                    params={"page": page, "limit": 50, "sort": "ending_soon"})
        if not d:
            break
        for a in d.get("auctions") or []:
            if (a.get("status") or "active") != "active":
                continue
            if a.get("seller_id") and a.get("seller_id") == USER_ID:
                continue
            end = parse_iso(a.get("end_at") or "")
            if end and end.tzinfo is None:
                end = end.replace(tzinfo=timezone.utc)
            if not end or end <= now + timedelta(seconds=DELAI_MIN_S) \
                    or end > now + timedelta(minutes=SNIPER_FIN_MIN):
                continue
            out.append(a)
        if not d.get("hasMore"):
            break
    return out


def rarete_de(db, a):
    r = a.get("snapshot_rarity") or a.get("rarity")
    if r:
        return r
    card = a.get("card") or {}
    if card.get("rarity"):
        return card["rarity"]
    row = db.execute("SELECT rarity FROM auctions_seen WHERE auction_id=?",
                     (a.get("id"),)).fetchone()
    return row[0] if row else "C"


def mise_max(solde):
    """Plafond de mise : jamais au-dela du plafond configure, et jamais de quoi
    faire passer le solde sous le plancher SNIPER_SOLDE_MIN - SNIPER_MAX_BID.
    Au solde portillon (100 wb) on peut donc miser jusqu a SNIPER_MAX_BID :
    apres une mise le solde reste >= 95 et le portillon re-bloque jusqu au
    remplissage par les ventes (la tresorerie, elle, ne draine que l excedent
    au-dessus de 100 : le compte ne depasse jamais le plafond utilisateur)."""
    try:
        plancher = SNIPER_SOLDE_MIN - SNIPER_MAX_BID
        dispo = int(solde) - plancher
    except (TypeError, ValueError):
        return 0
    return max(0, min(SNIPER_MAX_BID, dispo))


def tick(db, session):
    solde = solde_wb(session)
    if solde is None:
        log("session_ko", note="solde indisponible (session expiree ?)")
        return
    if solde < SNIPER_SOLDE_MIN:
        if time.time() - _DORMANT_TS[0] > 600:
            _DORMANT_TS[0] = time.time()
            log("dormant", solde=solde, seuil=SNIPER_SOLDE_MIN,
                note="portillon : aucune mise avant " + str(SNIPER_SOLDE_MIN) + " wb")
        return
    cibles = scan_finissantes(session)
    if not cibles:
        if time.time() - _VIDE_TS[0] > 600:
            _VIDE_TS[0] = time.time()
            log("scan_vide", solde=solde,
                note="aucune enchere finissant < " + str(SNIPER_FIN_MIN) + " min")
        return
    ops = []
    for a in cibles:
        aid = a.get("id")
        if not aid or db.execute("SELECT 1 FROM sniper_seen WHERE auction_id=?",
                                 (aid,)).fetchone() \
                or db.execute("SELECT 1 FROM sniper_plan WHERE auction_id=?",
                              (aid,)).fetchone():
            continue
        cid = a.get("card_id") or (a.get("card") or {}).get("id")
        if not cid:
            continue
        est = estimate_card(db, cid, rarete_de(db, a), bool(a.get("is_shiny")))
        if est["confidence"] < SNIPER_CONF_MIN:
            continue
        courant = a.get("current_bid")
        base = int(a.get("base_amount") or 1)
        prix_ref = int(courant) if courant is not None else base
        if prix_ref > est["estimate"] * (1.0 - SNIPER_MARGE):
            continue
        mise = prix_ref + 1 if courant is not None else base
        if mise > mise_max(solde):
            continue
        # plafond d'exposition 10 % du solde (choix 07/12, recherche : limite
        # la perte si l'estimation est fausse)
        if mise > solde * 0.10:
            continue
        # filtre anti-shill (choix 07/12, recherche) : un seul enchérisseur sur
        # >=3 des 4 dernieres mises = montage probable (guerre biaisée) -> passe
        ddet = api_get(session, "/api/marketplace/" + aid)
        bids = ddet.get("bids") if isinstance(ddet, dict) else None
        if isinstance(bids, list) and len(bids) >= 4:
            ids = [str(b.get("bidder") or b.get("user") or b.get("user_id")
                       or b.get("userId") or "") for b in bids[-4:]]
            if any(ids.count(x) >= 3 for x in set(ids) if x):
                log("anti_shill", auction=aid[:8],
                    note="meme enchérisseur sur 3 des 4 dernieres mises, on passe")
                continue
        card = a.get("card") or {}
        titre = card.get("wikipedia_title") or card.get("title") or "?"
        fin = parse_iso(a.get("end_at") or "")
        if fin and fin.tzinfo is None:
            fin = fin.replace(tzinfo=timezone.utc)
        if not fin:
            continue
        ops.append((est["estimate"] - mise, aid, cid, titre, est, courant, mise, solde, fin))
    if not ops:
        if time.time() - _VIDE_TS[0] > 600:
            _VIDE_TS[0] = time.time()
            log("aucune_cible", solde=solde, scan=len(cibles),
                note="marge/plafond non remplis sur " + str(len(cibles)) + " encheres")
        return
    ops.sort(key=lambda t: t[0], reverse=True)
    _, aid, cid, titre, est, courant, mise, solde, fin = ops[0]
    dans_s = max(1, int((fin - datetime.now(timezone.utc)).total_seconds()) - SNIPER_DELAI_MISE)
    db.execute("""INSERT OR REPLACE INTO sniper_plan(auction_id, card_id, titre,
        mise, end_at, bid_at, ts) VALUES(?,?,?,?,?,?,?)""",
               (aid, cid, titre, mise, fin.isoformat(), time.time() + dans_s, now_iso()))
    db.commit()
    log("snipe_planifie", auction=aid[:8], card=cid[:8], titre=titre[:30],
        mise=mise, est=est["estimate"], dans_s=dans_s,
        note="mise programmee " + str(SNIPER_DELAI_MISE) + " s avant la fin")


def tick_bids(db, session):
    """Execute les mises planifiees arrivées a T-SNIPER_DELAI_MISE s.
    Re-verifie tout au moment de la mise : statut, temps restant, surenchere
    eventuelle, marge et plafond. Une seule tentative par cible : sniper_seen\n    n est ecrit qu APRES l envoi effectif de la mise, une mise bloquee\n    (BID_OK=0 / dry-run) ne consomme donc pas la cible."""
    if check_stop():
        return
    rows = db.execute("SELECT auction_id, card_id, titre, mise, end_at FROM sniper_plan "
                      "WHERE bid_at<=?", (time.time(),)).fetchall()
    if not rows:
        return
    solde = solde_wb(session)
    for aid, cid, titre, mise, end_at in rows:
        db.execute("DELETE FROM sniper_plan WHERE auction_id=?", (aid,))
        db.commit()
        if solde is None or solde < SNIPER_SOLDE_MIN:
            log("snipe_annule", auction=aid[:8], card=cid[:8],
                note="solde indisponible ou sous le portillon au moment de la mise")
            continue
        verif = api_get(session, "/api/marketplace/" + aid)
        av = verif.get("auction") if isinstance(verif, dict) and isinstance(verif.get("auction"), dict) \
            else (verif if isinstance(verif, dict) else None)
        st_a = av.get("status") if isinstance(av, dict) else None
        if verif is None or (st_a is not None and st_a != "active"):
            log("cible_perimee", auction=aid[:8], card=cid[:8],
                note="enchere terminee avant la mise, cible abandonnee")
            continue
        fin = parse_iso((av or {}).get("end_at") or end_at or "")
        if fin and fin.tzinfo is None:
            fin = fin.replace(tzinfo=timezone.utc)
        if fin and fin <= datetime.now(timezone.utc) + timedelta(seconds=8):
            log("cible_perimee", auction=aid[:8], card=cid[:8],
                note="plus le temps de miser (fin < 8 s), cible abandonnee")
            continue
        est2 = estimate_card(db, cid, rarete_de(db, av or {}), bool((av or {}).get("is_shiny")))
        courant = av.get("current_bid") if isinstance(av, dict) else None
        base = int((av or {}).get("base_amount") or 1)
        prix_ref = int(courant) if courant is not None else base
        mise2 = prix_ref + 1 if courant is not None else base
        if mise2 > est2["estimate"] * (1.0 - SNIPER_MARGE) \
                or mise2 > mise_max(solde):
            log("snipe_abandonne", auction=aid[:8], card=cid[:8], mise=mise2,
                est=est2["estimate"], courant=courant,
                note="surenchere au-dela de la marge ou du plafond, cible abandonnee")
            continue
        if not BID_OK:
            log("would_bid", auction=aid[:8], card=cid[:8], titre=titre[:30],
                est=est2["estimate"], courant=courant, mise=mise2, solde=solde,
                note="log-only : SNIPER_BID_OK=0 dans .env, mise non envoyee")
            continue
        if not ALLOW_WRITES:
            log("dry_run_blocked", auction=aid[:8],
                note="WIKI_DRY_RUN=0 + WIKI_ALLOW_WRITES=1 requis pour miser")
            continue
        res = api_post(session, "/api/marketplace/" + aid + "/bid", {"amount": mise2})
        det = str(res)[:120]
        db.execute("""INSERT OR REPLACE INTO sniper_seen(auction_id, card_id, titre,
            est, courant, mise, solde, ts) VALUES(?,?,?,?,?,?,?,?)""",
                   (aid, cid, titre, est2["estimate"], courant, mise2, solde, now_iso()))
        db.commit()
        if isinstance(res, dict) and (res.get("__error__") or res.get("error")) \
                and ("termin" in det.lower() or "fini" in det.lower()):
            log("cible_perimee", auction=aid[:8], card=cid[:8], mise=mise2, detail=det,
                note="enchere terminee pendant la mise (course perdue), cible abandonnee")
            continue
        ok = isinstance(res, dict) and not res.get("__error__") and not res.get("error")
        log("bid" if ok else "bid_reject", auction=aid[:8], card=cid[:8], mise=mise2,
            solde=solde, detail=det)


def main():
    db = connect_db()
    ensure_tables(db)
    if len(sys.argv) > 1 and sys.argv[1] == "etat":
        rows = db.execute("SELECT auction_id, titre, est, courant, mise, ts "
                          "FROM sniper_seen ORDER BY ts DESC LIMIT 10").fetchall()
        print("dernieres cibles vues :", len(rows))
        for aid, titre, est, courant, mise, ts in rows:
            print("  ", aid[:8], (titre or "?")[:32], "est=" + str(est),
                  "courant=" + str(courant), "mise=" + str(mise), (ts or "")[:19])
        plans = db.execute("SELECT auction_id, titre, mise, end_at FROM sniper_plan").fetchall()
        print("mises planifiees :", len(plans))
        for aid, titre, mise, end_at in plans:
            print("  ", aid[:8], (titre or "?")[:32], "mise=" + str(mise), "fin=" + (end_at or "?")[:19])
        return
    lock = instance_unique("sniper")
    if lock is None:
        print("sniper deja en marche : cette instance s arrete")
        return
    start_watchdog(15)  # > la pause anti-spam de 600 s des logs dormant/scan_vide
    session = make_session()
    mode = "ACTIF (mises reelles, SNIPER_BID_OK=1)" if BID_OK \
        else "VEILLE log-only (SNIPER_BID_OK=0 : opt-in requis dans .env)"
    print("=== Sniper V2 - " + mode + " - portillon " + str(SNIPER_SOLDE_MIN)
          + " wb - mise max " + str(mise_max(SNIPER_SOLDE_MIN * 2)) + " wb ===")
    log("start", mode=mode, seuil=SNIPER_SOLDE_MIN, max_bid=SNIPER_MAX_BID, marge=SNIPER_MARGE)
    try:
        prochain = 0.0
        while True:
            try:
                if auth_ko_recent() and time.time() - _recree_ts[0] > 120:
                    # 401 recent : session morte. On relit .env (refresh_cookie.py
                    # a pu mettre un cookie frais) et on recree la session, au lieu
                    # de boucler sur session_ko jusqu au redemarrage.
                    _recree_ts[0] = time.time()
                    if recharge_env():
                        log("session_recree", note="token .env recharge + nouvelle session")
                    else:
                        log("session_recree", note=".env inchange : nouvelle session ; si ca persiste, relance refresh_cookie.py")
                    session = make_session()
                if time.time() >= prochain:
                    if check_stop():
                        log("stopped", note="stop.txt : robot en pause")
                    else:
                        tick(db, session)
                    prochain = time.time() + LOOP_EVERY + random.uniform(-LOOP_JITTER, LOOP_JITTER)
            except Exception as e:
                log("erreur", detail=str(e)[:140])
            try:
                if not check_stop():
                    tick_bids(db, session)
            except Exception as e:
                log("erreur_bid", detail=str(e)[:140])
            time.sleep(3)
    except KeyboardInterrupt:
        log("stopped")


if __name__ == "__main__":
    # Filet global : une exception qui sort de main() (init avant la boucle,
    # time.sleep, echec d un handler) est loggee en entier dans sniper.log
    # (log.jsonl + stdout) avant d etre relevee, pour garder le code 1
    # attendu par le lanceur. KeyboardInterrupt/SystemExit ne passent pas ici.
    try:
        main()
    except Exception:
        log("crash", detail=traceback.format_exc())
        raise
