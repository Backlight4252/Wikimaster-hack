"""WikiPanneau v14 - serveur local (127.0.0.1) + interface web (dossier static/).
PIN dans .env (PANEL_PIN, defaut 1234). Aucune ecriture sans double confirmation cote UI.
Actions : valider/refuser propositions (✓ accepte -> l'algo liste au meilleur moment, express 10 min,
✗ refuse + blacklist definitive), stopper/relancer les robots, ouvrir un pack, annuler une enchere."""
import glob
import json
import os
import re
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from wiki_api import (ALLOW_WRITES, BASE_URL, ENV, USER_ID, api_delete, api_get,
                      api_post, connect_db as _wiki_connect_db,
                      ecrire_solde as _wiki_ecrire_solde, gain_realise, log,
                      make_session, now_iso)
from ventes_auto import list_card, note_qualite, qualite_estimation

PORT = int(os.environ.get("PANEL_PORT") or ENV.get("PANEL_PORT", "8765"))  # instance de test : PANEL_PORT=8799 python panneau.py
BASE = os.path.dirname(os.path.abspath(__file__))
STOP_FILE = os.path.join(BASE, "stop.txt")
VU_FILE = os.path.join(BASE, ".panneau_vu.json")

_tokens = {}                # token -> heure d'emission (sessions expirees apres 12 h)
TOKEN_TTL_S = 12 * 3600
_login_fails = [0, 0.0]     # [echecs consecutifs, heure du blocage]
LOGIN_MAX_FAILS = 5
LOGIN_LOCKOUT_S = 30
_balance = {"t": 0.0, "val": None}
_cards_cache = {"t": 0.0, "d": {}}
_mine_cache = {"t": 0.0, "ids": None}

ROBOTS_CONTINU = ("analyse_marche", "packs_auto", "ventes_auto", "sniper", "tresorie")
ROBOTS_CHAINE = ("refresh_cookie", "historique_prix", "sales_from_history",
                 "entrainer_modele", "flip_scan", "analyse_horaire")
ROBOTS_AUTORISES = set(ROBOTS_CONTINU) | set(ROBOTS_CHAINE) | {"lanceur", "panneau"}
CHAINE_HEURES = 6
MIN_VENTES_14J = 3


def connect_db():
    """Connexion bot.db cote panneau : PRAGMA busy_timeout=5000 apres la
    connexion, meme cause que wiki_api (les robots ecrivent en continu dans
    bot.db, un 'database is locked' ne doit plus tuer une requete)."""
    db = _wiki_connect_db()
    db.execute("PRAGMA busy_timeout=5000")
    return db


_SOLDE_ECRITS = {}   # valeur -> ts de la derniere ecriture (garde module-level)


def ecrire_solde(db, valeur):
    """Ecriture solde_reel throttle cote panneau : chaque GET reecrivait la
    MEME valeur (~1272 'database is locked'/24 h). On n'ecrit que si >= 60 s
    depuis la derniere ecriture de cette valeur ; la valeur reste lue fraiche
    par l'appelant, seule l'ecriture est throttle. wiki_api.ecrire_solde
    (utilisee par les robots) reste intacte."""
    cle = repr(valeur)
    ts = time.time()
    if ts - _SOLDE_ECRITS.get(cle, 0.0) < 60:
        return
    _SOLDE_ECRITS[cle] = ts
    _wiki_ecrire_solde(db, valeur)


TRAD = {
    "listing_importe": "Ench\u00e8re d\u00e9tect\u00e9e sur le site (cr\u00e9\u00e9e manuellement) \u2014 ajout\u00e9e \u00e0 Ventes en cours et suivie comme les autres.",
    "session_ok": "Session valide — le robot s'est bien authentifié auprès du site (cookie accepté).",
    "session_failed": "Session expirée (401) — le cookie a été refusé ; lance refresh_cookie.py pour un cookie frais.",
    "session_expired": "Session expirée — le robot s'arrête proprement en attendant un cookie frais.",
    "rate_limited": "Le site demande un ralentissement (429) — pause automatique avant de continuer.",
    "http_error": "Erreur réseau pendant une requête (site injoignable ou timeout).",
    "http_unexpected": "Réponse inattendue du site (statut anormal) — rien de grave si isolé.",
    "post_done": "Écriture envoyée au site avec succès (mise en vente, transfert, paquet…).",
    "dry_run_blocked_write": "Écriture bloquée : mode lecture (double verrou WIKI_DRY_RUN/WIKI_ALLOW_WRITES).",
    "post_rejected": "Le site a REFUSÉ une écriture (statut 4xx/5xx) — action non rejouée automatiquement.",
    "delete_done": "Annulation d'enchère acceptée par le site.",
    "delete_rejected": "Annulation d'enchère refusée par le site (statut anormal).",
    "delete_error": "Erreur réseau pendant une annulation — résultat incertain, vérifie l'enchère sur le site.",
    "rate_limited_abandon": "Limitation du site (429) persistante — la requête a été abandonnée (borne de tentatives).",
    "backoff_coordonne": "Pause 429 GLOBALE déclenchée — TOUS les robots ralentissent ensemble quelques secondes/minutes (le site limite le compte, pas un robot).",
    "backoff_erreur": "Coordination 429 indisponible (base occupée ?) — repli local, le robot continue.",
    "watchdog_kill": "Un robot ne loggait plus (blocage réseau typique) — tué et relancé automatiquement par le lanceur (auto-réparation).",
    "deal_score": "Aubaine détectée par le flip scanner : prix demandé très sous la médiane des ventes réelles (net de frais). Lecture seule — rien n'est acheté.",
    "drain_stopped_uncertain": "Résultat d'ouverture de paquet INCERTAIN — aucun nouveau POST, vérifie le compte sur le site.",
    "proposal_queued": "Nouvelle carte proposée à la vente — elle attend ta validation dans « À valider ».",
    "manual_listing": "Mise en vente déclenchée (validation manuelle ou express).",
    "listing_rejected": "Le site a REFUSÉ une mise en vente — regarde le détail (carte non possédée, limite serveur…).",
    "listing_skip": "Mise en vente sautée — la carte n'est plus possédée (déjà vendue/transférée), proposition retirée.",
    "sale_settled": "Vente terminée — enchère réglée : vendue (avec gain) ou expirée sans acheteur, slot libéré.",
    "reprice_due": "Enchère sans offre à mi-durée — un reprice (baisser le prix) serait possible.",
    "notification": "Notification du site reçue (enchère gagnée, surenchérie, échange… — voir le détail).",
    "notification_keys": "Structure de notification découverte (debug, une seule fois).",
    "notification_data_keys": "Structure du détail de notification découverte (debug, une seule fois).",
    "notifications_shape": "Format de /api/notifications analysé (debug, une seule fois).",
    "pack_opened": "Paquet ouvert avec succès — regarde les cartes tirées dans les détails.",
    "pack_open_dry_run": "Ouverture de paquet simulée (mode lecture, rien n'a été dépensé).",
    "pack_none_available": "Aucun paquet disponible — le site régénère les paquets, le robot attend.",
    "pack_open_uncertain": "Résultat d'ouverture incertain — le paquet n'est PAS rejoué (sécurité anti-double-dépense).",
    "pack_open_bad_response": "Réponse anormale du site à l'ouverture d'un paquet — à vérifier sur le site.",
    "waiting_regen": "Attente de la régénération des paquets (compte à rebours dans le détail).",
    "drain_done": "Vidage des paquets disponibles terminé.",
    "drain_stopped_human_check": "ARRÊT : le site exige une vérification humaine (captcha) — complète-la dans Firefox puis relance.",
    "card_pulled": "Nouvelle carte tirée d'un paquet et ajoutée à la collection.",
    "market_scan": "Scan du marché terminé — les enchères en cours du site sont enregistrées.",
    "ending_scan": "Scan des enchères bientôt terminées — alimente les candidats snipe.",
    "collection_refresh": "Collection analysée — estimations recalculées et valeur du portefeuille mise à jour.",
    "collection_scan": "Collection re-scannée depuis le site (inventaire des cartes possédées).",
    "collection_shape_unexpected": "Format de collection inattendu (debug) — l'analyse a quand même continué.",
    "flip_opportunity": "Opportunité de flip détectée (achat-revente rentable potentielle).",
    "snipe_candidate": "Candidat snipe : enchère finissant dans moins de 5 min à prix très bas vs estimation.",
    "human_verification_required": "Vérification humaine (captcha) requise par le site — arrêt propre du robot.",
    "post_error": "Erreur pendant une écriture — résultat incertain, l'action n'est JAMAIS rejouée automatiquement.",
    "stopped": "Robot arrêté proprement (stop.txt ou fermeture).",
    "panneau_action": "Action déclenchée depuis le panneau (validation, express, refus, stop…).",
    "sales_tick": "Cycle de vente exécuté — drain de la file acceptée vers les enchères (3 par tick max).",
    "history_probe": "Sonde d'historique de prix : une carte supplémentaire interrogée (reprise possible si arrêt).",
    "history_done": "Sonde d'historique terminée — les ventes réelles alimentent le modèle de prix.",
    "transferts_envoye": "Transfert envoyé (cartes et/ou wikibidous) vers le compte cible.",
    "auction_get_shape": "Structure de /api/marketplace/{id} découverte (debug, une seule fois).",
    "lanceur_chaine": "Le lanceur démarre la chaîne périodique de 6 h.",
    "log tourne": "Rotation de log : fichier trop gros (>5 Mo), archivé en .old.",
    "abandonne": "Le lanceur a abandonné après plusieurs tentatives — regarde les détails.",
    "site_verif": "Vérification du site (verifie_site.py) — bilan de santé : session, endpoints, captcha.",
    "stats_ever": "Stats « depuis toujours » (stats_ever.py) — cartes tirées, vendues, gain net du bot.",
    "site_structure": "Le format d'une réponse de l'API a changé ou manque d'un champ attendu — "
                      "un robot peut se mettre à échouer silencieusement, à investiguer.",
}


def tail(path, n):
    try:
        # errors="replace" : ventes_auto.log contient parfois des octets
        # cp1252 (ex. "œ") — le mode strict levait un UnicodeDecodeError
        # qui cassait l affichage des logs de ce robot (170 fois)
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()[-n:]
    except FileNotFoundError:
        return []


def get_balance():
    now = time.time()
    if _balance["val"] is None or now - _balance["t"] > 60:
        bal = api_get(make_session(), "/api/wikibidous")
        _balance["val"] = bal.get("balance") if isinstance(bal, dict) else None
        _balance["t"] = now
    return _balance["val"]


def trad_event(ev):
    return TRAD.get(ev, ev)


def reconcile_listings(db):
    """Verite serveur (60 s max) : toute enchere 'active' chez nous mais absente de
    /api/marketplace/mine 'selling' est finie -> archivee (le site ne renvoie plus
    les encheres terminees, il faut ce recoupement sinon elles restent affichees)."""
    now = time.time()
    if _mine_cache["t"] and now - _mine_cache["t"] < 60:
        return
    _mine_cache["t"] = now
    mine = api_get(make_session(), "/api/marketplace/mine")
    if not isinstance(mine, dict):
        _mine_cache["ids"] = None
        return
    ids = {s.get(k) for s in (mine.get("selling") or [])
           for k in ("id", "auction_id") if isinstance(s, dict) and s.get(k)}
    _mine_cache["ids"] = ids
    connus = {r[0]: r[1] for r in db.execute("SELECT auction_id, status FROM listings").fetchall()}
    try:
        n_selling = int(mine.get("sellingCount") or 0)
    except Exception:
        n_selling = 0
    actives = db.execute("SELECT COUNT(*) FROM listings WHERE status='active'").fetchone()[0]
    if n_selling > actives:
        for page in range(1, 4):
            d = api_get(make_session(), "/api/marketplace",
                        params={"page": page, "limit": 50, "sort": "ending_soon"})
            if not isinstance(d, dict):
                break
            for a in d.get("auctions") or []:
                if not isinstance(a, dict) or (a.get("status") or "active") != "active":
                    continue
                if a.get("seller_id") != USER_ID:
                    continue
                aid = a.get("id") or a.get("auction_id")
                if not aid or connus.get(aid) == "active":
                    continue
                connus[aid] = "active"
                fin = None
                try:
                    fin = datetime.fromisoformat(str(a.get("end_at")).replace("Z", "+00:00"))
                    if fin.tzinfo is None:
                        fin = fin.replace(tzinfo=timezone.utc)
                except Exception:
                    fin = None
                reste = (max(1, round((fin - datetime.now(timezone.utc)).total_seconds() / 60))
                         if fin else None)
                db.execute("INSERT OR REPLACE INTO listings(auction_id, card_id, listed_at, base_price, duration_min, status) "
                           "VALUES(?,?,?,?,?,'active')",
                           (aid, a.get("card_id"), now_iso(),
                            (a.get("base_amount") or a.get("starting_price") or a.get("price")),
                            reste))
                db.commit()
                log("listing_importe", auction=str(aid)[:8], card=str(a.get("card_id") or "?")[:8],
                    source="creee manuellement sur le site")
            if not d.get("hasMore"):
                break
        db.commit()
    rows = db.execute("SELECT auction_id, card_id, listed_at, duration_min "
                      "FROM listings WHERE status='active'").fetchall()
    for aid, card_id, listed_at, dur in rows:
        if aid in ids:
            continue
        d = api_get(make_session(), "/api/marketplace/" + aid)
        a = d.get("auction") if isinstance(d, dict) and isinstance(d.get("auction"), dict) \
            else (d if isinstance(d, dict) else None)
        final = a.get("final_price") if isinstance(a, dict) else None
        st_a = a.get("status") if isinstance(a, dict) else None
        vendu = final is not None or st_a in ("settled_sold", "sold")
        fini = vendu or (st_a is not None and st_a != "active")
        if not fini and st_a is not None:
            continue
        if not fini:
            age = None
            try:
                debut = datetime.fromisoformat(listed_at)
                if debut.tzinfo is None:
                    debut = debut.replace(tzinfo=timezone.utc)
                age = (datetime.now(timezone.utc) - debut).total_seconds() / 60
            except Exception:
                age = None
            if age is not None and age > (dur or 10) + 10:
                fini = True
        if not fini:
            continue
        db.execute("DELETE FROM auction_live WHERE auction_id=?", (aid,))
        db.execute("UPDATE listings SET status='settled', final_price=? WHERE auction_id=?",
                   (final if vendu else None, aid))
        if vendu:
            db.execute("""UPDATE proposals SET status='sold', final_price=?, sold_at=?
                          WHERE card_id=? AND status IN ('listed','accepted')""",
                       (final, now_iso(), card_id))
            note_qualite(db, final, card_id=card_id)
        else:
            # meme regle que ventes_auto.clore_enchere : reliste progressive a
            # -5 % (4 fois max, plancher 0.70 x estimation) au lieu d'expirer
            # sans suite — sinon le panneau annulait les relistes decidees par
            # le robot
            prow = db.execute("""SELECT COALESCE(relist,0), base_price, est FROM proposals
                                 WHERE card_id=? AND status IN ('listed','accepted')
                                 ORDER BY proposed_at DESC LIMIT 1""", (card_id,)).fetchone()
            if prow and prow[0] < 4:
                est_v = prow[2] if prow[2] else prow[1]
                nprix = max(round(est_v * 0.70, 1), round((prow[1] or 1) * 0.95, 1))
                db.execute("""UPDATE proposals SET status='pending', base_price=?,
                              relist=COALESCE(relist,0)+1
                              WHERE card_id=? AND status IN ('listed','accepted')""",
                           (nprix, card_id))
            else:
                db.execute("""UPDATE proposals SET status='expiree', final_price=NULL,
                              sold_at=NULL
                              WHERE card_id=? AND status IN ('listed','accepted')""", (card_id,))
        db.commit()
        log("sale_settled", card=card_id[:8], final=(final if vendu else None),
            resultat=("vendu" if vendu else "expire"),
            note="archivee par le panneau (absente du serveur), slot libere")
    db.commit()


def cards_index(session):
    """Index card_id -> (image, wiki, atk/def) depuis /api/my-collection. Cache 5 min.
    Pagination complete avec preuve de fin (page courte ou hasMore=False) :
    un index incomplet ne remplace JAMAIS le cache precedent (AUD-32).
    AUD 2026-12-06 : la collection a depasse 750 cartes (1548) -> le plafond de
    15 pages n'etait jamais atteint avec preuve de fin, le cache n'etait JAMAIS
    ecrit et chaque fiche refaisait ~15 appels API (40 s). Plafond porte a 80
    pages (4000 cartes) : largement au-dessus de la taille reelle."""
    now = time.time()
    if _cards_cache["d"] and now - _cards_cache["t"] < 300:
        return _cards_cache["d"]
    out = {}
    complete = False
    for page in range(80):
        d = api_get(session, "/api/my-collection",
                    params={"page": page, "stats": 0, "sort": "rarity"})
        items = (d or {}).get("collection") or []
        for item in items:
            c = item.get("card") or item
            out[c.get("id")] = {
                "img": c.get("image_url"), "wiki": c.get("wikipedia_url"),
                "wt": c.get("wikipedia_title"),
                "atk": c.get("atk") if c.get("atk") is not None else c.get("attack"),
                "df": c.get("def") if c.get("def") is not None else c.get("defense"),
                "pv": c.get("pageviews"), "q": c.get("q_score")}
        if len(items) < 50 or (isinstance(d, dict) and d.get("hasMore") is False):
            complete = True
            break
    if complete and out:
        _cards_cache["d"] = out
        _cards_cache["t"] = now
    return _cards_cache["d"] or out


def card_detail(card_id):
    """Fiche carte : analytics + ventes + historique de prix, tout en local (bot.db)."""
    db = connect_db()
    a = db.execute("""SELECT title, rarity, is_shiny, q_score, pageviews, copies, est_now,
        potential, recommendation FROM collection_analytics WHERE card_id=?""",
                   (card_id,)).fetchone()
    sales = db.execute("""SELECT final_price, settled_at, is_shiny FROM sales_cache
        WHERE card_id=? ORDER BY settled_at DESC LIMIT 25""", (card_id,)).fetchall()
    hist = db.execute("""SELECT bucket, start, avg, min, max, count FROM price_history
        WHERE card_id=? ORDER BY start""", (card_id,)).fetchall()
    p = db.execute("""SELECT status, base_price, duration_min, proposed_at FROM proposals
        WHERE card_id=? ORDER BY proposed_at DESC LIMIT 1""", (card_id,)).fetchone()
    db.close()
    try:
        meta = cards_index(make_session()).get(card_id) or {}
    except Exception:
        meta = {}
    return {"id": card_id, "title": (a[0] if a else card_id[:8]), "rarity": (a[1] if a else "?"),
            "shiny": bool(a[2]) if a else False, "q": (a[3] if a else None),
            "pv": (a[4] if a else None), "copies": (a[5] if a else None),
            "est": (a[6] if a else None), "pot": (a[7] if a else None),
            "reco": (a[8] if a else None), "sales": sales, "hist": hist,
            "prop": p, "meta": meta}


def _ensure(db):
    db.execute("CREATE TABLE IF NOT EXISTS proposals(id INTEGER PRIMARY KEY AUTOINCREMENT, card_id TEXT, title TEXT, rarity TEXT, est REAL, conf REAL, base_price REAL, duration_min INTEGER, score REAL, proposed_at TEXT, status TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS blacklist(card_id TEXT PRIMARY KEY, title TEXT, added_at TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS vente_stop(card_id TEXT PRIMARY KEY, title TEXT, added_at TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS collection_value_history(snapshot_date TEXT PRIMARY KEY, total REAL, n_cards INTEGER)")
    db.execute("CREATE TABLE IF NOT EXISTS ventes_site(nid TEXT PRIMARY KEY, titre TEXT, prix REAL, ts TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS flux_wb(nid TEXT PRIMARY KEY, type_n TEXT, titre TEXT, montant REAL, ts TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS collection_analytics(card_id TEXT PRIMARY KEY, title TEXT, rarity TEXT, is_shiny INTEGER, q_score REAL, pageviews INTEGER, copies INTEGER, est_now REAL, potential REAL, recommendation TEXT)")
    cols = {r[1] for r in db.execute("PRAGMA table_info(collection_analytics)").fetchall()}
    for col in ("source", "category"):
        if col not in cols:
            db.execute("ALTER TABLE collection_analytics ADD COLUMN " + col)
    cols = {r[1] for r in db.execute("PRAGMA table_info(proposals)").fetchall()}
    if "final_price" not in cols:
        db.execute("ALTER TABLE proposals ADD COLUMN final_price REAL")
    if "sold_at" not in cols:
        db.execute("ALTER TABLE proposals ADD COLUMN sold_at TEXT")
    if "prio" not in cols:
        db.execute("ALTER TABLE proposals ADD COLUMN prio INTEGER DEFAULT 0")
    if "is_shiny" not in cols:
        db.execute("ALTER TABLE proposals ADD COLUMN is_shiny INTEGER DEFAULT 0")
    if "peu_fiable" not in cols:
        db.execute("ALTER TABLE proposals ADD COLUMN peu_fiable INTEGER DEFAULT 0")
    db.commit()



def _hloc(ts):
    try:
        d = datetime.fromisoformat(ts)
        if d.tzinfo:
            d = d.astimezone()
        return d.strftime("%d/%m %H:%M:%S")
    except Exception:
        return (ts or "")[11:19]


def _graphe_point(db):
    tot = db.execute("SELECT COALESCE(SUM(est_now*COALESCE(copies,1)),0), COUNT(*) "
                     "FROM collection_analytics").fetchone()
    if not tot or not tot[1]:
        return
    key = datetime.now().strftime("%Y-%m-%dT%H:00")
    last = db.execute("SELECT MAX(snapshot_date) FROM collection_value_history").fetchone()[0]
    if last != key:
        db.execute("INSERT OR REPLACE INTO collection_value_history(snapshot_date,total,n_cards) "
                   "VALUES(?,?,?)", (key, round(tot[0], 1), tot[1]))
        db.commit()
    if db.execute("SELECT COUNT(*) FROM collection_value_history").fetchone()[0] < 5:
        try:
            with open(os.path.join(BASE, "log.jsonl"), encoding="utf-8") as f:
                for line in f:
                    if "collection_refresh" not in line:
                        continue
                    try:
                        e = json.loads(line)
                    except Exception:
                        continue
                    if e.get("event") != "collection_refresh" or not e.get("total_value"):
                        continue
                    try:
                        d = datetime.fromisoformat(e["ts"]).astimezone()
                        k = d.strftime("%Y-%m-%dT%H:00")
                    except Exception:
                        continue
                    db.execute("INSERT OR IGNORE INTO collection_value_history"
                               "(snapshot_date,total,n_cards) VALUES(?,?,?)",
                               (k, e["total_value"], e.get("cards") or 0))
            db.commit()
        except OSError:
            pass


_VENTES_F = {"pos": 0, "ino": None}


def _sync_ventes_site(db):
    """Ventes detectees via les notifications du site (marketplace_auction_sold).
    Complete ce que monitor_listings / reconcile n'ont pas vu : ventes faites
    hors du bot ou archivees a tort. Reprise incrementale de log.jsonl."""
    path = os.path.join(BASE, "log.jsonl")
    try:
        stt = os.stat(path)
    except OSError:
        return
    ino = getattr(stt, "st_ino", None)
    if _VENTES_F["ino"] is not None and ino != _VENTES_F["ino"]:
        _VENTES_F["pos"] = 0
    _VENTES_F["ino"] = ino
    if stt.st_size < _VENTES_F["pos"]:
        _VENTES_F["pos"] = 0
    if stt.st_size == _VENTES_F["pos"]:
        return
    with open(path, encoding="utf-8", errors="replace") as f:
        f.seek(_VENTES_F["pos"])
        nouveau = f.read()
        _VENTES_F["pos"] = f.tell()
    for line in nouveau.splitlines():
        if "marketplace_auction_sold" not in line and "marketplace_auction_won" not in line:
            continue
        try:
            e = json.loads(line)
        except Exception:
            continue
        type_n = e.get("type")
        if type_n not in ("marketplace_auction_sold", "marketplace_auction_won"):
            continue
        msg = str(e.get("msg") or "")
        m = re.search(chr(171) + r"\s*(.+?)\s*" + chr(187), msg)
        titre = m.group(1).strip() if m else ""
        mp = re.search(r"pour (\d+(?:[.,]\d+)?) wikibidous", msg)
        try:
            prix = (float(e["prix"]) if e.get("prix") is not None
                    else (float(mp.group(1).replace(",", ".")) if mp else None))
        except Exception:
            prix = None
        if not titre or prix is None:
            continue
        ts = e.get("ts") or now_iso()
        nid = str(e.get("id") or (titre + "@" + ts))
        if type_n == "marketplace_auction_sold":
            # traite UNE seule notification par nid : le state se reconstruit
            # toutes les 5 s, sans ce garde les updates (et la ligne
            # estimation_quality) seraient reejoues a chaque passe
            nouveau = db.execute("SELECT COUNT(*) FROM ventes_site WHERE nid=?",
                                 (nid,)).fetchone()[0] == 0
            db.execute("INSERT OR IGNORE INTO ventes_site(nid, titre, prix, ts) VALUES(?,?,?,?)",
                       (nid, titre, prix, ts))
            if nouveau:
                db.execute("""UPDATE proposals SET status='sold', final_price=?, sold_at=?
                              WHERE title=? AND status IN ('expiree','listed','accepted')""",
                           (prix, ts, titre))
                db.execute("""UPDATE proposals SET final_price=?, sold_at=?
                              WHERE title=? AND status='sold' AND final_price IS NULL""",
                           (prix, ts, titre))
                note_qualite(db, prix, titre=titre)
        db.execute("INSERT OR IGNORE INTO flux_wb(nid, type_n, titre, montant, ts) VALUES(?,?,?,?,?)",
                   (nid, "vente" if type_n == "marketplace_auction_sold" else "achat",
                    titre, prix, ts))
    db.commit()


_STATE = {"data": None, "t": 0.0}
_state_lock = threading.Lock()


def compute_state():
    """Snapshot cache : servi immediatement, reconstruit en arriere-plan au max
    toutes les 20 s. Un build peut prendre 15-40 s (human_sleep + appels site) :
    sans cache, chaque requete navigateur refaisait tous les appels et le
    dashboard restait vide des que le site ralentissait."""
    now = time.time()
    if _STATE["data"] is not None and now - _STATE["t"] < 20:
        return _STATE["data"]
    if _state_lock.acquire(False):
        try:
            _STATE["data"] = _build_state()
            _STATE["t"] = time.time()
        except Exception:
            import traceback
            log("state_erreur", err=traceback.format_exc()[-500:])
            if _STATE["data"] is not None:
                _STATE["t"] = now - 10
        finally:
            _state_lock.release()
        return _STATE["data"]
    if _STATE["data"] is not None:
        return _STATE["data"]
    for _ in range(90):
        time.sleep(0.5)
        if _STATE["data"] is not None:
            return _STATE["data"]
    # premier build toujours pas fini (15-40 s) : on previent l'UI au lieu
    # de servir un etat vide que l'utilisateur prend pour "plus de cartes"
    return {"auth": True, "balance": None, "generated_at": None, "etat_initial": True}


def _build_state():
    db = connect_db()
    _ensure(db)
    try:
        reconcile_listings(db)
    except Exception:
        import traceback
        log("reconcile_erreur", err=traceback.format_exc()[-500:])
    st = {}
    st["auth"] = True
    st["balance"] = get_balance()
    if st["balance"] is not None:
        ecrire_solde(db, float(st["balance"]))   # solde reel persiste, relu par le dashboard
    st["allow_writes"] = ALLOW_WRITES
    _graphe_point(db)
    _sync_ventes_site(db)
    # gain realise mutualise : FIFO par titre vivant dans wiki_api (evite la duplication)
    st["gain_realise"] = round(gain_realise(db), 1)
    hist = db.execute("SELECT snapshot_date, total, n_cards FROM collection_value_history "
                      "ORDER BY snapshot_date DESC LIMIT 60").fetchall()
    st["portfolio"] = {"hist": hist[::-1], "total": hist[0][1] if hist else None,
                       "n_cards": hist[0][2] if hist else None}
    liq = dict(db.execute("""SELECT card_id, COUNT(*) FROM sales_cache
        WHERE settled_at >= datetime('now', '-14 day') GROUP BY card_id""").fetchall())
    st["liq14"] = liq
    tous = db.execute("""SELECT title, rarity, is_shiny, est_now, copies, potential, recommendation,
        card_id, source, category FROM collection_analytics""").fetchall()
    non_commune = [t for t in tous if "ommune" not in str(t[9] or "").lower()]
    avec_ventes = [t for t in non_commune
                   if str(t[8] or "").startswith(("pooling", "card_sales"))]
    st["top"] = sorted(avec_ventes, key=lambda t: (t[3] or 0) * (t[4] or 1), reverse=True)[:8]
    if not st["top"]:
        st["top"] = sorted(non_commune, key=lambda t: (t[3] or 0) * (t[4] or 1), reverse=True)[:8]
    st["croissance"] = sorted(non_commune, key=lambda t: t[5] or 0, reverse=True)[:5]
    st["essoufflees"] = sorted([t for t in tous if t[6] in ("sell", "sell-lot")],
                               key=lambda t: (t[3] or 0), reverse=True)[:5]
    st["defaussables"] = sorted([t for t in tous if t[6] == "defausser"],
                                key=lambda t: (t[3] or 0))[:8]
    st["pending"] = db.execute("""SELECT id, card_id, title, rarity, est, conf, base_price, duration_min,
        score, proposed_at, COALESCE(peu_fiable,0) FROM proposals WHERE status='pending' ORDER BY score DESC LIMIT 60""").fetchall()
    st["vente_stop"] = db.execute(
        "SELECT card_id, title, added_at FROM vente_stop ORDER BY added_at DESC LIMIT 40").fetchall()
    st["shiny_ids"] = {r[0] for r in db.execute(
        "SELECT id FROM proposals WHERE is_shiny=1 AND status IN ('pending','accepted')").fetchall()}
    st["accepted"] = db.execute("""SELECT id, card_id, title, rarity, est, conf, base_price, duration_min,
        proposed_at, COALESCE(prio,0), score, COALESCE(peu_fiable,0) FROM proposals WHERE status='accepted'
        ORDER BY COALESCE(prio,0) DESC, (COALESCE(est,0)-base_price) DESC LIMIT 60""").fetchall()
    st["decisions"] = db.execute("""SELECT title, status, base_price, proposed_at FROM proposals
        WHERE status NOT IN ('pending','accepted') ORDER BY proposed_at DESC LIMIT 60""").fetchall()
    st["listings"] = db.execute("""SELECT l.card_id, l.base_price, l.duration_min, l.listed_at,
        COALESCE(c.title, l.card_id), c.est_now FROM listings l
        LEFT JOIN collection_analytics c ON c.card_id = l.card_id
        WHERE l.status='active' ORDER BY l.listed_at DESC""").fetchall()
    nxt_end = None
    for l in st["listings"]:
        try:
            d = datetime.fromisoformat(l[3])
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
            end = d + timedelta(minutes=l[2] or 10)
            if nxt_end is None or end < nxt_end:
                nxt_end = end
        except Exception:
            continue
    if nxt_end is not None:
        sec = max(0, int((nxt_end - datetime.now(timezone.utc)).total_seconds()))
        st["next_free_epoch"] = int(datetime.now(timezone.utc).timestamp()) + sec
        st["next_free_min"] = round(sec / 60, 1)
    else:
        st["next_free_epoch"] = None
        st["next_free_min"] = None
    # enchères en direct : snapshot tenu à jour par ventes_auto.monitor_listings
    # (enchère courante, fin serveur, historique des mises) — plus de simulation
    st["auctions"] = []
    try:
        # start_at present seulement apres la migration wiki_api (robot relance) :
        # repli sans start_at pendant la fenetre de redemarrage
        _cols = {r[1] for r in db.execute("PRAGMA table_info(auction_live)")}
        _sel = ("auction_id, card_id, title, current_bid, bid_count, end_at,"
                " base_price, updated_at, bids_json"
                + (", start_at" if "start_at" in _cols else ""))
        for row in db.execute("SELECT " + _sel + " FROM auction_live ORDER BY end_at").fetchall():
            aid, cid, tit, cb, bc, e_at, bp, upd, bj = row[:9]
            s_at = row[9] if len(row) > 9 else None
            mises = []
            try:
                for b in json.loads(bj or "[]"):
                    mises.append({"amt": b.get("amount"),
                                  "who": str(b.get("who") or "?"),
                                  "ts": str(b.get("ts") or "")})
            except Exception:
                pass
            st["auctions"].append({"aid": aid, "card_id": cid, "title": tit,
                                   "current_bid": cb, "bid_count": bc,
                                   "end_at": e_at, "base_price": bp,
                                   "start_at": s_at,
                                   "updated_at": upd, "bids": mises})
    except Exception:
        st["auctions"] = []
    vendues = [list(r) for r in db.execute("""SELECT card_id, title, rarity, base_price, final_price, est, sold_at
        FROM proposals WHERE status='sold' AND final_price IS NOT NULL
        ORDER BY sold_at DESC LIMIT 25""").fetchall()]
    titres_vus = {str(r[1]) for r in vendues}
    for titre, prix, ts in db.execute(
            "SELECT titre, prix, ts FROM ventes_site ORDER BY ts DESC").fetchall():
        if titre and titre not in titres_vus and len(vendues) < 25:
            prow = db.execute("SELECT rarity, base_price FROM proposals WHERE title=? "
                              "ORDER BY proposed_at DESC LIMIT 1", (titre,)).fetchone()
            vendues.append([None, titre, (prow[0] if prow and prow[0] else ""),
                            (prow[1] if prow else None), prix, None, ts])
            titres_vus.add(titre)
    st["vendues"] = vendues
    st["bilan"] = db.execute("""SELECT COUNT(*), COALESCE(SUM(final_price-base_price),0),
        COALESCE(SUM(final_price-est),0) FROM proposals
        WHERE status='sold' AND final_price IS NOT NULL""").fetchone()
    try:
        st["estim_qualite"] = qualite_estimation(db)
    except Exception:
        st["estim_qualite"] = None
    db.close()
    entries = []
    for line in tail(os.path.join(BASE, "log.jsonl"), 300):
        try:
            e = json.loads(line)
        except Exception:
            continue
        entries.append((line, e))
    entries.reverse()
    parsed = [e for _, e in entries]
    seuil_401 = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
    st["alerte_401"] = sum(1 for e in parsed if e.get("event") == "session_failed"
                           and str(e.get("ts", "")) >= seuil_401)
    st["logs"] = [{"ts": _hloc(e.get("ts", "")), "event": e.get("event"),
                   "trad": trad_event(e.get("event", "")),
                   "det": " \u00b7 ".join(str(k) + " = " + str(v) for k, v in e.items()
                                          if k not in ("ts", "event"))[:200],
                   "raw": line[:220]}
                  for line, e in entries[:200]]
    st["notifs"] = [{"ts": _hloc(e.get("ts", "")), "msg": str(e.get("msg", "")), "type": e.get("type", "")}
                    for e in parsed if e.get("event") == "notification"][:30]
    st["opps"] = [{"event": e.get("event"), "msg": " ".join(str(v) for k, v in e.items()
                   if k not in ("ts", "event"))[:150]}
                  for e in parsed if e.get("event") in ("snipe_candidate", "flip_opportunity")][:10]
    robots = []
    for nom in ROBOTS_CONTINU + ROBOTS_CHAINE + ("lanceur",):
        if nom in ROBOTS_CHAINE:
            f = os.path.join(BASE, nom + "_chaine.log")
            typ = "chaine"
        elif nom == "lanceur":
            f = os.path.join(BASE, "lanceur.log")
            typ = "systeme"
        else:
            f = os.path.join(BASE, nom + ".log")
            typ = "continu"
        try:
            age = time.time() - os.path.getmtime(f)
        except OSError:
            age = None
        r = {"nom": nom, "type": typ, "fichier": os.path.basename(f),
             "age_min": (round(age / 60, 1) if age is not None else None),
             "vivant": (age is not None and age < 900)}
        if typ == "chaine" and age is not None:
            r["next_min"] = max(0, round(CHAINE_HEURES * 60 - age / 60))
        robots.append(r)
    st["robots"] = robots
    vu = {}
    try:
        vu = json.load(open(VU_FILE, encoding="utf-8"))
    except Exception:
        pass
    st["vu_at"] = vu.get("closed_at")
    st["vu_total"] = vu.get("total")
    st["human_check"] = _human_state(parsed)
    st["captcha_url"] = ENV.get("CAPTCHA_URL", "https://www.wiki-masters.com/marketplace")
    try:
        st["imgs"] = {cid: m.get("img") for cid, m in _cards_cache["d"].items() if m.get("img")}
    except Exception:
        st["imgs"] = {}
    st["generated_at"] = now_iso()
    return st


def _human_state(parsed):
    """Pour CHAQUE domaine (packs, vente) : heure de la derniere verification
    humaine NON suivie d'une reprise LIEE a ce domaine. parsed = evenements du
    plus recent au plus ancien. Les deux domaines sont independants : un captcha
    sur l ouverture des packs n affiche pas la banderole des mises en vente, et
    inversement. La banderole d un domaine s efface seule des qu un evenement de
    reprise LIE a CE domaine est plus recent que son dernier captcha :
      - packs  : un paquet reellement ouvert (pack_opened / card_pulled / drain_done) ;
      - vente  : une mise en ligne acceptee (post_done 201 sur /api/marketplace)
                 ou la confirmation « Resolu » du panneau (captcha_resolu).
    Un post_done generique (transfert, autre vente) ne ferme plus l incident."""
    domaines = {
        "packs": {
            "cap": {"pack_human_check", "drain_stopped_human_check"},
            "rec": {"pack_opened", "card_pulled", "drain_done", "captcha_resolu"},
        },
        "vente": {
            "cap": {"listing_pause", "human_verification_required",
                    "human_check_requis", "drain_stopped_human_check_vente"},
            "rec": {"captcha_resolu"},
        },
    }
    out = {"packs": "", "vente": ""}
    for domaine, regles in domaines.items():
        idx_cap = idx_rec = None
        for i, e in enumerate(parsed[:120]):
            event = str(e.get("event", ""))
            blob = (event + " " + str(e.get("msg", "")) + " "
                    + str(e.get("res", "")) + " " + str(e.get("detail", "")) + " "
                    + str(e.get("action", ""))).lower()
            if event in regles["cap"]:
                cap = True
            elif event in regles["rec"]:
                cap = False
            elif "captcha" in blob or "anti-bot" in blob \
                    or "human_verification_required" in blob \
                    or "verification humaine" in blob or "vérification humaine" in blob:
                # captcha signalé par son texte sur un evenement non etiquete :
                # rattache au domaine vente (marketplace), sauf event packs connu
                cap = domaine == "vente" and event not in domaines["packs"]["cap"]
            else:
                cap = False
            rec = event in regles["rec"] or (
                domaine == "vente" and event == "post_done"
                and "/api/marketplace" in str(e.get("path", "")))
            if cap and idx_cap is None:
                idx_cap = i
            if rec and idx_rec is None:
                idx_rec = i
            if idx_cap is not None and idx_rec is not None:
                break
        if idx_cap is not None and (idx_rec is None or idx_rec > idx_cap):
            out[domaine] = parsed[idx_cap].get("ts", "")[11:19]
    return out


def do_validate(q):
    pid, action, mode = q.get("id"), q.get("action"), q.get("mode", "defaut")
    db = connect_db()
    _ensure(db)
    row = db.execute("SELECT card_id, title, base_price, duration_min, status FROM proposals WHERE id=?",
                     (pid,)).fetchone()
    if not row:
        db.close()
        return {"err": "proposition inconnue"}
    card_id, title, price, dur, status = row
    if status not in ("pending",):
        db.close()
        return {"err": "deja traitee"}
    if action == "non":
        db.execute("UPDATE proposals SET status='refusee' WHERE id=?", (pid,))
        # Blacklist durable : bot.db = source de verite (survit a l'edition
        # manuelle de blacklist.txt, cause de la vente de Nintendo 64 le
        # 07/12/2026), le fichier reste le relai lisible/editable.
        db.execute("CREATE TABLE IF NOT EXISTS blacklist("
                   "card_id TEXT PRIMARY KEY, title TEXT, added_at TEXT)")
        db.execute("INSERT OR REPLACE INTO blacklist(card_id, title, added_at) VALUES(?,?,?)",
                   (card_id, title, time.strftime("%Y-%m-%dT%H:%M:%S")))
        db.commit()
        db.close()
        with open(os.path.join(BASE, "blacklist.txt"), "a", encoding="utf-8") as f:
            f.write(card_id + "\n")
            if title and len(title.strip()) >= 3:
                f.write(title.strip() + "\n")
        log("panneau_action", action="refus", card=card_id[:8], title=title)
        return {"ok": "refusee + blacklistee"}
    if mode == "express":
        srow = db.execute("SELECT is_shiny FROM proposals WHERE id=?", (pid,)).fetchone()
        shiny = bool(srow and srow[0])
        res = list_card(make_session(), db, card_id, price, 10, shiny)
        ok = bool(res and not res.get("__error__"))
        db.execute("UPDATE proposals SET status=? WHERE id=?",
                   ("listed" if ok else "error", pid))
        db.commit()
        db.close()
        log("panneau_action", action="express", card=card_id[:8], title=title, res=str(res)[:80])
        return {"ok": "listee express" if ok else "echec listing", "detail": str(res)[:120]}
    db.execute("UPDATE proposals SET status='accepted' WHERE id=?", (pid,))
    db.commit()
    db.close()
    log("panneau_action", action="accepte", card=card_id[:8], title=title, note="l'algo choisit le moment")
    return {"ok": "acceptee, mise en file"}


def do_reorder(q):
    pid, direction = q.get("id"), q.get("dir", "up")
    db = connect_db()
    _ensure(db)
    row = db.execute("SELECT card_id FROM proposals WHERE id=? AND status='accepted'", (pid,)).fetchone()
    if not row:
        db.close()
        return {"err": "proposition non acceptee"}
    if direction == "up":
        p = db.execute("SELECT COALESCE(MAX(prio),0)+1 FROM proposals WHERE status='accepted'").fetchone()[0]
    else:
        p = db.execute("SELECT COALESCE(MIN(prio),0)-1 FROM proposals WHERE status='accepted'").fetchone()[0]
    db.execute("UPDATE proposals SET prio=? WHERE id=?", (p, pid))
    db.commit()
    db.close()
    log("panneau_action", action="reorder_" + direction, card=row[0][:8], prio=p)
    return {"ok": "ordre mis a jour"}


def do_action(q):
    typ = q.get("type")
    if typ == "stop":
        with open(STOP_FILE, "w", encoding="utf-8") as f:
            f.write(now_iso() + "\n")
        log("panneau_action", action="stop_robots")
        return {"ok": "stop.txt ecrit, arret propre sous 60 s"}
    if typ == "relancer":
        if os.path.exists(STOP_FILE):
            os.remove(STOP_FILE)
        subprocess.Popen(["cmd", "/c", "start", "/min", "demarre_tout.bat"], cwd=BASE,
                         creationflags=0x08000000)
        log("panneau_action", action="relancer_robots")
        return {"ok": "relance lancee"}
    if typ == "refresh_cookie":
        try:
            r = subprocess.run([sys.executable, "refresh_cookie.py"], cwd=BASE,
                               capture_output=True, text=True, timeout=90,
                               creationflags=subprocess.CREATE_NO_WINDOW)
        except subprocess.TimeoutExpired:
            log("panneau_action", action="refresh_cookie", ok=False)
            return {"err": "refresh_cookie trop long (>90 s) — réessaie"}
        ok = r.returncode == 0
        log("panneau_action", action="refresh_cookie", ok=ok)
        if ok:
            return {"ok": "cookie rafraîchi depuis Firefox — les robots le reprennent tout seuls (~1 min)"}
        # le script n'imprime jamais le token, seulement les noms de cookies
        lines = [l for l in ((r.stdout or "") + (r.stderr or "")).splitlines() if l.strip()]
        return {"err": " — ".join(lines[-2:]) or "echec refresh_cookie (code " + str(r.returncode) + ")"}
    if typ == "redemarrer":
        subprocess.Popen(["cmd", "/c", "start", "/min", "redemarre_tout.bat"], cwd=BASE,
                         creationflags=0x08000000)
        log("panneau_action", action="redemarrer_tout")
        return {"ok": "redemarrage lance : recharge la page dans ~60 s"}
    if typ == "pack":
        if not ALLOW_WRITES:
            return {"err": "ecritures desactivees (ALLOW_WRITES=0 dans .env)"}
        res = api_post(make_session(), "/api/packs/open")
        if res is None or "__error__" in res:
            log("panneau_action", action="pack", res=str(res)[:80])
            return {"err": "echec ouverture (voir logs)"}
        if res.get("error") or res.get("message"):
            wait = res.get("next_regen_at")
            human = "human" in str(res).lower()
            log("panneau_action", action="pack", res=str(res)[:120])
            if human:
                return {"err": "VERIFICATION HUMAINE REQUISE — clique le lien ci-dessus", "human": True}
            return {"err": "pas de paquet" + ((" regen a " + str(wait)) if wait else "")}
        cards = res.get("cards") or []
        return {"ok": "paquet ouvert : " + str(len(cards)) + " cartes",
                "cartes": [str((c.get("card", c) or {}).get("wikipedia_title", "?")) for c in cards]}
    if typ == "annuler" and q.get("id"):
        aid = str(q["id"]).strip()
        res = api_delete(make_session(), "/api/marketplace/", ident=aid)
        if isinstance(res, dict) and res.get("__blocked__"):
            return {"err": "ecritures desactivees (verrou central WIKI_DRY_RUN/WIKI_ALLOW_WRITES)"}
        if isinstance(res, dict) and res.get("__error__") == "invalid_id":
            return {"err": "identifiant d'enchere invalide"}
        if isinstance(res, dict) and res.get("__error__"):
            if res.get("__sent__"):
                return {"err": "annulation au resultat incertain - verifie l'enchere sur le site avant de retenter"}
            return {"err": "annulation non envoyee (" + str(res.get("__error__")) + ")"}
        log("panneau_action", action="annuler", id=aid[:8], res=str(res)[:80])
        return {"ok": "annulee"}
    if typ == "jamais" and q.get("id"):
        # Ne jamais vendre : annule l'enchere active eventuelle sur le site,
        # puis meme geste que le refus (blacklist durable db + fichier) —
        # le drain ventes_auto refuse ainsi la carte a son prochain passage.
        cid = str(q["id"]).strip()
        titre = str(q.get("titre") or "").strip()
        db = connect_db()
        if not titre:
            trow = db.execute("""SELECT title FROM proposals WHERE card_id=? AND title IS NOT NULL
                                 UNION ALL SELECT title FROM auction_live WHERE card_id=?
                                 LIMIT 1""", (cid, cid)).fetchone()
            if trow and trow[0]:
                titre = str(trow[0])
        aid = str(q.get("aid") or "").strip()
        if not aid:
            lrow = db.execute("SELECT auction_id FROM listings WHERE card_id=? AND status='active'"
                              " ORDER BY listed_at DESC LIMIT 1", (cid,)).fetchone()
            if lrow:
                aid = str(lrow[0])
        db.execute("UPDATE proposals SET status='refusee' WHERE card_id=?"
                   " AND status IN ('pending','accepted')", (cid,))
        db.execute("CREATE TABLE IF NOT EXISTS blacklist("
                   "card_id TEXT PRIMARY KEY, title TEXT, added_at TEXT)")
        db.execute("INSERT OR REPLACE INTO blacklist(card_id, title, added_at) VALUES(?,?,?)",
                   (cid, titre, time.strftime("%Y-%m-%dT%H:%M:%S")))
        db.commit()
        db.close()
        with open(os.path.join(BASE, "blacklist.txt"), "a", encoding="utf-8") as f:
            f.write(cid + "\n")
            if titre and len(titre.strip()) >= 3:
                f.write(titre.strip() + "\n")
        annule = "pas d'enchere active"
        if aid:
            res = api_delete(make_session(), "/api/marketplace/", ident=aid)
            if isinstance(res, dict) and res.get("__blocked__"):
                annule = "verrou ecriture actif : enchere TOUJOURS en ligne, annule-la sur le site"
            elif isinstance(res, dict) and res.get("__error__"):
                annule = "annulation au resultat incertain : verifie l'enchere sur le site"
            else:
                annule = "enchere annulee sur le site"
        log("panneau_action", action="jamais_vendre", card=cid[:8], title=titre, annule=annule)
        return {"ok": "Ne jamais vendre : " + titre + " blacklistee — " + annule
                      + " (retirable en enlevant la ligne de blacklist.txt et de la table blacklist)"}
    if typ == "pas_vente" and q.get("id"):
        # Pause de vente (REVERSIBLE) : meme geste que « Jamais » (annule
        # l'enchere active, refuse les propositions) MAIS sans blacklist —
        # la carte va dans la table vente_stop et sort de la liste de vente
        # jusqu'au bouton « Reprendre ».
        cid = str(q["id"]).strip()
        titre = str(q.get("titre") or "").strip()
        db = connect_db()
        if not titre:
            trow = db.execute("""SELECT title FROM proposals WHERE card_id=? AND title IS NOT NULL
                                 UNION ALL SELECT title FROM auction_live WHERE card_id=?
                                 LIMIT 1""", (cid, cid)).fetchone()
            if trow and trow[0]:
                titre = str(trow[0])
        aid = str(q.get("aid") or "").strip()
        if not aid:
            lrow = db.execute("SELECT auction_id FROM listings WHERE card_id=? AND status='active'"
                              " ORDER BY listed_at DESC LIMIT 1", (cid,)).fetchone()
            if lrow:
                aid = str(lrow[0])
        db.execute("UPDATE proposals SET status='refusee' WHERE card_id=?"
                   " AND status IN ('pending','accepted')", (cid,))
        db.execute("CREATE TABLE IF NOT EXISTS vente_stop("
                   "card_id TEXT PRIMARY KEY, title TEXT, added_at TEXT)")
        db.execute("INSERT OR REPLACE INTO vente_stop(card_id, title, added_at) VALUES(?,?,?)",
                   (cid, titre, time.strftime("%Y-%m-%dT%H:%M:%S")))
        db.commit()
        db.close()
        annule = "pas d'enchere active"
        if aid:
            res = api_delete(make_session(), "/api/marketplace/", ident=aid)
            if isinstance(res, dict) and res.get("__blocked__"):
                annule = "verrou ecriture actif : enchere TOUJOURS en ligne, annule-la sur le site"
            elif isinstance(res, dict) and res.get("__error__"):
                annule = "annulation au resultat incertain : verifie l'enchere sur le site"
            else:
                annule = "enchere annulee sur le site"
        log("panneau_action", action="pas_vente", card=cid[:8], title=titre, annule=annule)
        return {"ok": "Vente suspendue : " + titre + " — " + annule
                      + " (reversible : bouton Reprendre)"}
    if typ == "reprendre_vente" and q.get("id"):
        cid = str(q["id"]).strip()
        db = connect_db()
        _ensure(db)
        n = db.execute("DELETE FROM vente_stop WHERE card_id=?", (cid,)).rowcount
        db.commit()
        db.close()
        log("panneau_action", action="reprendre_vente", card=cid[:8], retiree=bool(n))
        if not n:
            return {"err": "carte non trouvee dans les pauses de vente"}
        return {"ok": "Vente reautorisée : la carte repart au prochain scan (quelques min)"}
    if typ == "captcha_ok":
        with open(os.path.join(BASE, "captcha_resolu.flag"), "w", encoding="utf-8") as f:
            f.write(now_iso() + "\n")
        log("captcha_resolu", note="bouton panneau : reprise demandee")
        return {"ok": "confirmé : les mises en vente reprennent au prochain tick du robot"}
    if typ == "vu":
        db = connect_db()
        _ensure(db)
        tot = db.execute("SELECT total FROM collection_value_history "
                         "ORDER BY snapshot_date DESC LIMIT 1").fetchone()
        db.close()
        json.dump({"closed_at": now_iso(), "total": (tot[0] if tot else None)},
                  open(VU_FILE, "w", encoding="utf-8"))
        return {"ok": "marque comme vu"}
    if typ in ("robot_stop", "robot_start", "robot_restart") and q.get("robot"):
        return action_robot(q["robot"], typ)
    if typ == "robot_log" and q.get("robot"):
        return log_robot(q["robot"])
    if typ in ("jamais", "annuler", "pas_vente", "reprendre_vente"):
        return {"err": "id de carte manquant"}
    return {"err": "action inconnue"}


def _pid_de(nom):
    """PIDs des processus python(w) qui executent <nom>.py (ou _chaine).
    nom provient TOUJOURS de la liste blanche ROBOTS_AUTORISES (validee par
    l'appelant) : aucune entree externe n'entre dans la commande PowerShell."""
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-CimInstance Win32_Process | Where-Object {$_.CommandLine -match '" + nom + "' "
             "-and $_.CommandLine -match 'python'} | Select-Object -ExpandProperty ProcessId"],
            capture_output=True, text=True, timeout=20,
            creationflags=subprocess.CREATE_NO_WINDOW).stdout
        return [int(x) for x in out.split() if x.strip().isdigit()]
    except Exception:
        return []


def action_robot(nom, typ):
    if nom not in ROBOTS_AUTORISES:
        return {"err": "robot non autorise : " + str(nom)[:40]}
    script = nom + ".py"
    if not os.path.exists(os.path.join(BASE, script)):
        return {"err": "script inconnu : " + script}
    if os.environ.get("WIKI_TEST") == "1" and typ in ("robot_stop", "robot_restart"):
        # Garde-fou suite de tests (08/12) : la suite tuait le VRAI sniper en
        # appelant action_robot("sniper","robot_stop") -> taskkill /F sur les
        # PIDs Win32 reels (l'isolation WIKI_DB_FILE/WIKI_LOG_FILE ne couvre
        # pas ce chemin). En mode test : refus propre, aucun process touche.
        # Production : WIKI_TEST jamais pose, comportement inchange.
        return {"err": "WIKI_TEST=1 : " + typ + " refuse (aucun process vivant touche)"}
    if typ in ("robot_stop", "robot_restart"):
        for pid in _pid_de(nom):
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, timeout=20,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        log("panneau_action", action=typ, robot=nom)
    if typ in ("robot_start", "robot_restart"):
        pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        if not os.path.exists(pyw):
            pyw = sys.executable
        # stdout -> fichier log, comme le lanceur : sinon le robot tourne mais
        # son .log ne bouge plus et l onglet Sante le dit "inactif" (bug vu
        # sur Sniper). PYTHONIOENCODING comme env_utf8() du lanceur.
        nomlog = nom + ("_chaine.log" if nom in ROBOTS_CHAINE else ".log")
        f = open(os.path.join(BASE, nomlog), "a", encoding="utf-8", buffering=1)
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUNBUFFERED"] = "1"
        try:
            subprocess.Popen([pyw, script], cwd=BASE, stdout=f, stderr=subprocess.STDOUT,
                             creationflags=0x08000000, env=env)
        finally:
            f.close()
        log("panneau_action", action=typ, robot=nom)
        return {"ok": nom + " relance" if typ == "robot_restart" else nom + " lance"}
    return {"ok": nom + " arrete"}


def log_robot(nom):
    if nom not in ROBOTS_AUTORISES:
        return {"err": "robot non autorise"}
    if nom in ROBOTS_CHAINE:
        f = os.path.join(BASE, nom + "_chaine.log")
    elif nom == "lanceur":
        f = os.path.join(BASE, "lanceur.log")
    else:
        f = os.path.join(BASE, nom + ".log")
    lignes = tail(f, 80)
    return {"ok": True, "fichier": os.path.basename(f), "lignes": lignes}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _auth(self):
        tok = self.headers.get("X-Auth", "")
        emis = _tokens.get(tok)
        if emis is None:
            return False
        if time.time() - emis > TOKEN_TTL_S:
            _tokens.pop(tok, None)
            return False
        return True

    def _body(self):
        n = int(self.headers.get("Content-Length", 0) or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return {}

    STATIC = {"style.css": "text/css; charset=utf-8", "app.js": "text/javascript; charset=utf-8"}

    def _fichier(self, rel, ctype):
        """Sert un fichier statique relu a chaque requete : la refonte de l'UI
        est visible en rafraichissant, sans redemarrer le serveur."""
        try:
            with open(os.path.join(BASE, rel), "rb") as f:
                b = f.read()
        except OSError:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._fichier("static/index.html", "text/html; charset=utf-8")
            return
        if self.path.startswith("/static/"):
            nom = self.path[len("/static/"):].split("?")[0]
            ctype = self.STATIC.get(nom)
            if ctype:
                self._fichier("static/" + nom, ctype)
                return
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path == "/api/state" and self._auth():
            try:
                snap = compute_state()
                if isinstance(snap, dict):
                    snap = dict(snap)
                    snap["state_age_seconds"] = (round(time.time() - _STATE["t"], 1)
                                                 if _STATE["t"] else None)
                self._json(snap)
            except Exception:
                import traceback
                log("state_erreur", err=traceback.format_exc()[-500:])
                self._json({"err": "erreur serveur, voir panneau.log"}, 500)
            return
        if self.path.startswith("/api/card/") and self._auth():
            self._json(card_detail(self.path[len("/api/card/"):]))
            return
        self._json({"err": "non autorise"}, 401)

    def do_POST(self):
        q = self._body()
        if self.path == "/api/login":
            now = time.time()
            if _login_fails[0] >= LOGIN_MAX_FAILS and now - _login_fails[1] < LOGIN_LOCKOUT_S:
                self._json({"err": "trop d'essais, reessaie dans 30 s"}, 429)
                return
            if str(q.get("pin")) == str(ENV.get("PANEL_PIN", "1234")):
                _login_fails[0] = 0
                tok = os.urandom(16).hex()
                _tokens[tok] = now
                self._json({"ok": True, "tok": tok,
                            "pin_defaut": ENV.get("PANEL_PIN", "1234") == "1234"})
            else:
                _login_fails[0] += 1
                _login_fails[1] = now
                self._json({"err": "mauvais PIN"}, 401)
            return
        if not self._auth():
            self._json({"err": "non autorise"}, 401)
            return
        # Une exception (ex. SQLite 'database is locked') ne doit pas tuer la
        # requete sans reponse : l'UI attend ok OU err a chaque POST.
        try:
            if self.path == "/api/validate":
                self._json(do_validate(q))
            elif self.path == "/api/reorder":
                self._json(do_reorder(q))
            elif self.path == "/api/action":
                self._json(do_action(q))
            else:
                self._json({"err": "route inconnue"}, 404)
        except Exception as e:
            import traceback
            log("post_erreur", err=traceback.format_exc()[-500:])
            self._json({"err": "erreur interne : " + str(e)[:60]}, 500)



def _precharge():
    """Rechauffe l'index des cartes (images, wiki, atk/def) en arriere-plan
    pour que l'ouverture d'une fiche soit instantanee."""
    while True:
        try:
            cards_index(make_session())
        except Exception:
            pass
        time.sleep(600)


def _rafraichi_state():
    """Garde le snapshot a jour meme sans visiteur (rebuild au plus toutes les 20 s)."""
    while True:
        try:
            compute_state()
        except Exception:
            pass
        time.sleep(15)


# --- Garde anti-double-lancement (motif repris de dashboard.py) -----------
# Constat du 07/12/2026 : DEUX process panneau ont ete vus en train
# d'ecouter 127.0.0.1:8765 en meme temps (le SO_REUSEADDR de
# ThreadingHTTPServer le permet sous Windows) -> les requetes partaient au
# hasard vers l'ancien ou le nouveau code, comportement erratique du
# panneau. Le lock .panneau_lock (PID du panneau courant) impose un seul
# serveur, comme dashboard.lock pour le dashboard.
# Aucun effet de bord a l'import : ces fonctions ne touchent a rien tant
# qu'elles ne sont pas appelees ; le garde n'est ARME que dans le bloc
# __main__ ci-dessous (la suite de tests importe panneau sans devoir tuer
# le panneau de production ni creer le lock).
PANNEAU_LOCK = os.path.join(BASE, ".panneau_lock")


def vivant(pid):
    """True si un process python porte ce PID (defaut prudent : True)."""
    try:
        out = subprocess.run(["tasklist", "/FI", "PID eq " + str(pid)],
                             capture_output=True, text=True,
                             creationflags=subprocess.CREATE_NO_WINDOW).stdout.lower()
        return "python" in out
    except Exception:
        return True


def deja_lance():
    """True si le lock designe un panneau encore vivant."""
    try:
        with open(PANNEAU_LOCK) as f:
            pid = int(f.read().strip())
    except Exception:
        return False
    return vivant(pid)


def tuer_precedent():
    """Tue le panneau designe par le lock (s'il existe) et supprime le lock."""
    try:
        with open(PANNEAU_LOCK) as f:
            pid = int(f.read().strip())
    except Exception:
        return
    try:
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    except Exception:
        pass
    try:
        os.remove(PANNEAU_LOCK)
    except OSError:
        pass


if __name__ == "__main__":
    # Garde arme UNIQUEMENT ici (jamais a l'import) : tue l'instance
    # precedente, refuse de demarrer si elle repond encore (taskkill en
    # echec), ecrit le lock puis le supprime en finally meme si
    # serve_forever leve.
    tuer_precedent()
    if deja_lance():
        print("WikiPanneau deja vivant (lock .panneau_lock) — pas de second "
              "serveur sur le port " + str(PORT) + ", arret.")
        sys.exit(0)
    with open(PANNEAU_LOCK, "w") as f:
        f.write(str(os.getpid()))
    threading.Thread(target=_precharge, daemon=True).start()
    threading.Thread(target=_rafraichi_state, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    APP_VERSION = "v14"
    print("WikiPanneau " + APP_VERSION + " sur http://127.0.0.1:" + str(PORT)
          + " — PIN dans .env (PANEL_PIN) — heures en UTC")
    try:
        srv.serve_forever()
    finally:
        try:
            os.remove(PANNEAU_LOCK)
        except OSError:
            pass
