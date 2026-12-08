"""Surveille les ventes de mes cartes selon les donnees de analyse_marche.
- Max 5 encheres simultanees (controle client + verif /api/marketplace/mine)
- Prix de depart calibre sur la mediane ponderee, jamais sous le min du marche
- Duree choisie par pick_duration() : 10 min si la rarete est liquide, sinon 30
  (DURATION_MIN ne sert que de valeur de repli pour les appels sans duree)
DRY_RUN (defaut) : propose les ventes sans rien lister.
AUTO_LISTE=1 dans .env : l algo liste lui-meme les meilleures cartes des que
un slot est libre (meme pricing, meme blacklist, meme anti-doublon) ; les
propositions passent alors directement en statut listed, sans attente de ok."""
import json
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
                      auth_ko_recent, recharge_env, start_watchdog)

MAX_CONCURRENT = 5
AUTO_LISTE = ENV.get("AUTO_LISTE", "0") == "1"   # 1 = l algo liste seul les meilleures cartes (sans attente de ok)
FILE_MAX = 20               # plafond de la file de propositions en attente
MIN_CONFIDENCE = 0.4        # 0 a 1 : en dessous, on attend plus de donnees
DURATION_MIN = 60
STRATEGY = "optimal"        # quick=0.90, optimal=1.00, patient=1.15
STRAT_FACTOR = {"quick": 0.90, "optimal": 1.00, "patient": 1.15}
LOOP_EVERY = 4 * 60         # tick complet (scan collection + propositions)
LOOP_JITTER = 60
DRAIN_EVERY = 60            # UN envoi toutes les 60 s (choix 07/12 ; avant 90 s)
DRAIN_JITTER = 15
LIVE_EVERY = 20             # rafraichi des encheres en direct pour le panneau
                            # (GET /{id} par enchere active ; rien a vide)
MAX_ATTEMPTS = 3            # essais d envoi par proposition avant statut error
LISTING_DISCOUNT = 0.85     # decote d enchere courte, appliquee UNE fois (rotation)
RELIST_MAX = 4              # relistes auto a -5 % quand une enchere finit sans acheteur
LISTING_READY = True
VUS = set()
REPRICE_VUS = set()


DURATIONS_ALLOWED = (10, 30, 60, 180, 360, 720)

def load_blacklist():
    try:
        with open("blacklist.txt", encoding="utf-8-sig") as f:
            return {l.strip() for l in f if l.strip()}
    except FileNotFoundError:
        return set()


BL_SQL = ("CREATE TABLE IF NOT EXISTS blacklist ("
          "card_id TEXT PRIMARY KEY, title TEXT, added_at TEXT)")


def blacklist_db(db):
    """Entrees durables posees par le refus du panneau. bot.db est la source
    de verite : blacklist.txt est editable a la main et l'ID ecrit par le
    panneau y avait disparu -> Nintendo 64 re-proposed, auto-acceptee et
    vendue le 07/12/2026. Renvoie ids + titres (titres en minuscules pour le
    filtre par sous-chaine)."""
    try:
        db.execute(BL_SQL)
        db.commit()
        rows = db.execute("SELECT card_id, title FROM blacklist").fetchall()
    except Exception:
        return set()
    out = set()
    for cid, titre in rows:
        if cid:
            out.add(cid)
        if titre and len(titre.strip()) >= 3:
            out.add(titre.strip().lower())
    return out


def blacklist_complet(db):
    """Fichier (editions manuelles) + table durable, pour tous les filtres."""
    return load_blacklist() | blacklist_db(db)


VS_SQL = ("CREATE TABLE IF NOT EXISTS vente_stop ("
          "card_id TEXT PRIMARY KEY, title TEXT, added_at TEXT)")


def vente_stop_db(db):
    """Pauses de vente posees par le bouton panneau « Pause vente » :
    la carte sort de la liste de vente SANS blacklist (reversible via
    « Reprendre »). Distincte de la blacklist (« jamais vendre »). La table
    est creee si absente pour ne jamais casser le drain."""
    try:
        db.execute(VS_SQL)
        db.commit()
        rows = db.execute("SELECT card_id FROM vente_stop").fetchall()
    except Exception as e:
        # un echec silencieux ferait sauter toutes les pauses de vente sans trace
        log("vente_stop_illisible", err=str(e)[:60])
        return set()
    return {r[0] for r in rows if r[0]}


def interdits_vente(db):
    """Tout ce qui ne doit PAS etre vendu : blacklist (jamais) + pauses
    de vente (pour l'instant). Un seul filtre pour tous les points."""
    return blacklist_complet(db) | vente_stop_db(db)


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


def pick_duration(db, rarity, est_value=None):
    """Duree par palier de valeur (choix 07/12, recherche durees-enchere) :
    <= 50 wb : 10 min (flash, rotation rapide) ; <= 200 : 30 min ;
    <= 1000 : 60 min ; > 1000 : 6 h (360 min, max raisonnable vu le trafic
    du site — la recherche deconseille d'aller au-dela sans audience)."""
    if est_value is not None:
        if est_value > 1000:
            return 360
        if est_value > 200:
            return 60
        if est_value > 50:
            return 30
    return 10


def rarity_liq(db, rarity):
    cutoff = (datetime.now(timezone.utc) - timedelta(days=14)).isoformat()
    row = db.execute("""SELECT COUNT(*) FROM sales_cache WHERE rarity=? AND settled_at>=?
                     AND (source IS NULL OR source != 'price_history')""",
                     (rarity, cutoff)).fetchone()
    return min(1.0, row[0] / 10.0)


DECOTE_N_MIN = 25          # ventes minimum (30 j) avant d'activer la decote apprise
DECOTE_Q = 0.35            # quantile cible du ratio prix_final/estimation (P35 : ~65 % vendent au-dessus du depart)
DECOTE_MIN, DECOTE_MAX = 0.80, 0.95


def decote_apprise(db):
    """Decote apprise sur les VRAIES ventes (table estimation_quality) : quantile
    P35 du ratio prix_final/estimation sur 30 jours. Tant qu'il y a moins de
    DECOTE_N_MIN ventes, retourne None -> fallback LISTING_DISCOUNT (0.85).
    Objectif : caler le prix de depart sur ce que les acheteurs paient vraiment
    au lieu d'une decote fixe devinee."""
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
        rows = db.execute("SELECT final_price, est FROM estimation_quality "
                          "WHERE final_price IS NOT NULL AND est > 0 AND sold_at >= ?",
                          (cutoff,)).fetchall()
    except Exception:
        return None
    ratios = sorted(f / e for f, e in rows if e and f)
    if len(ratios) < DECOTE_N_MIN:
        return None
    k = DECOTE_Q * (len(ratios) - 1)
    lo = int(k)
    hi = min(lo + 1, len(ratios) - 1)
    q = ratios[lo] + (ratios[hi] - ratios[lo]) * (k - lo)
    return round(min(DECOTE_MAX, max(DECOTE_MIN, q)), 3)


def qualite_estimation(db):
    """WAPE (erreur moyenne ponderee) de l'estimation vs prix reel, sur 7 et
    30 jours : somme|est-final| / somme(final). Plus c'est bas, plus l'estimation
    est juste. Retourne None tant qu'il n'y a pas de vente enregistree."""
    out = {}
    try:
        for cle, jours in (("7j", 7), ("30j", 30)):
            cutoff = (datetime.now(timezone.utc) - timedelta(days=jours)).isoformat()
            r = db.execute("SELECT COALESCE(SUM(ABS(est-final_price)),0), "
                           "COALESCE(SUM(final_price),0), COUNT(*) FROM estimation_quality "
                           "WHERE final_price IS NOT NULL AND sold_at >= ?", (cutoff,)).fetchone()
            if r and r[1] > 0:
                out[cle] = {"wape": round(r[0] / r[1], 3), "n": r[2]}
    except Exception:
        return out
    return out or None


def compute_base_price(db, est, rarity):
    """Prix de depart = estimation marche x decote x facteur fiabilite.
    - decote APPRISE sur les vraies ventes (quantile P35 de prix_final/estimation,
      cf. decote_apprise) des qu'il y a assez de donnees, sinon LISTING_DISCOUNT
      (0.85) ;
    - carte PEU FIABLE (est['peu_fiable'] : moins de 5 ventes de reference ou
      prix trop disperses, cf. wiki_api._peu_fiable) -> depart encore abaissé de
      10 % pour favoriser la vente ;
    - plancher absolu par rarete : aucune carte ne part en dessous ;
    - garde-fou : jamais plus de 30 % sous l'estimation marche (0.70, borne de
      la recherche estimation niveau 2).
    Plus d'alignement sur les prix affiches des autres vendeurs (best_ask) ni de
    baisse auto du plancher apres echecs (spirale x0.9) : ces mecaniques tiraient
    les prix vers le bas a chaque vague (carte vaut 400, proposee a 50)."""
    est_v = est["estimate"] * STRAT_FACTOR.get(STRATEGY, 1.0)
    floor = market_floor(db, rarity)
    # plancher absolu par rarete (code normalise : "Super Rare" -> "SR" = 30 wb) :
    # aucune carte ne part plus en dessous, meme sans donnee modele
    rar_floor = RARITY_FLOOR.get(rarity_code(rarity))
    if rar_floor:
        floor = max(floor or 0, rar_floor)
    price = est_v * (decote_apprise(db) or LISTING_DISCOUNT)
    if est.get("peu_fiable"):
        price *= 0.90
    if floor:
        price = max(price, floor)
    # garde-fou : jamais plus de 30 % sous l'estimation marche
    price = max(price, est_v * 0.70)
    return round(max(1, price))


def candidates(db, session, blacklist, mots=None):
    """Toute la collection, pagination COMPLETE (50 cartes/page, stop a la
    page incomplete). L'ancien plafond 15 pages (~750 cartes) rendait la
    moitie de la collection invisible et provoquait de faux refus
    "carte non possedee".
    mots : source du filtre par sous-chaine des titres, derivee de blacklist
    par defaut. Les appelants passent blacklist_complet(db) uniquement :
    les card_ids de vente_stop ne doivent JAMAIS filtrer par titre (l'egalite
    exacte cid in blacklist s'en charge)."""
    if mots is None:
        mots = blacklist
    words = [b.lower() for b in mots if len(b) >= 3]
    out = []
    for page in range(60):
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
            # rarete normalisee ("Super Rare" -> "SR") : tout l'aval (market_floor,
            # rarity_liq, market_state) est indexe par codes courts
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
    for page in range(60):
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


def maj_auction_live(db, aid, card_id, a, bids):
    """Snapshot temps reel de NOS encheres actives pour l onglet Ventes du
    panneau : enchere courante, fin serveur (finie de la simulation
    listed_at + duree) et historique des mises (bids[] du GET /{id})."""
    try:
        brutes = [b for b in (bids or []) if isinstance(b, dict)][-30:]
        parsed = []
        for b in brutes:
            amt = b.get("amount", b.get("bid_amount", b.get("price")))
            who = b.get("username") or b.get("bidder") or b.get("user") or b.get("buyer") or "?"
            parsed.append({"amount": amt, "who": str(who)[:24],
                           "ts": str(b.get("created_at") or b.get("ts") or "")[:19]})
        trow = db.execute("SELECT title FROM proposals WHERE card_id=? "
                          "ORDER BY proposed_at DESC LIMIT 1", (card_id,)).fetchone()
        start = a.get("created_at")
        if not start:
            lrow = db.execute("SELECT listed_at FROM listings WHERE auction_id=?",
                              (aid,)).fetchone()
            start = lrow[0] if lrow else None
        db.execute("""INSERT INTO auction_live(auction_id, card_id, title, current_bid,
                bid_count, end_at, base_price, updated_at, bids_json, start_at)
                VALUES(?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(auction_id) DO UPDATE SET current_bid=excluded.current_bid,
                bid_count=excluded.bid_count, end_at=excluded.end_at,
                base_price=excluded.base_price, updated_at=excluded.updated_at,
                bids_json=excluded.bids_json,
                start_at=COALESCE(excluded.start_at, auction_live.start_at)""",
            (aid, card_id, (trow[0] if trow and trow[0] else None),
             a.get("current_bid"), len(bids or []), a.get("end_at"),
             a.get("base_amount"), now_iso(),
             json.dumps(parsed, ensure_ascii=False), start))
        db.commit()
    except Exception:
        log("auction_live_erreur", err=str(sys.exc_info()[1])[:120])


def note_qualite(db, final, card_id=None, titre=None):
    """Alimente estimation_quality (estimation vs prix reel). Point d'entree
    UNIQUE, appele par clore_enchere (ventes_auto) ET par les chemins
    equivalents du panneau (reconcile + notifications) : sans lui, les ventes
    reglees par le panneau echappaient au suivi de qualite du modele.
    Anti-doublon par carte sur une fenetre de 10 min (clore_enchere et
    reconcile peuvent voir la meme vente)."""
    if not final:
        return
    try:
        if card_id:
            r = db.execute("SELECT rarity, est, base_price FROM proposals WHERE card_id=? "
                           "ORDER BY proposed_at DESC LIMIT 1", (card_id,)).fetchone()
        elif titre:
            r = db.execute("SELECT rarity, est, base_price FROM proposals WHERE title=? "
                           "ORDER BY proposed_at DESC LIMIT 1", (titre,)).fetchone()
        else:
            return
        if not r or not r[0] or not r[1]:
            return
        if card_id:
            fenetre = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
            if db.execute("SELECT COUNT(*) FROM estimation_quality "
                          "WHERE card_id=? AND sold_at>=?", (card_id, fenetre)).fetchone()[0]:
                return
        db.execute("INSERT INTO estimation_quality(sold_at, card_id, rarity, est, "
                   "base_price, final_price, ecart) VALUES(?,?,?,?,?,?,?)",
                   (now_iso(), card_id or "", r[0], r[1], r[2] or 0, final,
                    round((final - r[1]) / r[1], 4)))
        db.commit()
    except Exception:
        pass


def clore_enchere(db, aid, card_id, base, final, vendu):
    """Archive une enchere terminee : listings + proposals. Sans acheteur, la
    carte repart en file a -10 % (reliste progressive, RELIST_MAX fois) au lieu
    d'expirer sans suite ; chaque vente alimente estimation_quality (estimation
    vs prix reel) pour mesurer la qualite du modele."""
    db.execute("DELETE FROM auction_live WHERE auction_id=?", (aid,))
    db.execute("UPDATE listings SET status='settled', final_price=? WHERE auction_id=?",
               (final if vendu else None, aid))
    if vendu:
        db.execute("""UPDATE proposals SET status='sold', final_price=?, sold_at=?
                      WHERE card_id=? AND status IN ('listed','accepted')""",
                   (final, now_iso(), card_id))
    else:
        prow = db.execute("""SELECT COALESCE(relist,0), base_price, est FROM proposals
                             WHERE card_id=? AND status IN ('listed','accepted')
                             ORDER BY proposed_at DESC LIMIT 1""", (card_id,)).fetchone()
        if prow and prow[0] < RELIST_MAX:
            # -5 % par relance (recherche estimation niveau 2, §6), plancher
            # 0.70 x estimation : on cherche le prix qui vend sans s'effondrer
            est_v = prow[2] if prow[2] else prow[1]
            nprix = max(round(est_v * 0.70, 1), round((prow[1] or 1) * 0.95, 1))
            db.execute("""UPDATE proposals SET status='pending', base_price=?,
                          relist=COALESCE(relist,0)+1
                          WHERE card_id=? AND status IN ('listed','accepted')""",
                       (nprix, card_id))
            log("reliste_programmee", card=card_id[:8], nouveau_prix=nprix,
                essai=prow[0] + 1,
                note="enchere finie sans acheteur : remise en file a -5 %")
        else:
            db.execute("""UPDATE proposals SET status='expiree', final_price=NULL,
                          sold_at=NULL
                          WHERE card_id=? AND status IN ('listed','accepted')""", (card_id,))
    rrow = db.execute("SELECT rarity, est FROM proposals WHERE card_id=? "
                      "ORDER BY proposed_at DESC LIMIT 1", (card_id,)).fetchone()
    if rrow and rrow[0]:
        if vendu:
            db.execute("INSERT INTO rarity_fails(rarity, fails) VALUES(?,0) "
                       "ON CONFLICT(rarity) DO UPDATE SET fails=0", (rrow[0],))
            note_qualite(db, final, card_id=card_id)
        else:
            db.execute("""INSERT INTO rarity_fails(rarity, fails) VALUES(?,1)
                          ON CONFLICT(rarity) DO UPDATE SET fails=fails+1""", (rrow[0],))


def drain_accepted(db, session, max_sends=None):
    """Envoi des propositions acceptees. max_sends=None : remplit TOUS les
    slots libres (jusqu'a MAX_CONCURRENT, 3 s entre chaque POST) — c'est le
    mode par defaut pour que les emplacements de vente restent occupes ;
    max_sends=1 : entretien (1 carte / DRAIN_EVERY). L'acceptation auto des
    propositions reste 1 / passage quel que soit le mode. Les echecs
    transitoires sont RE-FILES (attempts, abandon apres MAX_ATTEMPTS), un
    captcha met tout en pause 5 min (bouton Resolu)."""
    blacklist = interdits_vente(db)
    db.execute("DELETE FROM proposals WHERE status='pending' AND card_id IN "
               "(SELECT card_id FROM proposals WHERE status IN ('accepted','listed'))")
    db.execute("DELETE FROM proposals WHERE status='pending' AND card_id IN "
               "(SELECT card_id FROM listings WHERE status='active')")
    db.commit()
    if _HUMAN_TS[0] and captcha_resolu_ts() > _HUMAN_TS[0]:
        _HUMAN_TS[0] = 0.0
        log("captcha_resolu", note="confirmation panneau : reprise des mises en vente")
    if AUTO_LISTE:
        # l'acceptation auto reste 1 par passage : le remplissage des slots
        # puise dans les accepted deja la, pas dans les nouvelles propositions
        n_auto = db.execute("UPDATE proposals SET status='accepted' WHERE id IN "
                            "(SELECT id FROM proposals WHERE status='pending' ORDER BY score DESC LIMIT 1)").rowcount
        if n_auto:
            db.commit()
            log("auto_ok", n=n_auto,
                note="mode auto : meilleure proposition acceptee sans attente de ok (1 envoi / 90 s)")
    slots = free_slots(db, session)
    own = owned_map(session)
    fill = max(1, min(slots, MAX_CONCURRENT)) if max_sends is None else max_sends
    acc = db.execute("""SELECT id, card_id, base_price, duration_min, is_shiny, title FROM proposals
                     WHERE status='accepted'
                     ORDER BY COALESCE(prio,0) DESC, (COALESCE(est,0)-base_price) DESC LIMIT ?""",
                     (fill,)).fetchall()
    if not acc:
        return
    mots_bl = [b.lower() for b in blacklist_complet(db) if len(b) >= 3]
    for i_envoi, (pid, cid, price, dur, shiny, titre) in enumerate(acc):
        t_bl = (titre or "").lower()
        if cid in blacklist or (t_bl and any(w in t_bl for w in mots_bl)):
            # blacklistee ou en pause de vente APRES son acceptation : on ne
            # la vend pas (le filtre n'etait verifie qu'a la generation des
            # propositions). Controle AVANT le test de slots et avant tout
            # POST : refusee meme quand les slots sont pleins (bug 07/12 :
            # la N64 est restee 'accepted' des heures puis a ete vendue).
            db.execute("UPDATE proposals SET status='refusee' WHERE id=?", (pid,))
            db.commit()
            log("listing_skip", card=cid[:8],
                note="carte interdite depuis son acceptation (blacklist ou pause vente) : retiree de la file")
            continue
        if slots <= 0:
            break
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
            db.execute("UPDATE proposals SET status='listed', attempts=0 WHERE id=?", (pid,))
            slots -= 1
            if slots > 0 and i_envoi < len(acc) - 1:
                time.sleep(3)   # respirer entre 2 mises en vente consecutives
        elif time.time() - _HUMAN_TS[0] < HUMAN_PAUSE:
            log("listing_pause", card=cid[:8], note="captcha site : proposition gardee en file")
            continue
        elif res is None:
            log("listing_skip", card=cid[:8], note="pas de reponse, proposition gardee en file")
            continue
        else:
            # echec transient (429, 5xx, rejet serveur) : on RE-FILE la
            # proposition (les relancer a chaque fois), abandon en 'error'
            # apres MAX_ATTEMPTS essais
            arow = db.execute("SELECT COALESCE(attempts,0) FROM proposals WHERE id=?",
                              (pid,)).fetchone()
            n_att = ((arow[0] if arow else 0) or 0) + 1
            if n_att >= MAX_ATTEMPTS:
                db.execute("UPDATE proposals SET status='error', attempts=? WHERE id=?", (n_att, pid))
                log("listing_error", card=cid[:8], essais=n_att,
                    err=str(res.get("__error__"))[:40],
                    note="abandon apres plusieurs echecs d'envoi")
            else:
                db.execute("UPDATE proposals SET attempts=? WHERE id=?", (n_att, pid))
                log("listing_refile", card=cid[:8], essai=n_att,
                    err=str(res.get("__error__"))[:40],
                    note="echec transient : re-file, nouvel essai au prochain passage (~90 s)")
        db.commit()


def sales_tick(db, session):
    """Scan complet de la collection + nouvelles propositions. SANS envoi :
    l'envoi est fait par drain_accepted (1 carte / 90 s)."""
    blacklist = interdits_vente(db)
    cards = candidates(db, session, blacklist, blacklist_complet(db))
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
    now = datetime.now(timezone.utc)
    cutoff60 = (now - timedelta(days=60)).isoformat()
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
        # ordre de vente (recherche 07/12) : priorite = marge nette / jours de
        # vente estimes (vitesse de cash), x retention potentiel (les perites
        # attendent), x 1.5 si le stock dort depuis plus de 60 j
        prix = compute_base_price(db, e, c.get("rarity", "C"))
        n_card = db.execute("SELECT COUNT(*) FROM sales_cache WHERE card_id=? AND settled_at>=? "
                            "AND (source IS NULL OR source!='price_history')",
                            (c["id"], cutoff60)).fetchone()[0]
        jours = max(3.0, min(120.0, 60.0 / max(n_card, 1)))
        marge = e["estimate"] * 0.87 - prix          # ~13 % de frais estimes
        obt = parse_iso(str(c.get("obtained_at") or ""))
        if obt and obt.tzinfo is None:
            obt = obt.replace(tzinfo=timezone.utc)
        stock_age_j = ((now - obt).total_seconds() / 86400) if obt else 0.0
        score = (marge / jours) * (1.0 - 0.6 * pot / 100.0)
        if stock_age_j > 60:
            score *= 1.5
        scored.append((round(score, 2), e, c, pot, shiny, prix))
    scored.sort(key=lambda t: t[0], reverse=True)

    for s, est, card, pot, shiny, prix in scored:
        if db.execute("SELECT COUNT(*) FROM proposals WHERE status='pending'").fetchone()[0] >= FILE_MAX:
            if time.time() - _FILE_PLEINE_TS[0] > 600:
                _FILE_PLEINE_TS[0] = time.time()
                log("sales_tick", note="file pleine (" + str(FILE_MAX) + "), le reste attend")
            break
        rarity = card.get("rarity", "C")
        price = prix
        duration = pick_duration(db, rarity, est["estimate"])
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
            duration_min, score, proposed_at, status, is_shiny, peu_fiable) VALUES(?,?,?,?,?,?,?,?,?,'pending',?,?)""",
            (card["id"], card.get("wikipedia_title") or card.get("title"),
             rarity, est["estimate"], est["confidence"], price, duration,
             round(s, 1), now_iso(), int(shiny), int(bool(est.get("peu_fiable")))))
        db.commit()
        log("proposal_queued", card=card["id"][:8], rarity=rarity, est=est["estimate"],
            base_price=price, duration=duration, score=round(s, 1), pot=pot,
            shiny=int(shiny), peu_fiable=int(bool(est.get("peu_fiable"))))



def monitor_listings(db, session):
    """Nos encheres actives : GET /api/marketplace/{id} + recoupement /api/marketplace/mine.
    Une enchere absente de 'selling' cote serveur est finie (vendue, expiree ou annulee)
    -> on archive, on libere le slot, on met les propositions a jour.
    Choix 07/12 : des qu'une enchere finit (vendue OU expiree), on relance une
    mise en vente immediatement au lieu d'attendre le prochain drain."""
    rows = db.execute("""SELECT auction_id, card_id, listed_at, base_price, duration_min,
        repriced FROM listings WHERE status='active'""").fetchall()
    if not rows:
        return
    une_fini = False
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
            clore_enchere(db, aid, card_id, base, final, vendu)
            db.commit()
            une_fini = True
            log("sale_settled", card=card_id[:8], est=base,
                final=(final if vendu else None),
                resultat="vendu" if vendu else "expire",
                gain=(round(final - base, 1) if vendu else None),
                note=(None if vendu else "archivee (absente du serveur ou expiree), slot libere"))
            continue
        if a is None or "status" not in a:
            continue
        if st_a == "active":
            # snapshot temps reel pour le panneau (enchere courante, fin
            # serveur, historique des mises)
            maj_auction_live(db, aid, card_id, a,
                             d.get("bids") if isinstance(d, dict) else None)
        if a.get("status") in ("settled", "settled_sold"):
            final = a.get("final_price")
            vendu = final is not None
            clore_enchere(db, aid, card_id, base, final, vendu)
            db.commit()
            une_fini = True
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
    if une_fini:
        # relance immediate (choix 07/12) : une enchere vient de finir
        # (vendue ou expiree), le slot est libre -> on met en vente tout de suite
        drain_accepted(db, session)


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
    if "attempts" not in cols:
        db.execute("ALTER TABLE proposals ADD COLUMN attempts INTEGER DEFAULT 0")
    if "relist" not in cols:
        db.execute("ALTER TABLE proposals ADD COLUMN relist INTEGER DEFAULT 0")
    if "peu_fiable" not in cols:
        db.execute("ALTER TABLE proposals ADD COLUMN peu_fiable INTEGER DEFAULT 0")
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
    start_watchdog(15)  # ~3x le tick de 4 min ; kill + relance si silence anormal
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
                try:
                    sales_tick(db, session)
                    drain_accepted(db, session)
                    monitor_listings(db, session)
                    check_notifications(session)
                except Exception as e:
                    # 19 crashes 'database is locked' le 08/12 : un lock db ne
                    # doit JAMAIS tuer le robot (slots vides pendant la relance)
                    try:
                        db.rollback()
                    except Exception:
                        pass
                    log("tick_erreur", err=str(e)[:80],
                        note="erreur passagere : le robot continue, nouveau tick dans 60 s")
            marque = captcha_resolu_ts()
            prochain_tick = time.time() + LOOP_EVERY + random.uniform(-LOOP_JITTER, LOOP_JITTER)
            prochain_drain = time.time() + DRAIN_EVERY + random.uniform(-DRAIN_JITTER, DRAIN_JITTER)
            prochain_live = time.time() + LIVE_EVERY
            while time.time() < prochain_tick:
                time.sleep(min(5, max(1, prochain_tick - time.time())))
                if captcha_resolu_ts() > marque:
                    break
                if not check_stop() and time.time() >= prochain_drain:
                    # remplit les slots libres, sinon 1 carte / DRAIN_EVERY
                    try:
                        drain_accepted(db, session)
                        monitor_listings(db, session)
                    except Exception as e:
                        try:
                            db.rollback()
                        except Exception:
                            pass
                        log("tick_erreur", err=str(e)[:80],
                            note="erreur passagere entre ticks : le robot continue")
                    prochain_drain = time.time() + DRAIN_EVERY + random.uniform(-DRAIN_JITTER, DRAIN_JITTER)
                elif not check_stop() and time.time() >= prochain_live:
                    # encheres en direct pour le panneau : snapshot frequent
                    # (aucune requete si aucune enchere active)
                    try:
                        monitor_listings(db, session)
                    except Exception as e:
                        try:
                            db.rollback()
                        except Exception:
                            pass
                        log("tick_erreur", err=str(e)[:80],
                            note="erreur passagere (live) : le robot continue")
                    prochain_live = time.time() + LIVE_EVERY
    except KeyboardInterrupt:
        log("stopped")


if __name__ == "__main__":
    main()
