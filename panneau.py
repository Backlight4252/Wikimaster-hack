"""WikiPanneau v13 - serveur local (127.0.0.1) + interface web.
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
                      api_post, connect_db, log, make_session, now_iso)
from ventes_auto import list_card

PORT = 8765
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
}


def tail(path, n):
    try:
        with open(path, encoding="utf-8") as f:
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
        db.execute("UPDATE listings SET status='settled', final_price=? WHERE auction_id=?",
                   (final if vendu else None, aid))
        db.execute("""UPDATE proposals SET status=?, final_price=?, sold_at=?
                      WHERE card_id=? AND status IN ('listed','accepted')""",
                   ("sold" if vendu else "expiree", final if vendu else None,
                    now_iso() if vendu else None, card_id))
        log("sale_settled", card=card_id[:8], final=(final if vendu else None),
            resultat=("vendu" if vendu else "expire"),
            note="archivee par le panneau (absente du serveur), slot libere")
    db.commit()


def cards_index(session):
    """Index card_id -> (image, wiki, atk/def) depuis /api/my-collection. Cache 5 min.
    Pagination complete avec preuve de fin (page courte ou hasMore=False) :
    un index incomplet ne remplace JAMAIS le cache precedent (AUD-32)."""
    now = time.time()
    if _cards_cache["d"] and now - _cards_cache["t"] < 300:
        return _cards_cache["d"]
    out = {}
    complete = False
    for page in range(15):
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
    db.commit()



def _hloc(ts):
    try:
        d = datetime.fromisoformat(ts)
        if d.tzinfo:
            d = d.astimezone()
        return d.strftime("%H:%M:%S")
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
            db.execute("INSERT OR IGNORE INTO ventes_site(nid, titre, prix, ts) VALUES(?,?,?,?)",
                       (nid, titre, prix, ts))
            db.execute("""UPDATE proposals SET status='sold', final_price=?, sold_at=?
                          WHERE title=? AND status IN ('expiree','listed','accepted')""",
                       (prix, ts, titre))
            db.execute("""UPDATE proposals SET final_price=?, sold_at=?
                          WHERE title=? AND status='sold' AND final_price IS NULL""",
                       (prix, ts, titre))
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
    for _ in range(40):
        time.sleep(0.5)
        if _STATE["data"] is not None:
            return _STATE["data"]
    return {"auth": True, "balance": None, "generated_at": None}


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
    st["allow_writes"] = ALLOW_WRITES
    _graphe_point(db)
    _sync_ventes_site(db)
    achats_par_titre = {}
    for titre_a, montant_a in db.execute(
            "SELECT titre, montant FROM flux_wb WHERE type_n='achat' ORDER BY ts"):
        achats_par_titre.setdefault(titre_a, []).append(montant_a)
    gain_realise = 0.0
    for titre_v, montant_v in db.execute(
            "SELECT titre, montant FROM flux_wb WHERE type_n='vente' ORDER BY ts"):
        file_a = achats_par_titre.get(titre_v)
        if file_a:
            gain_realise += montant_v - file_a.pop(0)
        else:
            gain_realise += montant_v
    st["gain_realise"] = round(gain_realise, 1)
    st["couts"] = {t: q[0] for t, q in achats_par_titre.items() if q}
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
    st["essoufflees"] = sorted([t for t in tous if t[6] == "sell"],
                               key=lambda t: (t[3] or 0), reverse=True)[:5]
    st["pending"] = db.execute("""SELECT id, card_id, title, rarity, est, conf, base_price, duration_min,
        score, proposed_at FROM proposals WHERE status='pending' ORDER BY score DESC LIMIT 60""").fetchall()
    st["shiny_ids"] = {r[0] for r in db.execute(
        "SELECT id FROM proposals WHERE is_shiny=1 AND status IN ('pending','accepted')").fetchall()}
    st["accepted"] = db.execute("""SELECT id, card_id, title, rarity, est, conf, base_price, duration_min,
        proposed_at, COALESCE(prio,0), score FROM proposals WHERE status='accepted'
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
    st["logs"] = [{"ts": _hloc(e.get("ts", "")), "event": e.get("event"),
                   "trad": trad_event(e.get("event", "")),
                   "det": " \u00b7 ".join(str(k) + " = " + str(v) for k, v in e.items()
                                          if k not in ("ts", "event"))[:200],
                   "raw": line[:220]}
                  for line, e in entries[:200]]
    st["notifs"] = [{"ts": _hloc(e.get("quand") or e.get("ts", "")),
                     "msg": str(e.get("msg", "")), "type": e.get("type", "")}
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
    """Heure de la derniere verification humaine NON suivie d'une reussite.
    parsed = evenements du + recent au + ancien. La banderole s efface seule
    des qu'un evenement de reprise LIE a la meme situation (paquet reellement
    ouvert, mise sniper passee, captcha resolu) est plus recent que le dernier
evenement captcha. Un post_done generique ne ferme plus l'incident : un
transfert ou une autre vente reussie ne prouve rien sur le robot bloque."""
    recov = {"captcha_resolu", "pack_opened", "card_pulled", "drain_done", "sniper_bid"}
    idx_cap = idx_rec = None
    for i, e in enumerate(parsed[:120]):
        blob = (str(e.get("event", "")) + " " + str(e.get("msg", "")) + " "
                + str(e.get("res", "")) + " " + str(e.get("detail", "")) + " "
                + str(e.get("action", ""))).lower()
        cap = ("captcha" in blob or "anti-bot" in blob
               or "human_verification_required" in blob or "human_check_requis" in blob
               or "pack_human_check" in blob or "drain_stopped_human_check" in blob
               or "vérification humaine" in blob or "verification humaine" in blob)
        rec = e.get("event") in recov
        if cap and idx_cap is None:
            idx_cap = i
        if rec and idx_rec is None:
            idx_rec = i
        if idx_cap is not None and idx_rec is not None:
            break
    if idx_cap is not None and (idx_rec is None or idx_rec > idx_cap):
        return parsed[idx_cap].get("ts", "")[11:19]
    return ""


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
        db.commit()
        db.close()
        with open(os.path.join(BASE, "blacklist.txt"), "a", encoding="utf-8") as f:
            f.write(card_id + "\n")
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
            capture_output=True, text=True, timeout=20).stdout
        return [int(x) for x in out.split() if x.strip().isdigit()]
    except Exception:
        return []


def action_robot(nom, typ):
    if nom not in ROBOTS_AUTORISES:
        return {"err": "robot non autorise : " + str(nom)[:40]}
    script = nom + ".py"
    if not os.path.exists(os.path.join(BASE, script)):
        return {"err": "script inconnu : " + script}
    if typ in ("robot_stop", "robot_restart"):
        for pid in _pid_de(nom):
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, timeout=20)
        log("panneau_action", action=typ, robot=nom)
    if typ in ("robot_start", "robot_restart"):
        pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        if not os.path.exists(pyw):
            pyw = sys.executable
        subprocess.Popen([pyw, script], cwd=BASE, creationflags=0x08000000)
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

    def do_GET(self):
        if self.path == "/":
            b = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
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
        if self.path == "/api/validate":
            self._json(do_validate(q))
        elif self.path == "/api/reorder":
            self._json(do_reorder(q))
        elif self.path == "/api/action":
            self._json(do_action(q))
        else:
            self._json({"err": "route inconnue"}, 404)


PAGE = r"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<title>WikiPanneau</title><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><rect width='32' height='32' rx='8' fill='%230c0d0c'/><text x='16' y='23' font-size='19' font-weight='bold' text-anchor='middle' fill='%2331c46f'>W</text></svg>">
<style>
:root{--bg:#0a0b0a;--txt:#eef2ee;--mut:#8b958b;--acc:#31c46f;--acc2:#7ce8a8;--or:#e8c34a;--rouge:#ff5d5d;
--glass:rgba(20,24,21,.62);--line:rgba(255,255,255,.08)}
*{box-sizing:border-box;margin:0;padding:0}
html{scrollbar-color:#2c312c transparent}
body{background:var(--bg);color:var(--txt);font-family:-apple-system,'Segoe UI Variable','Segoe UI',Inter,system-ui,sans-serif;
display:flex;height:100vh;overflow:hidden;font-variant-numeric:tabular-nums}
body::before{content:'';position:fixed;inset:0;pointer-events:none;z-index:0;
background:radial-gradient(700px 420px at 8% -6%,rgba(49,196,111,.10),transparent 60%),
radial-gradient(640px 400px at 100% 108%,rgba(232,195,74,.06),transparent 60%)}
.glass{background:var(--glass);border:1px solid var(--line);border-radius:18px;
backdrop-filter:blur(22px) saturate(1.35);-webkit-backdrop-filter:blur(22px) saturate(1.35);
box-shadow:0 12px 34px rgba(0,0,0,.45)}
nav{position:relative;z-index:2;width:236px;flex:none;padding:20px 14px 16px;display:flex;flex-direction:column;gap:3px;
border-right:1px solid var(--line);background:rgba(14,16,14,.72);backdrop-filter:blur(22px)}
.logo{font-size:21px;font-weight:800;letter-spacing:-.3px;margin:2px 6px 20px}
.logo .w{color:var(--acc)}
.logo small{display:block;font-size:10.5px;font-weight:500;color:var(--mut);letter-spacing:1.6px;text-transform:uppercase;margin-top:3px}
nav a{display:flex;align-items:center;gap:11px;padding:10px 13px;border-radius:12px;color:var(--mut);cursor:pointer;
font-size:14px;font-weight:500;border:1px solid transparent;transition:all .15s}
nav a svg{width:17px;height:17px;flex:none;opacity:.85}
nav a:hover{background:rgba(255,255,255,.045);color:var(--txt)}
nav a.on{background:linear-gradient(135deg,rgba(49,196,111,.17),rgba(49,196,111,.05));color:#e2f7ea;
border-color:rgba(49,196,111,.28);box-shadow:inset 0 1px 0 rgba(255,255,255,.05)}
nav a .bdg{margin-left:auto;min-width:22px;text-align:center;border-radius:8px;padding:1px 7px;font-size:11.5px;font-weight:700;
background:rgba(255,255,255,.07);color:var(--mut)}
nav a .bdg.hot{background:var(--acc);color:#04130a;box-shadow:0 2px 10px rgba(49,196,111,.4)}
nav .foot{margin-top:auto;padding:12px 8px 2px;color:var(--mut);font-size:11.5px;line-height:1.7;border-top:1px solid var(--line)}
nav .foot b{color:var(--acc2);font-size:14px}
main{position:relative;z-index:1;flex:1;overflow-y:auto;padding:26px 34px 60px}
.top{position:sticky;top:-26px;z-index:5;display:flex;justify-content:space-between;align-items:center;gap:12px;
padding:14px 0 14px;margin-bottom:14px;background:linear-gradient(rgba(10,11,10,.92),rgba(10,11,10,.75) 75%,transparent);
backdrop-filter:blur(8px)}
.top h2{font-size:19px;font-weight:700;letter-spacing:-.2px}
.top .sub{color:var(--mut);font-size:12px;font-weight:400;margin-top:2px}
.pills{display:flex;gap:8px}
.pill2{display:flex;flex-direction:column;align-items:flex-end;padding:7px 14px;border-radius:14px;
background:rgba(255,255,255,.045);border:1px solid var(--line)}
.pill2 .l{font-size:10px;text-transform:uppercase;letter-spacing:.8px;color:var(--mut)}
.pill2 .v{font-size:15px;font-weight:700}
.pill2.rr .v{color:var(--acc2)}.pill2.or .v{color:var(--or)}
.banner{display:flex;align-items:center;gap:14px;padding:14px 18px;border-radius:16px;margin-bottom:16px;flex-wrap:wrap;
background:linear-gradient(135deg,rgba(255,93,93,.16),rgba(255,93,93,.07));border:1px solid rgba(255,93,93,.4);
box-shadow:0 8px 30px rgba(255,93,93,.12)}
.banner b{color:#ffb3b3}
.banner.captcha{cursor:pointer;animation:pulseCap 1.6s ease-in-out infinite}
.banner.captcha:hover{border-color:rgba(255,93,93,.7)}
.banner .btn{white-space:nowrap}
@keyframes pulseCap{0%,100%{box-shadow:0 8px 30px rgba(255,93,93,.12)}50%{box-shadow:0 8px 40px rgba(255,93,93,.38)}}
.banner span{color:var(--mut);font-size:13px}
.banner a{color:#fff;font-weight:700;text-decoration:underline;text-underline-offset:3px;margin-left:auto;white-space:nowrap}
.hero{display:flex;gap:26px;align-items:center;justify-content:space-between;padding:24px 28px;margin-bottom:16px;flex-wrap:wrap}
.hero .big{font-size:42px;font-weight:800;letter-spacing:-1.2px;
background:linear-gradient(95deg,#e8c34a,#f6e27a 55%,#e8c34a);-webkit-background-clip:text;background-clip:text;color:transparent}
.hero .lab{font-size:11px;text-transform:uppercase;letter-spacing:1.2px;color:var(--mut);margin-bottom:5px}
.delta{display:inline-flex;align-items:center;gap:6px;margin-top:9px;padding:4px 11px;border-radius:999px;font-size:12.5px;font-weight:700}
.delta.up{background:rgba(49,196,111,.14);color:var(--acc2)}.delta.dn{background:rgba(255,93,93,.14);color:#ff9d9d}
.delta .when{color:var(--mut);font-weight:500}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:13px;margin-bottom:16px}
.kcard{padding:15px 18px;border-radius:16px}
.kcard .l{font-size:11px;text-transform:uppercase;letter-spacing:.9px;color:var(--mut)}
.kcard .v{font-size:24px;font-weight:750;margin-top:5px}
h3{font-size:14px;font-weight:700;letter-spacing:-.1px;margin:22px 0 10px;display:flex;align-items:center;gap:8px}
h3 .hint{font-weight:400;font-size:12px;color:var(--mut)}
.panel{border-radius:16px;overflow:hidden}
table{width:100%;border-collapse:collapse;font-size:13.5px}
td,th{padding:10px 14px;border-bottom:1px solid rgba(255,255,255,.045);text-align:left;vertical-align:middle}
table th{white-space:nowrap}
table td:first-child{max-width:340px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
table td .ttl{display:inline-block;max-width:300px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;vertical-align:bottom}
tr:last-child td{border-bottom:0}
th{color:var(--mut);font-weight:600;font-size:11px;text-transform:uppercase;letter-spacing:.7px}
tr:hover td{background:rgba(255,255,255,.02)}
.rt{display:inline-flex;align-items:center;gap:5px;border-radius:8px;padding:2px 9px;font-size:11.5px;font-weight:700;letter-spacing:.4px}
.r-C{background:rgba(154,165,160,.15);color:#b8c2bd}.r-PC{background:rgba(88,166,255,.14);color:#7cb8ff}
.r-R{background:rgba(49,196,111,.14);color:var(--acc2)}.r-SR{background:rgba(176,108,255,.16);color:#c9a0ff}
.r-UR{background:rgba(255,140,66,.15);color:#ffa76b}
.r-L{background:linear-gradient(135deg,rgba(232,195,74,.22),rgba(232,195,74,.08));color:#f2d876;box-shadow:0 0 12px rgba(232,195,74,.22)}
.shiny{color:var(--or);text-shadow:0 0 8px rgba(232,195,74,.5)}
.btn{border-radius:12px;padding:9px 16px;font-weight:650;cursor:pointer;font-size:13px;font-family:inherit;
transition:all .15s;color:var(--txt);background:rgba(255,255,255,.06);border:1px solid var(--line)}
.btn:hover{filter:brightness(1.18)}.btn:active{transform:scale(.96)}
.btn:disabled{opacity:.4;cursor:default;transform:none}
.btn.ok{background:linear-gradient(135deg,#2fb768,#3bd97b);color:#04130a;border-color:transparent;box-shadow:0 4px 16px rgba(49,196,111,.28)}
.btn.gh{background:rgba(255,255,255,.05)}
.btn.dg{background:rgba(255,93,93,.12);color:#ff9d9d;border-color:rgba(255,93,93,.35)}
.btn.armed{background:linear-gradient(135deg,#e8c34a,#f2d876);color:#241c02;border-color:transparent;box-shadow:0 4px 16px rgba(232,195,74,.3)}
.pcard{display:flex;gap:16px;align-items:center;padding:16px 18px;border-radius:16px;margin-bottom:10px;flex-wrap:wrap}
.pc-h{flex:1;min-width:220px}
.pc-h .ttl{font-weight:700;font-size:15px;letter-spacing:-.1px}
.pc-h .det{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px;align-items:center}
.chip{background:rgba(255,255,255,.05);border:1px solid var(--line);border-radius:8px;padding:2px 9px;font-size:12px;color:#c6cec6}
.chip.or{color:var(--or)}.chip.gr{color:var(--acc2)}
.pc-a{display:flex;gap:8px;flex-wrap:wrap}
.seg{display:inline-flex;gap:2px;background:rgba(255,255,255,.05);border:1px solid var(--line);border-radius:12px;padding:3px}
.seg button{background:transparent;border:0;color:var(--mut);border-radius:9px;padding:6px 15px;font-size:12.5px;font-weight:600;
cursor:pointer;font-family:inherit}
.seg button.on{background:rgba(255,255,255,.1);color:var(--txt)}
.lg{display:flex;gap:10px;align-items:baseline;padding:7.5px 14px;border-bottom:1px solid rgba(255,255,255,.035);font-size:13px}
.lg:last-child{border-bottom:0}
.lg .t{color:var(--mut);font-size:11.5px;flex:none;width:44px}
.lg .dot{flex:none;width:7px;height:7px;border-radius:50%;background:#3a403a;position:relative;top:-1px}
.dot.g{background:var(--acc);box-shadow:0 0 8px rgba(49,196,111,.6)}
.dot.r{background:var(--rouge);box-shadow:0 0 8px rgba(255,93,93,.6)}
.dot.o{background:var(--or);box-shadow:0 0 8px rgba(232,195,74,.6)}
.lg code{font-size:11.5px;color:#a8b2a8;word-break:break-all}
.evtag{color:var(--mut);font-size:11px}
.robot{display:flex;align-items:center;gap:14px;padding:14px 18px;border-radius:16px;margin-bottom:9px;flex-wrap:wrap}
.rlog{width:100%;margin:2px 0 4px;padding:10px 14px;border-radius:12px;background:rgba(0,0,0,.35);border:1px solid var(--line);
max-height:260px;overflow-y:auto;font-size:11.5px;line-height:1.6;color:#a8b2a8;white-space:pre-wrap;word-break:break-word}
.timg{width:30px;height:40px;object-fit:cover;border-radius:6px;vertical-align:-11px;margin-right:8px;background:#171a17;border:1px solid var(--line)}
.mini{border:0;background:rgba(255,255,255,.06);color:var(--txt);border-radius:9px;padding:5px 10px;font-size:12px;cursor:pointer;font-family:inherit;font-weight:600}
.mini:hover{filter:brightness(1.3);background:rgba(255,255,255,.1)}
.mini.dg{color:#ff9d9d;background:rgba(255,93,93,.1)}
.pulse{width:10px;height:10px;border-radius:50%;flex:none}
.pulse.ok{background:var(--acc);box-shadow:0 0 0 0 rgba(49,196,111,.5);animation:pl 2s infinite}
.pulse.ko{background:var(--rouge)}
@keyframes pl{0%{box-shadow:0 0 0 0 rgba(49,196,111,.45)}70%{box-shadow:0 0 0 9px rgba(49,196,111,0)}100%{box-shadow:0 0 0 0 rgba(49,196,111,0)}}
.empty{padding:42px 20px;text-align:center;color:var(--mut)}
.empty .sym{font-size:30px;margin-bottom:10px;opacity:.5}
.acard{flex:1;min-width:240px;padding:18px 20px;border-radius:16px}
.acard .l{font-size:11px;text-transform:uppercase;letter-spacing:.9px;color:var(--mut);margin-bottom:12px}
.acard p{margin:9px 0}
.note{font-size:12px;color:var(--mut);margin-top:10px;line-height:1.5}
canvas{width:100%;height:150px;display:block}
.sparkwrap{padding:16px 18px 10px;border-radius:16px}
.dl{position:fixed;right:26px;bottom:22px;z-index:9}
#login{position:fixed;inset:0;z-index:20;display:flex;align-items:center;justify-content:center;background:var(--bg)}
#login::before{content:'';position:absolute;width:520px;height:520px;border-radius:50%;filter:blur(120px);opacity:.16;
background:radial-gradient(circle,#31c46f,transparent 70%)}
.lcard{position:relative;width:350px;padding:42px 36px 34px;border-radius:26px;text-align:center}
.lcard .logo{margin-bottom:6px;font-size:26px}
.lcard p{color:var(--mut);font-size:13px;margin-bottom:20px}
.lcard input{width:100%;background:rgba(255,255,255,.05);border:1px solid var(--line);color:var(--txt);border-radius:14px;
padding:13px;font-size:24px;letter-spacing:14px;text-align:center;text-indent:14px;margin-bottom:16px;outline:0;font-family:inherit}
.lcard input:focus{border-color:rgba(49,196,111,.5);box-shadow:0 0 0 4px rgba(49,196,111,.12)}
.lcard .btn{width:100%;padding:13px;font-size:15px}
#lerr{color:#ff9d9d;margin-top:12px;min-height:16px}
input{font-family:inherit}
.fiche{position:fixed;inset:0;z-index:30;display:flex;align-items:center;justify-content:center;background:rgba(0,0,0,.55);backdrop-filter:blur(6px)}
.fbox{width:min(760px,94vw);max-height:88vh;overflow-y:auto;padding:24px 26px;border-radius:24px;display:flex;gap:20px;flex-wrap:wrap}
.fimg{width:190px;height:250px;border-radius:16px;object-fit:cover;background:#171a17;border:1px solid var(--line);flex:none}
.fimg.ph{display:flex;align-items:center;justify-content:center;font-size:44px;color:#2c312c}
.fbody{flex:1;min-width:260px}
.fbody h2{font-size:20px;letter-spacing:-.3px;margin-bottom:8px}
.fstats{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0 14px}
.fsec{font-size:11px;text-transform:uppercase;letter-spacing:.9px;color:var(--mut);margin:14px 0 6px}
.frow{display:flex;justify-content:space-between;padding:5px 0;border-bottom:1px solid rgba(255,255,255,.04);font-size:13px}
.frow span:last-child{font-weight:600}
.fclose{position:absolute;top:14px;right:16px;background:rgba(255,255,255,.06);border:1px solid var(--line);border-radius:10px;
color:var(--txt);width:32px;height:32px;cursor:pointer;font-size:15px}
.fbox{position:relative}
.fcolimg{flex:none;width:190px;display:flex;flex-direction:column;gap:8px}
.fcolimg .fimg{width:190px}
.fad{display:flex;justify-content:space-between;font-size:12px;color:var(--mut);padding:0 4px}
.fad b{color:var(--txt)}
.fsum{font-size:13px;line-height:1.55;color:#c8d0c8;margin:10px 0;max-height:130px;overflow-y:auto}
.ftabs{display:flex;gap:6px;margin:12px 0 4px}
.fbtn{background:rgba(255,255,255,.05);border:1px solid var(--line);color:var(--mut);border-radius:10px;
padding:7px 16px;font-size:13px;cursor:pointer;font-family:inherit;font-weight:600}
.fbtn.on{background:rgba(49,196,111,.14);color:var(--acc2);border-color:rgba(49,196,111,.35)}
.fmar{display:grid;grid-template-columns:repeat(auto-fit,minmax(105px,1fr));gap:8px;margin:12px 0}
.fmar div{background:rgba(255,255,255,.04);border:1px solid var(--line);border-radius:12px;padding:9px 11px}
.fmar .l{font-size:10px;text-transform:uppercase;letter-spacing:.7px;color:var(--mut)}
.fmar .v{font-size:15px;font-weight:700;margin-top:3px}
.tclick{cursor:pointer}
.tclick:hover{color:var(--acc2)}
@media(max-width:820px){nav{width:70px}nav a span.tx,.logo small,nav .foot{display:none}.logo{font-size:17px}}
</style></head><body>
<div id="login"><div class="lcard glass">
<div class="logo"><span class="w">Wiki</span>Panneau</div>
<p>Espace priv&eacute; &mdash; entre ton code PIN</p>
<input id="pin" type="password" inputmode="numeric" maxlength="4" placeholder="&bull;&bull;&bull;&bull;" autocomplete="off">
<button class="btn ok" onclick="login()">Entrer</button>
<div id="lerr"></div></div></div>
<nav id="nav" style="display:none">
<div class="logo"><span class="w">Wiki</span>Panneau<small>Centre de contr&ocirc;le &middot; v13</small></div>
<a href="#" data-t="port" class="on"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M3 17l5-6 4 3 6-8 3 4"/></svg><span class="tx">Portefeuille</span></a>
<a href="#" data-t="val"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 12l2 2 4-5"/><circle cx="12" cy="12" r="9"/></svg><span class="tx">&Agrave; valider</span><span class="bdg hot" id="bval">0</span></a>
<a href="#" data-t="acc"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 3"/></svg><span class="tx">Accept&eacute;es</span><span class="bdg" id="bacc">0</span></a>
<a href="#" data-t="ventes"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18l-2 9H5L3 6z"/><circle cx="9" cy="20" r="1"/><circle cx="17" cy="20" r="1"/></svg><span class="tx">Ventes</span><span class="bdg" id="bven">0</span></a>
<a href="#" data-t="logs"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 6h16M4 12h16M4 18h10"/></svg><span class="tx">Logs</span></a>
<a href="#" data-t="sante"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 21C7 17 3 13.5 3 9.5 3 7 5 5 7.5 5c1.7 0 3.3.9 4.5 2.4C13.2 5.9 14.8 5 16.5 5 19 5 21 7 21 9.5c0 4-4 7.5-9 11.5z"/></svg><span class="tx">Sant&eacute;</span></a>
<div class="foot">Wikibidous r&eacute;els<br><b id="fwb">&mdash;</b> wb</div>
</nav>
<main id="main" style="display:none"></main>
<script>
let tok=sessionStorage.tok||"",S=null,tab="port",brut=false,openLog=null;
const $=q=>document.querySelector(q);
const TITRE={port:"Portefeuille",val:"À valider",acc:"Acceptées — en file",ventes:"Ventes",logs:"Logs",sante:"Santé des robots"};
const RCOL={C:"C",PC:"PC",R:"R",SR:"SR",UR:"UR",L:"L"};
const SEV={sale_settled:"g",post_done:"g",pack_opened:"g",proposal_queued:"o",reprice_due:"o",waiting_regen:"o",
listing_rejected:"r",human_verification_required:"r",drain_stopped_human_check:"r",session_failed:"r",session_expired:"r",
http_error:"r",post_error:"r",pack_open_uncertain:"r",pack_open_bad_response:"r",dry_run_blocked_write:"o"};
async function login(){let r=await fetch('/api/login',{method:'POST',body:JSON.stringify({pin:$('#pin').value})});
let j=await r.json();if(j.ok){tok=j.tok;sessionStorage.tok=tok;if(j.pin_defaut){$('#lerr').textContent='PIN par d\u00e9faut : mets PANEL_PIN dans .env';setTimeout(boot,1800)}else boot()}else{$('#lerr').textContent='Mauvais PIN';$('#pin').value='';$('#pin').focus()}}
function h(t){return String(t??'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&#39;')}
function safeUrl(u){u=String(u??'');return u.startsWith('https://')?u:''}
function n(x){return(x==null)?'—':Number(x).toLocaleString('fr-FR')}
function rt(r){return '<span class="rt r-'+h(RCOL[r]||'C')+'">'+h(r||'?')+'</span>'}
function ecart(){if(!S||!S.vu_at)return null;let ms=Date.now()-new Date(S.vu_at),m=Math.floor(ms/6e4);
if(m<1)return'à l’instant';if(m<60)return'il y a '+m+' min';let hh=Math.floor(m/60);if(hh<24)return'il y a '+hh+' h';return'il y a '+Math.floor(hh/24)+' j'}
let INFLIGHT=false,NETERR=0;
async function load(){if(INFLIGHT)return;INFLIGHT=true;try{let r=await fetch('/api/state',{headers:{'X-Auth':tok}});if(r.status==401){out();return}S=await r.json();NETERR=0;render();restaureLog()}catch(e){if(!NETERR)NETERR=Math.floor(Date.now()/1000);if(S)render()}finally{INFLIGHT=false}}
function nxtTick(){let e=document.getElementById('nxt');if(!e||!S)return;
if(!S.next_free_epoch){e.textContent='prochaine mise en vente au prochain tick (~6 min)';return}
let s=Math.max(0,Math.round(S.next_free_epoch-Date.now()/1000));
e.textContent=s>0?('prochaine mise en vente dans '+Math.floor(s/60)+' min '+String(s%60).padStart(2,'0')+' s'):'au prochain tick (~6 min)'}
setInterval(nxtTick,1000);
function restaureLog(){if(!openLog)return;let p=document.getElementById('rlog-'+openLog);if(!p){openLog=null;return}
p.style.display='';post('/api/action',{type:'robot_log',robot:openLog}).then(j=>{p.textContent=(j.fichier?j.fichier+'\n':'')+((j.lignes||[]).join('\n')||'(vide)')})}
function out(){sessionStorage.clear();location.reload()}
async function post(p,b){let r=await fetch(p,{method:'POST',headers:{'X-Auth':tok,'Content-Type':'application/json'},body:JSON.stringify(b)});
if(r.status==401){out();return{}}return r.json()}
function arm(btn,fn){let old=btn.textContent;if(btn.dataset.armed){btn.dataset.armed='';btn.classList.remove('armed');btn.disabled=true;fn().then(()=>load())}
else{btn.dataset.armed='1';btn.classList.add('armed');btn.textContent='Confirmer ?';setTimeout(()=>{btn.textContent=old;btn.classList.remove('armed');delete btn.dataset.armed},2600)}}
function busy(){return !!document.querySelector('.btn.armed,[data-armed="1"]')}
function deltaPort(){if(!S||!S.vu_total||!S.portfolio.total)return null;return S.portfolio.total-S.vu_total}
let SPK=null;
function drawSpark(hi){let c=document.getElementById('spark');if(!c||!S)return;let dpr=window.devicePixelRatio||1;let fl=t=>t.length>10?t.slice(5,10)+' '+t.slice(11,16):t.slice(5);
let w=c.clientWidth,ht=150;c.width=w*dpr;c.height=ht*dpr;let x=c.getContext('2d');x.scale(dpr,dpr);x.clearRect(0,0,w,ht);
let pts=S.portfolio.hist.filter(p=>p[1]!=null).map(p=>({t:p[0],v:p[1]}));
if(!pts.length){x.fillStyle='#8b958b';x.font='12px system-ui';
x.fillText('Pas encore de donnees : un point horaire est enregistre a chaque scan de collection.',14,ht/2);return}
let vs=pts.map(p=>p.v),mn=Math.min(...vs),mx=Math.max(...vs),pad=(mx-mn)*0.15||1;mn-=pad;mx+=pad;
let px=i=>34+(w-48)*i/Math.max(pts.length-1,1),py=v=>ht-24-(ht-40)*(v-mn)/(mx-mn);
SPK={pts:pts,px:px,py:py};
x.fillStyle='#8b958b';x.font='10px system-ui';
x.fillText(n(Math.round(mx-pad))+' wb',4,10);x.fillText(n(Math.round(mn+pad))+' wb',4,ht-14);
x.fillText(fl(pts[0].t),px(0)-8,ht-6);
if(pts.length>1)x.fillText(fl(pts[pts.length-1].t),w-40,ht-6);
let gr=x.createLinearGradient(0,0,0,ht);gr.addColorStop(0,'rgba(49,196,111,.30)');gr.addColorStop(1,'rgba(49,196,111,0)');
if(pts.length>1){x.beginPath();x.moveTo(px(0),py(pts[0].v));pts.forEach((p,i)=>x.lineTo(px(i),py(p.v)));
x.lineTo(px(pts.length-1),ht-20);x.lineTo(px(0),ht-20);x.closePath();x.fillStyle=gr;x.fill();
x.beginPath();pts.forEach((p,i)=>i?x.lineTo(px(i),py(p.v)):x.moveTo(px(i),py(p.v)));
x.strokeStyle='#31c46f';x.lineWidth=2.2;x.lineJoin='round';x.stroke()}
pts.forEach((p,i)=>{x.beginPath();x.arc(px(i),py(p.v),3.2,0,7);x.fillStyle='#7ce8a8';x.fill()});
if(hi!=null&&pts[hi]){let p=pts[hi],X=px(hi),Y=py(p.v);
x.strokeStyle='rgba(255,255,255,.25)';x.beginPath();x.moveTo(X,8);x.lineTo(X,ht-22);x.stroke();
x.beginPath();x.arc(X,Y,4.4,0,7);x.fillStyle='#fff';x.fill();
let lbl=fl(p.t)+' · '+n(Math.round(p.v))+' wb';x.font='11px system-ui';let tw=x.measureText(lbl).width+14;
let tx=Math.min(Math.max(X-tw/2,4),w-tw-4);
if(x.roundRect){x.fillStyle='rgba(10,11,10,.94)';x.strokeStyle='rgba(255,255,255,.18)';
x.beginPath();x.roundRect(tx,4,tw,20,6);x.fill();x.stroke()}
x.fillStyle='#eef2ee';x.fillText(lbl,tx+7,18)}}
function spark(){drawSpark(null);let c=document.getElementById('spark');if(!c)return;
c.onmousemove=e=>{if(!SPK)return;let r=c.getBoundingClientRect(),mx=e.clientX-r.left,best=0,bd=1e9;
SPK.pts.forEach((p,i)=>{let d=Math.abs(SPK.px(i)-mx);if(d<bd){bd=d;best=i}});drawSpark(best)};
c.onmouseleave=()=>drawSpark(null)}
function timg(cid){let u=safeUrl((S.imgs||{})[cid]);return u?'<img class="timg" src="'+h(u)+'" loading="lazy">':''}
function fraicheur(){if(!S)return '';let age=S.state_age_seconds;
if(NETERR)return '<span class="note" style="color:#ff9d9d">erreur r\u00e9seau depuis '+Math.floor(Date.now()/1000-NETERR)+' s \u2014 donn\u00e9es pr\u00e9c\u00e9dentes affich\u00e9es '+(age!=null?' ('+Math.round(age/60)+' min)':'')+'</span>';
if(age==null)return '';let lbl=age<5?'a l instant':(age<90?'il y a '+Math.round(age)+' s':'il y a '+Math.round(age/60)+' min');
let cls=age>120?'color:#ff9d9d':'color:var(--mut)';
return '<span class="note" style="'+cls+'">donn\u00e9es du '+h((S.generated_at||'').slice(11,19))+' UTC \u00b7 '+lbl+(age>120?' \u00b7 p\u00e9rim\u00e9es':'')+'</span>'}
function topTable(rows,avecV){return '<table><tr><th>Carte</th><th>Rareté</th><th>Est.</th><th>Copies</th>'+(avecV?'<th title="Nombre de ventes réelles de cette carte sur les 14 derniers jours (source de confiance du prix)">Ventes 14 j</th>':'<th title="Potentiel /100 : 30% popularité Wikipédia + 20% qualité + 20% rareté + 20% liquidité + 10% tendance marché">Potentiel /100</th>')+'</tr>'+
rows.map(t=>'<tr><td>'+timg(t[7])+'<b class="tclick" data-fiche="'+h(t[7])+'">'+h(t[0])+'</b>'+(t[2]?' <span class="shiny">✦</span>':'')+'</td><td>'+rt(t[1])+'</td><td style="color:var(--or)">'+n(t[3])+'</td><td>'+n(t[4])+'</td><td>'+(avecV?'<span class="chip" style="'+(((S.liq14||{})[t[7]]||0)<3?'color:#ffb36b':'color:var(--acc2)')+'" title="ventes r\u00e9elles en 14 jours : moins de 3 = estimation peu fiable">'+n((S.liq14||{})[t[7]]||0)+(((S.liq14||{})[t[7]]||0)<3?'\u26a0':'')+'</span>':n(t[5]))+'</td></tr>').join('')+'</table>'}
function hero(){let d=deltaPort();
return '<div class="hero glass"><div><div class="lab">Valeur estimée du portefeuille</div>'+
'<div class="big">'+n(S.portfolio.total)+' wb</div>'+
(d==null?'':'<div class="delta '+(d>=0?'up':'dn')+'">'+(d>=0?'▲ +':'▼ ')+n(Math.round(d))+' wb <span class="when">depuis ton dernier « marquer comme vu » ('+h(ecart())+')</span></div>')+
'</div><div style="text-align:right"><button class="btn gh" onclick="post(&quot;/api/action&quot;,{type:&quot;vu&quot;}).then(load)">Marquer comme vu</button>'+
'<div class="note">Clique pour figer la valeur actuelle : le delta mesure ensuite ton gain/perte depuis ce point (imédiat, sans confirmation).</div>'+
'<div class="note" style="margin-top:4px">Gain r\u00e9alis\u00e9 (reventes - achats, pertes incluses ; cartes de paquets comptent au prix de vente entier) : <b style="color:'+(S.gain_realise>=0?'var(--acc2)':'#ff9d9d')+'">'+(S.gain_realise>=0?'+':'')+n(S.gain_realise)+' wb</b></div></div></div>'}
function render(){
if(!S)return;$('#nav').style.display='flex';$('#main').style.display='block';$('#login').style.display='none';
$('#bval').textContent=S.pending.length;$('#bacc').textContent=S.accepted.length;$('#bven').textContent=S.listings.length;
$('#fwb').textContent=n(S.balance);document.title=(S.pending.length?'('+S.pending.length+') ':'')+'WikiPanneau';
let m=$('#main');
let top='<div class="top"><div><h2>'+TITRE[tab]+'</h2><div class="sub">'+S.robots.filter(r=>r.vivant).length+'/'+S.robots.length+' robots actifs · maj auto 5 s</div></div>'+
'<div class="pills"><div class="pill2 rr"><div class="l">wb réels</div><div class="v">'+n(S.balance)+'</div></div>'+
'<div class="pill2 or"><div class="l">estimé</div><div class="v">'+n(S.portfolio.total)+'</div></div>'+
'<div class="pill2"><div class="l">cartes</div><div class="v">'+n(S.portfolio.n_cards)+'</div></div></div></div>';
let human=S.human_check?'<div class="banner captcha" onclick="window.open(&quot;'+(S.captcha_url||'https://www.wiki-masters.com/marketplace')+'&quot;,&quot;_blank&quot;)" title="Cliquer pour ouvrir le site"><b>⚠ Vérification humaine requise</b><span>Détectée à '+S.human_check+' — clique pour la résoudre sur le site ; la banderole s’efface seule dès que ça remarche.</span><a class="btn gh" href="'+(S.captcha_url||'https://www.wiki-masters.com/marketplace')+'" target="_blank" onclick="event.stopPropagation()">Résoudre maintenant ↗</a><button class="btn" onclick="captchaOk(event)">C’est résolu ✓</button></div>':'';
if(tab=='port'){
m.innerHTML=top+human+hero()+
'<div class="sparkwrap glass"><div style="font-size:11px;text-transform:uppercase;letter-spacing:.9px;color:var(--mut);margin-bottom:8px">Évolution (30 derniers jours)</div><canvas id="spark"></canvas></div>'+
'<h3>Notifications du site <span class="hint">toutes les notifs reçues sur WikiMasters : ventes, enchères, échanges — heure du site</span></h3><div class="panel glass" style="max-height:320px;overflow:auto">'+(S.notifs&&S.notifs.length?S.notifs.map(x=>'<div style="padding:7px 4px;border-bottom:1px solid var(--line);font-size:12.5px"><span class="chip">'+h(x.type)+'</span> '+h(x.msg)+' <span class="hint" style="float:right">'+x.ts+'</span></div>').join(''):'<div class="empty">Aucune notification pour l\'instant — elles arrivent dès que le site en envoie.</div>')+'</div>'+
'<h3>Top valeurs <span class="hint">estimation × copies — cartes dont le prix repose sur des ventes réelles (pooling/ventes), communes exclues ; le chip orange signale les prix peu fiables (moins de 3 ventes sur 14 jours)</span></h3><div class="panel glass">'+(S.top.length?topTable(S.top,true):'<div class="empty">Aucune carte avec une estimation basée sur des ventes réelles — le classement se remplira au fil des ventes.</div>')+'</div>'+
'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:13px">'+
'<div><h3>Top croissance <span class="hint">potentiel /100 le plus élevé = cartes qui devraient prendre de la valeur — à garder</span></h3><div class="panel glass">'+(S.croissance.length?topTable(S.croissance):'<div class="empty">Pas encore assez de cartes liquides.</div>')+'</div></div>'+
'<div><h3>À vendre en priorité <span class="hint">recommandation « vendre » du bot (potentiel &lt; 40/100 ou doublon) — plus de marge de progression attendue</span></h3><div class="panel glass">'+(S.essoufflees.length?topTable(S.essoufflees):'<div class="empty">Aucune carte recommandée à la vente — tout est conservé.</div>')+'</div></div></div>'+
'<div class="note"><b>Potentiel /100</b> = score du bot (0-100) : 30 % popularité Wikipédia (vues 30 j) + 20 % qualité (Q-score) + 20 % rareté + 20 % liquidité (ventes récentes de la rareté) + 10 % tendance du marché. Haut = garde, bas = vends. La colonne « ventes 14 j » = nombre de ventes réelles de la carte sur 2 semaines (fiabilité du prix).</div>';spark()}
else if(tab=='val'){
m.innerHTML=top+human+'<div class="note" style="margin-bottom:14px">✓ <b>Accepter</b> = la carte rejoint la file, l’algo la listera au meilleur moment (aucun délai max) · ⚡ <b>Express</b> = mise en vente immédiate 10 min · ✗ <b>Non</b> = refus définitif (blacklist par ID)</div>'+
(S.pending.length?'':'<div class="empty glass" style="margin-top:14px"><div class="sym">✓</div>Rien à valider pour le moment.<br>Les nouvelles propositions arrivent ici automatiquement.</div>')+
S.pending.map(p=>'<div class="pcard glass"><div class="pc-h"><div class="ttl tclick" data-fiche="'+h(p[1])+'">'+timg(p[1])+h(p[2])+((p[3]=='L'||(S.shiny_ids||{})[p[0]])?' <span class="shiny">✦</span>':'')+'</div>'+
'<div class="det"><span class="rt r-'+h(RCOL[p[3]]||'C')+'">'+h(p[3])+'</span><span class="chip" style="color:var(--or)">est '+n(p[4])+'</span><span class="chip">conf '+p[5]+'</span><span class="chip">départ '+n(p[6])+' wb</span><span class="chip">durée '+(p[7]??60)+' min</span><span class="chip" style="color:var(--acc2)">score '+p[8]+'</span></div></div>'+
'<div class="pc-a"><button class="btn ok" data-val="'+p[0]+'" data-act="ok" data-mode="defaut">✓ Accepter</button>'+
'<button class="btn gh" data-val="'+p[0]+'" data-act="ok" data-mode="express">⚡ Express</button>'+
'<button class="btn dg" data-val="'+p[0]+'" data-act="non">✗ Non</button></div></div>').join('')}
else if(tab=='acc'){
let rend=p=>{let c=(S.couts||{})[p[2]];return Math.round(((p[4]||0)-(c!=null?c:0))*10)/10};
m.innerHTML=top+human+fraicheur()+'<div class="note" style="margin-bottom:14px">Ordre de passage : <b>prio manuelle</b> (▲/▼) puis <b>gain pr\u00e9vu</b> (estimation \u2212 prix d’achat ; les cartes tir\u00e9es de paquets co\u00fbtent 0 wb, donc l’estimation enti\u00e8re est du gain). Drain : 3 cartes par tick (~6 min), max 5 enchères simultanées côté serveur.</div>'+ 1) Graphique invisible : spark() n etait jamais appelee apres le rendu de l onglet portefeuille (seulement sur resize) -> canvas vide ; appelee au rendu. 2) Fil Notifications du site dans la page d accueil (st.notifs existait mais n etait jamais affiche) + heure du site (quand=created_at, convertie en heure locale) au lieu de l heure de traitement. 3) Gain prevu file acceptee : estimation - prix d achat (flux_wb achat non consomme) ; cartes gratuites (paquets) = estimation entiere. 4) Sniper V2 : mise PLANIFIEE 15 s avant la fin (sniper_plan, boucle 3 s), re-verifiee a T (statut, temps restant > 8 s, surenchere recalculee, marge, plafond) ; 409 'enchere terminee' traite en cible_perimee au lieu d une erreur ; scan min 45 s pour laisser la place au plan. Teste sandbox : sniper 6/6, panneau gain_realise + couts + page servie, conversion horaire verifiee en TZ Paris)
'<div class="note" style="margin-bottom:10px"><span class="chip" style="color:var(--or)" id="nxt">prochaine mise en vente au prochain tick (~6 min)</span></div>'+(S.accepted.length?'':'<div class="empty glass"><div class="sym">⏳</div>File vide — accepte des cartes dans « À valider ».</div>')+
S.accepted.map((p,i)=>'<div class="pcard glass"><div class="pc-h"><div class="ttl tclick" data-fiche="'+h(p[1])+'">'+timg(p[1])+h(p[2])+((p[3]=='L'||(S.shiny_ids||{})[p[0]])?' <span class="shiny">✦</span>':'')+'</div>'+
'<div class="det"><span class="chip" style="color:var(--acc2);font-weight:700">#'+(i+1)+'</span><span class="rt r-'+h(RCOL[p[3]]||'C')+'">'+h(p[3])+'</span><span class="chip" style="color:var(--or)">est '+n(p[4])+'</span><span class="chip">départ '+n(p[6])+' wb</span><span class="chip" style="color:'+(rend(p)>=0?'var(--acc2)':'#ff9d9d')+'">gain pr\u00e9vu '+(rend(p)>=0?'+':'')+n(rend(p))+' wb</span><span class="chip">depuis '+(p[8]||'').slice(11,16)+'</span>'+(p[9]>0?'<span class="chip" style="color:var(--or)">prio manuelle</span>':'')+'</div></div>'+
'<div class="pc-a"><button class="mini" data-ro="'+p[0]+'" data-dir="up" title="Passer en premier">▲</button><button class="mini" data-ro="'+p[0]+'" data-dir="down" title="Passer en dernier">▼</button></div></div>').join('')}
else if(tab=='ventes'){
let b=S.bilan||[0,0,0];
m.innerHTML=top+human+
'<div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(240px,1fr))">'+
'<div class="acard glass"><div class="l">Cartes vendues</div><p style="font-size:27px;font-weight:800;margin:4px 0">'+b[0]+'</p><div class="note">ench&egrave;res r&eacute;gl&eacute;es (statut vendu)</div></div>'+
'<div class="acard glass"><div class="l">Gain vs prix de d&eacute;part</div><p style="font-size:27px;font-weight:800;margin:4px 0;color:'+(b[1]>=0?'var(--acc2)':'#ff9d9d')+'">'+(b[1]>=0?'+':'')+n(Math.round(b[1]*10)/10)+' wb</p><div class="note">ce que les ventes t\u2019ont rapport&eacute; vs ton prix affich&eacute;</div></div>'+
'<div class="acard glass"><div class="l">Gain vs estimation algo</div><p style="font-size:27px;font-weight:800;margin:4px 0;color:'+(b[2]>=0?'var(--acc2)':'#ff9d9d')+'">'+(b[2]>=0?'+':'')+n(Math.round(b[2]*10)/10)+' wb</p><div class="note">&gt; 0 : l\u2019algo a sous-estim&eacute;, tu vends plus cher que pr&eacute;vu</div></div></div>'+
'<h3>Ench&egrave;res en cours <span class="hint">max 5 slots serveur : la file se draine au fur et &agrave; mesure</span></h3>'+
(S.listings.length?'<div class="panel glass"><table><tr><th>Carte</th><th>Estimation</th><th>D&eacute;part</th><th>Dur&eacute;e</th><th>List&eacute;e &agrave;</th><th></th></tr>'+
S.listings.map(l=>'<tr><td class="ttl tclick" data-fiche="'+h(l[0])+'">'+h(l[4])+'</td><td>'+(l[5]==null?'&mdash;':n(l[5])+' wb')+'</td><td>'+n(l[1])+' wb</td><td>'+l[2]+' min</td><td>'+(l[3]||'').slice(11,16)+'</td><td><button class="btn dg" data-sys="annuler" data-id="'+h(l[0])+'">Annuler</button></td></tr>').join('')+'</table></div>'
:'<div class="empty glass">Aucune ench&egrave;re active &mdash; accepte des cartes dans &laquo; &Agrave; valider &raquo;, l\u2019algo les liste d&egrave;s qu\u2019un slot se lib&egrave;re.</div>')+
'<h3>Ventes termin&eacute;es <span class="hint">25 derni&egrave;res</span></h3>'+
(S.vendues.length?'<div class="panel glass"><table><tr><th>Carte</th><th>Raret&eacute;</th><th>D&eacute;part</th><th>Vendu</th><th>Gain</th><th>&Agrave;</th></tr>'+
S.vendues.map(v=>{let g=(v[3]==null?null:Math.round((v[4]-v[3])*10)/10);return '<tr><td class="ttl tclick" data-fiche="'+h(v[0])+'">'+h(v[1])+'</td><td><span class="rt r-'+h(RCOL[v[2]]||'C')+'">'+h(v[2])+'</span></td><td>'+(v[3]==null?'&mdash;':n(v[3])+' wb')+'</td><td><b>'+n(v[4])+' wb</b></td><td style="font-weight:700;color:'+(g==null?'var(--mut)':(g>=0?'var(--acc2)':'#ff9d9d'))+'">'+(g==null?'&mdash;':(g>=0?'+':'')+n(g))+'</td><td>'+(v[6]||'').slice(11,16)+'</td></tr>'}).join('')+'</table></div>'
:'<div class="empty glass">Aucune vente termin&eacute;e pour l\u2019instant &mdash; les ench&egrave;res durent 10 &agrave; 30 min, le bilan se remplit d&egrave;s la premi&egrave;re vente.</div>')}
else if(tab=='logs'){
m.innerHTML=top+human+'<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px"><span class="note">Chaque événement est traduit et expliqué.</span><div class="seg"><button class="'+(brut?'':'on')+'" onclick="brut=false;render()">Clair</button><button class="'+(brut?'on':'')+'" onclick="brut=true;render()">Brut</button></div></div>'+
'<div class="panel glass">'+S.logs.map(l=>brut
?'<div class="lg"><span class="t">'+l.ts+'</span><code>'+h(l.raw)+'</code></div>'
:'<div class="lg"><span class="t">'+l.ts+'</span><span class="dot '+(SEV[l.event]||'')+'"></span><span><b>'+h(l.trad)+'</b> <span class="evtag">('+h(l.event)+')</span>'+(l.det?'<br><span class="evtag">'+h(l.det)+'</span>':'')+'</span></div>').join('')+'</div>'}
else if(tab=='sante'){
let grp=(titre,txt,liste)=>'<h3>'+titre+' <span class="hint">'+txt+'</span></h3>'+(liste.length?'':'<div class="empty glass">Aucun.</div>')+
liste.map(r=>'<div class="robot glass"><span class="pulse '+(r.vivant?'ok':'ko')+'"></span><b>'+h(r.nom)+'</b>'+
'<span class="chip">'+(r.type=='continu'?'tourne en continu (tick ~6 min)':(r.type=='chaine'?'chaîne 6 h':'système'))+'</span>'+
'<span style="color:var(--mut);font-size:12.5px">'+(r.age_min==null?'jamais lancé':('dernière activité il y a '+r.age_min+' min'))+(r.next_min!=null?(' · prochaine exécution dans '+r.next_min+' min'):'')+'</span>'+
'<span style="margin-left:auto;display:flex;gap:6px;align-items:center">'+
'<span style="font-size:12.5px;font-weight:700;color:'+(r.vivant?'var(--acc2)':'#ff9d9d')+'">'+(r.vivant?'actif':'inactif')+'</span>'+
'<button class="mini" data-robot="start" data-nom="'+h(r.nom)+'" title="Démarrer">▶</button>'+
'<button class="mini dg" data-robot="stop" data-nom="'+h(r.nom)+'" title="Arrêter">⏹</button>'+
'<button class="mini" data-robot="restart" data-nom="'+h(r.nom)+'" title="Redémarrer">↻</button>'+
'<button class="mini" data-robot="log" data-nom="'+h(r.nom)+'" title="Voir le log">📄 log</button></span>'+
'<div class="rlog" id="rlog-'+h(r.nom)+'" style="display:none"></div></div>').join('');
m.innerHTML=top+human+'<div class="note" style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:2px 0 12px"><b>Actions globales :</b> <button class="btn gh" data-sys="relancer">\u25b6 Tout allumer</button> <button class="btn dg" data-sys="stop">\u23f9 Tout arr\u00eater</button> <button class="btn" data-sys="redemarrer">\u21bb Tout red\u00e9marrer</button> <button class="btn" data-sys="pack">Ouvrir un paquet</button><span class="hint">arr\u00eater = stop.txt, le panneau reste ouvert \u00b7 red\u00e9marrer = tout relance, recharge la page apr\u00e8s ~60 s</span></div>'+
grp('Robots continus','tournent en permanence : analyse du marché, paquets, ventes',S.robots.filter(r=>r.type=='continu'))+
grp('Chaîne 6 h','relancés toutes les 6 h par le lanceur : cookie, historique de prix, modèle, snipe',S.robots.filter(r=>r.type=='chaine'))+
grp('Système','le lanceur supervise tout (watchdog ×3, rotation des logs)',S.robots.filter(r=>r.type=='systeme'))+
'<div class="note">▶ démarrer · ⏹ arrêter (double clic = confirmer) · ↻ redémarrer · 📄 affiche le log sous le robot. Pastille verte = activité il y a moins de 15 min — la chaîne 6 h est normale à « inactif » entre deux passages.</div>'}
}
function captchaOk(ev){ev.stopPropagation();post('/api/action',{type:'captcha_ok'}).then(()=>load())}
function sysAct(btn,type,id){arm(btn,()=>post('/api/action',{type:type,id:id}).then(j=>{
if(j.err)alert(j.err);else if(j.ok&&j.cartes)alert(j.ok+' : '+j.cartes.join(' | '))}))}
async function fiche(id){
try{
let r=await fetch('/api/card/'+id,{headers:{'X-Auth':tok}});
if(r.status==401){out();return}
let c=await r.json();
if(c.err){alert(c.err);return}
let m=c.meta||{};
let sum='';
try{if(m.wt){let wr=await fetch('https://fr.wikipedia.org/api/rest_v1/page/summary/'+encodeURIComponent(m.wt),{headers:{'Accept':'application/json'}});if(wr.ok){let wj=await wr.json();sum=wj.extract||''}}}catch(e){}
let old=document.querySelector('.fiche');if(old)old.remove();
m.img=safeUrl(m.img);m.wiki=safeUrl(m.wiki);let img=m.img?'<img class="fimg" src="'+h(m.img)+'">':'<div class="fimg ph">?</div>';
function row(l,v){return v==null?'':'<div class="frow"><span>'+l+'</span><span>'+v+'</span></div>'}
let det='';
det+=row('Estimation actuelle',c.est==null?'':'<b style="color:var(--or)">'+n(c.est)+' wb</b>');
det+=row('Potentiel de croissance',c.pot==null?'':n(c.pot)+'/100');
det+=row('Recommandation du bot',c.reco?h(c.reco):'—');
det+=row('Exemplaires en collection',n(c.copies));
det+=row('Vues Wikipédia (30 j)',n(c.pv??m.pv));
det+=row('Score de qualité (Q-Score)',n(c.q??m.q));
if(m.atk!=null||m.df!=null)det+=row('Attaque / Défense',(m.atk??'—')+' / '+(m.df??'—'));
let wk=(c.hist||[]).filter(x=>x[0]=='weekly'&&x[2]!=null);
let last=wk[wk.length-1],prev=wk[wk.length-2];
let varpct=(last&&prev&&prev[2])?Math.round((last[2]-prev[2])/prev[2]*1000)/10:null;
let lo=wk.length?Math.min.apply(null,wk.map(x=>x[3])):null;
let hi=wk.length?Math.max.apply(null,wk.map(x=>x[4])):null;
let nv=wk.length?wk.reduce((a,x)=>a+(x[5]||0),0):0;
let sales=(c.sales||[]);
let slist=sales.length?'<div class="fsec">Dernières ventes réelles</div>'+sales.map(s=>
'<div class="frow"><span>'+(s[1]||'').slice(0,16).replace('T',' ')+'</span><span style="color:var(--acc2)">'+n(s[0])+' wb'+(s[2]?' <span class="evtag">'+h(s[2])+'</span>':'')+'</span></div>').join('')
:'<div class="note">Aucune vente enregistrée pour cette carte.</div>';
let wiki=m.wiki?'<a href="'+h(m.wiki)+'" target="_blank" style="color:var(--acc2);font-size:13px">Article Wikipédia ↗</a>':'';
let d=document.createElement('div');d.className='fiche';
d.innerHTML='<div class="fbox glass"><button class="fclose" data-close="1">✕</button>'+
'<div class="fcolimg">'+img+((m.atk!=null||m.df!=null)?'<div class="fad"><span>ATK <b>'+n(m.atk)+'</b></span><span>DEF <b>'+n(m.df)+'</b></span></div>':'')+'</div>'+
'<div class="fbody"><h2>'+h(c.title)+(c.shiny?' <span class="shiny">✦ shiny</span>':'')+'</h2>'+wiki+
'<div class="ftabs"><button class="fbtn on" data-ftab="det">Détails</button><button class="fbtn" data-ftab="mar">Marché</button></div>'+
'<div id="fpane-det"><div class="fstats">'+rt(c.rarity)+'<span class="chip">'+n(c.copies)+' exemplaire'+(c.copies>1?'s':'')+'</span></div>'+det+
(sum?'<div class="fsum">'+h(sum)+'</div>':'')+'</div>'+
'<div id="fpane-mar" style="display:none"><div class="fmar">'+
'<div><div class="l">Moyenne semaine</div><div class="v" style="color:var(--or)">'+(last?n(last[2])+' wb':'—')+'</div></div>'+
'<div><div class="l">Variation</div><div class="v" style="color:'+(varpct==null?'var(--mut)':(varpct>=0?'var(--acc2)':'#ff9d9d'))+'">'+(varpct==null?'—':(varpct>=0?'+':'')+varpct+' %')+'</div></div>'+
'<div><div class="l">Plus bas</div><div class="v">'+(lo==null?'—':n(lo))+'</div></div>'+
'<div><div class="l">Plus haut</div><div class="v">'+(hi==null?'—':n(hi))+'</div></div>'+
'<div><div class="l">Ventes</div><div class="v">'+n(nv)+'</div></div></div>'+
'<div class="fsec">Évolution des prix</div><div class="sparkwrap glass" style="padding:10px"><canvas id="fchart"></canvas></div>'+
slist+'</div></div></div>';
d.onclick=e=>{
if(e.target===d||(e.target.closest&&e.target.closest('[data-close]'))){d.remove();return}
let tb=e.target.closest&&e.target.closest('[data-ftab]');
if(tb){d.querySelectorAll('[data-ftab]').forEach(b=>b.classList.toggle('on',b===tb));
d.querySelector('#fpane-det').style.display=tb.dataset.ftab=='det'?'':'none';
d.querySelector('#fpane-mar').style.display=tb.dataset.ftab=='mar'?'':'none';
if(tb.dataset.ftab=='mar')fchart(c,sales)}};
document.body.appendChild(d);
if(sum)fchart(c,sales);
}catch(e){alert('Erreur fiche : '+e)}}
function fchart(c,sales){let cv=document.getElementById('fchart');if(!cv)return;let dpr=window.devicePixelRatio||1;
let w=cv.clientWidth||600,ht=120;cv.width=w*dpr;cv.height=ht*dpr;let x=cv.getContext('2d');x.scale(dpr,dpr);x.clearRect(0,0,w,ht);
let pts=(sales||[]).map(s=>({t:new Date(s[1]).getTime(),p:s[0]})).filter(p=>p.p!=null&&p.t).sort((a,b)=>a.t-b.t);
let hb=(c.hist||[]).filter(r=>r[0]=='weekly'&&r[2]!=null).map(r=>({t:new Date(r[1]).getTime(),p:r[2]}));
let all=pts.concat(hb);if(all.length<2){x.fillStyle='#8b958b';x.font='12px system-ui';x.fillText('Pas encore d historique — la sonde price-history le remplira.',12,ht/2);return}
let mn=Math.min(...all.map(p=>p.p)),mx=Math.max(...all.map(p=>p.p)),pad=(mx-mn)*0.15||1;mn-=pad;mx+=pad;
let t0=all[0].t,t1=all[all.length-1].t||t0+1;
let px=t=>12+(w-24)*(t-t0)/(t1-t0),py=v=>ht-14-(ht-26)*(v-mn)/(mx-mn);
if(hb.length>1){x.beginPath();hb.forEach((p,i)=>i?x.lineTo(px(p.t),py(p.p)):x.moveTo(px(p.t),py(p.p)));
x.strokeStyle='rgba(232,195,74,.55)';x.lineWidth=1.6;x.stroke()}
if(pts.length){x.beginPath();pts.forEach((p,i)=>i?x.lineTo(px(p.t),py(p.p)):x.moveTo(px(p.t),py(p.p)));
x.strokeStyle='#31c46f';x.lineWidth=2.2;x.stroke();
pts.forEach(p=>{x.beginPath();x.arc(px(p.t),py(p.p),2.8,0,7);x.fillStyle='#7ce8a8';x.fill()})}
x.fillStyle='#8b958b';x.font='10px system-ui';x.fillText(n(Math.round(mx-pad))+' wb',4,10);x.fillText(n(Math.round(mn+pad))+' wb',4,ht-2)}
function val(btn,id,action,mode){arm(btn,()=>post('/api/validate',{id:id,action:action,mode:mode}))}
document.querySelectorAll('nav a').forEach(a=>a.onclick=()=>{tab=a.dataset.t;render()});
document.addEventListener('click',function(e){let f=e.target.closest('[data-fiche]');
if(f){fiche(f.dataset.fiche);return}
let ro=e.target.closest('[data-ro]');
if(ro){ro.disabled=true;post('/api/reorder',{id:+ro.dataset.ro,dir:ro.dataset.dir}).then(()=>load());return}
let rb=e.target.closest('[data-robot]');
if(rb){let nom=rb.dataset.nom,typ=rb.dataset.robot;
if(typ=='log'){let p=document.getElementById('rlog-'+nom);
openLog=(p.style.display=='none')?nom:null;
if(p.style.display=='none'){p.style.display='';p.textContent='chargement…';
post('/api/action',{type:'robot_log',robot:nom}).then(j=>{p.textContent=(j.fichier?j.fichier+'\n':'')+((j.lignes||[]).join('\n')||'(vide)')})}
else p.style.display='none';return}
if(typ=='start'||typ=='restart'){rb.disabled=true;post('/api/action',{type:'robot_'+typ,robot:nom}).then(j=>{if(j.err)alert(j.err);load()});return}
if(rb.dataset.armed){rb.dataset.armed='';rb.classList.remove('armed');rb.disabled=true;
post('/api/action',{type:'robot_stop',robot:nom}).then(load)}
else{rb.dataset.armed='1';rb.classList.add('armed');rb.textContent='Confirmer ?';
setTimeout(()=>{rb.textContent='⏹';rb.classList.remove('armed');delete rb.dataset.armed},2600)}
return}
let b=e.target.closest('[data-val]');
if(b){val(b,+b.dataset.val,b.dataset.act,b.dataset.mode);return}
b=e.target.closest('[data-sys]');if(b)sysAct(b,b.dataset.sys,b.dataset.id)});
document.addEventListener('visibilitychange',()=>{if(document.visibilityState=='visible')load()});
window.addEventListener('resize',()=>{if(tab=='port')spark()});
function boot(){$('#login').style.display='none';$('#nav').style.display='flex';$('#main').style.display='block';load();setInterval(()=>{if(!document.hidden&&!busy())load()},5000)}
if(tok)boot();
</script></body></html>
"""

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


if __name__ == "__main__":
    threading.Thread(target=_precharge, daemon=True).start()
    threading.Thread(target=_rafraichi_state, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    APP_VERSION = "v13"
    print("WikiPanneau " + APP_VERSION + " sur http://127.0.0.1:" + str(PORT)
          + " — PIN dans .env (PANEL_PIN)")
    srv.serve_forever()
