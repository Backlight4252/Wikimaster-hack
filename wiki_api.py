import json
import base64
import os
import random
import re
import sqlite3
import statistics
import time
from datetime import datetime, timezone, timedelta

import requests

# faulthandler : un crash NATIF (access violation dans SSL/OpenSSL, etc.)
# laisse une trace native dans le .log du robot au lieu de mourir en silence
# (morts inexpliquees du sniper le 07/12 soir : I4).
import faulthandler as _faulthandler
try:
    _faulthandler.enable()
except Exception:
    pass

BASE_URL = "https://www.wiki-masters.com"
CF_BYPASS_BASE = "http://localhost:8000"
CF_BYPASS_HOSTNAME = "wiki-masters.com"
COOKIE_NAME = "sb-cyrxjeppjqsxxjayfrur-auth-token"
# Tous les fichiers du projet sont ancrés au répertoire du script (AUD-23) :
# lancer un robot depuis un autre répertoire courant ne crée plus de base ni de
# logs parallèles, et .env est toujours trouvé.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_FILE = os.path.join(BASE_DIR, ".env")
# Surcharges pour les TESTS uniquement (isolation totale de la production) :
# la suite teste pose WIKI_DB_FILE / WIKI_LOG_FILE avant d'importer ce module.
DB_FILE = os.environ.get("WIKI_DB_FILE") or os.path.join(BASE_DIR, "bot.db")
LOG_FILE = os.environ.get("WIKI_LOG_FILE") or os.path.join(BASE_DIR, "log.jsonl")

# --- Parametres de pricing (ajustables) ---
HALF_LIFE_DAYS = 7           # une vente de 7 jours pese 2x moins qu'une d'hier (choix 07/12 : marche reactif)
FRESH_DAYS = 30              # fenetre pour les stats du marche
CONF_N_MAX = 10              # nb de ventes pour une confiance maximale (choix 07/12 : exigeant, cf. recherche "10 ventes = fiable")
POOLING_MIN_CONF = 0.4       # gate P4 : le pooling ne conduit qu'au-dessus
POOLING_TTL = 600.0          # re-entrainement du modele pooling au plus toutes les 10 min
RARITY_FLOOR = {"C": 5, "PC": 10, "R": 20, "SR": 30, "UR": 50, "L": 200}
# Le site renvoie/affiche des libelles ("Super Rare") que la base peut stocker
# tels quels : sans alias, RARITY_FLOOR["Super Rare"] tombait sur le defaut 5
# et une Super Rare pouvait etre listee 6 wb (vu chez l utilisateur, Porsche 959).
RARITY_ALIAS = {
    "common": "C", "commun": "C",
    "uncommon": "PC", "peu commun": "PC",
    "rare": "R",
    "super rare": "SR", "super-rare": "SR", "s.rare": "SR",
    "ultra rare": "UR", "ultra-rare": "UR", "u.rare": "UR",
    "legendary": "L", "legendaire": "L",
}


def rarity_code(rarity):
    """Normalise un libelle de rarete (site ou code court) vers le code court."""
    r = str(rarity or "").strip()
    return RARITY_ALIAS.get(r.lower(), r)

_pooling_cache = {"model": None, "t": 0.0}


def load_env():
    env = {}
    try:
        for line in open(ENV_FILE, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"')
    except FileNotFoundError:
        pass
    return env


ENV = load_env()
AUTH_TOKEN = ENV.get("WIKI_AUTH_TOKEN", "")
DRY_RUN = ENV.get("WIKI_DRY_RUN", "1") == "1"
ALLOW_WRITES = (not DRY_RUN) and ENV.get("WIKI_ALLOW_WRITES", "0") == "1"


def extract_access_token(raw: str) -> str:
    if not raw:
        return ""
    payload = raw.split("base64-", 1)[-1]
    payload += "=" * (-len(payload) % 4)
    try:
        data = json.loads(base64.urlsafe_b64decode(payload))
        return data.get("access_token", "")
    except Exception as e:
        print(f"auth_decode_failed {e}")
        return ""


def extract_user_id(raw: str) -> str:
    if not raw:
        return ""
    payload = raw.split("base64-", 1)[-1]
    payload += "=" * (-len(payload) % 4)
    try:
        return json.loads(base64.urlsafe_b64decode(payload)).get("user", {}).get("id", "")
    except Exception:
        return ""


ACCESS_TOKEN = extract_access_token(AUTH_TOKEN)
USER_ID = extract_user_id(AUTH_TOKEN)


_AUTH_KO_TS = [0.0]   # ts du dernier 401 recu (session expiree)


def auth_ko_recent(secondes=180):
    """Vrai si une reponse 401 (session expiree) a ete recue recemment."""
    return time.time() - _AUTH_KO_TS[0] < secondes


def recharge_env():
    """Relit .env et met a jour le cookie si refresh_cookie.py l a change.
    Les drapeaux de securite (DRY_RUN / ALLOW_WRITES / SNIPER_BID_OK) restent
    figes au demarrage du process : seul le token d authentification est recharge."""
    global AUTH_TOKEN, ACCESS_TOKEN, USER_ID
    env = load_env()
    tok = env.get("WIKI_AUTH_TOKEN", "")
    if tok and tok != AUTH_TOKEN:
        AUTH_TOKEN = tok
        ACCESS_TOKEN = extract_access_token(tok)
        USER_ID = extract_user_id(tok)
        return True
    return False


def make_session():
    if auth_ko_recent(120):
        # un 401 recemment : le .env a peut-etre ete rafraichi par refresh_cookie.py
        recharge_env()
    s = requests.Session()
    s.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
        "Accept": "application/json",
        "Origin": BASE_URL,
        "Referer": BASE_URL + "/",
        "Authorization": f"Bearer {ACCESS_TOKEN}",
    })
    if AUTH_TOKEN:
        s.cookies.set(COOKIE_NAME, AUTH_TOKEN, domain="www.wiki-masters.com", path="/")
    return s


def log(event: str, **data):
    entry = {"ts": datetime.now(timezone.utc).isoformat(), "event": event, **data}
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(f"[{datetime.now().strftime('%d/%m/%Y %H:%M:%S')}] {event} " + " ".join(f"{k}={v}" for k, v in data.items()))
    _LAST_LOG_TS[0] = time.time()


# --- watchdog anti-blocage -------------------------------------------------
# Un read SSL peut rester suspendu des heures si le serveur repond au
# compte-gouttes (chaque octet reinitialise le timeout=20 de requests).
# Constat le 07/12/2026 : analyse_marche bloque 4h40 dans SSLSocket.read.
# Le watchdog tue le process apres un silence de log anormal ; le verrou OS
# (instance_unique) est libere a la mort et demarre_tout relance le robot.
_LAST_LOG_TS = [time.time()]


def start_watchdog(minutes: int = 20):
    """Dernier recours : os._exit(3) si aucun log depuis `minutes`.
    A appeler une fois au demarrage du robot, apres instance_unique().
    Calibrage par robot : ~3x la periode de boucle OU ~1.5x la plus longue
    pause legitime (sniper : logs anti-spam espacees de 600 s -> 15 min ;
    packs_auto : attente de regeneration jusqu'a 20 min -> 30 min)."""
    import threading

    def _boucle():
        while True:
            time.sleep(15)
            silence = time.time() - _LAST_LOG_TS[0]
            if silence > minutes * 60:
                log("watchdog_kill", silence_s=int(silence),
                    note=f"aucun log depuis {int(silence // 60)} min : redemarrage force")
                os._exit(3)

    threading.Thread(target=_boucle, daemon=True, name="watchdog").start()


# --- backoff 429 coordonne --------------------------------------------------
# Un 429 est une limite du COMPTE, pas du script : si un seul robot ralentit,
# les autres continuent d'aggraver la situation. Etat partage dans bot.db
# (table rate_backoff, ligne unique id=1) : tout robot qui prend un 429 etend
# une pause GLOBALE, tous les robots la respectent avant leur prochaine
# requete. Full jitter (AWS) : attente = uniform(0, min(cap, base*2^n)),
# croissance exponentielle bornee, relachee d'un cran a chaque succes 2xx.
BACKOFF_BASE_S = 5.0
BACKOFF_CAP_S = 300.0


def _backoff_conn():
    # 20 s et non 5 : une rafale d'ecritures (bot.db ~52 Mo) faisait expirer
    # le verrou avant l'upsert, la pause 429 globale ne s'ecrivait jamais
    # (backoff_erreur 'database is locked' du 06/12 06:54, un seul 429/24 h)
    c = sqlite3.connect(DB_FILE, timeout=20)
    c.execute("PRAGMA busy_timeout=20000")   # meme mecanisme que connect_db
    c.execute("CREATE TABLE IF NOT EXISTS rate_backoff("
              "id INTEGER PRIMARY KEY CHECK(id=1), "
              "pause_until REAL NOT NULL DEFAULT 0, "
              "count INTEGER NOT NULL DEFAULT 0, "
              "updated_at TEXT)")
    return c


def backoff_restant():
    """Secondes de pause 429 globale restantes (partagee entre tous les robots).
    0.0 si aucune pause ou si la table est illisible (jamais bloquer le robot
    pour un defaut de coordination)."""
    try:
        c = _backoff_conn()
        try:
            row = c.execute("SELECT pause_until FROM rate_backoff WHERE id=1").fetchone()
            return max(0.0, (row[0] - time.time())) if row else 0.0
        finally:
            c.close()
    except Exception:
        return 0.0


def _backoff_attendre():
    """Dort tant que la pause partagee court, par tranches de 15 s en
    rafraichissant l'activite : le watchdog ne doit pas tuer un robot qui
    respecte une pause legitime (un robot reellement bloque ne passe pas ici)."""
    while True:
        restant = backoff_restant()
        if restant <= 0:
            return
        time.sleep(min(restant, 15.0))
        _LAST_LOG_TS[0] = time.time()


def backoff_declenche(wait_serveur=0.0):
    """Un 429 vient d'etre recu : etend la pause GLOBALE et retourne l'attente.
    Full jitter borne (BACKOFF_CAP_S), le Retry-After du serveur est respecte
    dans la meme borne. MAX au UPSERT : plusieurs robots qui prennent un 429
    en meme temps gardent la pause la PLUS LONGUE (le dernier ecrivain ne
    peut pas raccourcir la pause posee par un autre)."""
    try:
        c = _backoff_conn()
        try:
            for tentative in range(3):   # 3 essais : le verrou se libere en rafale
                try:
                    row = c.execute("SELECT count FROM rate_backoff WHERE id=1").fetchone()
                    n = (row[0] if row else 0) + 1
                    base = BACKOFF_BASE_S * (2 ** min(int(n), 7))
                    wait = max(random.uniform(0, min(BACKOFF_CAP_S, base)),
                               min(float(wait_serveur or 0), BACKOFF_CAP_S))
                    c.execute("INSERT INTO rate_backoff(id,pause_until,count,updated_at) "
                              "VALUES(1,?,?,?) ON CONFLICT(id) DO UPDATE SET "
                              "pause_until=MAX(pause_until, excluded.pause_until), "
                              "count=MAX(count, excluded.count), "
                              "updated_at=excluded.updated_at",
                              (time.time() + wait, int(n), now_iso()))
                    c.commit()
                    break
                except sqlite3.OperationalError as e:
                    if tentative == 2 or "database is locked" not in str(e):
                        raise
                    time.sleep(1.5)
        finally:
            c.close()
        log("backoff_coordonne", wait_s=int(wait), n=int(n),
            note="pause 429 partagee : tous les robots ralentissent ensemble")
        return wait
    except Exception as e:
        # coordination impossible : repli local, le robot continue de tourner
        log("backoff_erreur", detail=str(e)[:80])
        return min(float(wait_serveur or 0), BACKOFF_CAP_S) or BACKOFF_BASE_S


def backoff_succes():
    """2xx : le site a repris, on decoit d'un cran la prochaine pause."""
    try:
        c = _backoff_conn()
        try:
            c.execute("UPDATE rate_backoff SET count = MAX(0, count-1) WHERE id=1")
            c.commit()
        finally:
            c.close()
    except Exception:
        pass


def now_iso():
    return datetime.now(timezone.utc).isoformat()


STOP_FILE = os.path.join(BASE_DIR, "stop.txt")


def check_stop():
    """Vrai si stop.txt existe (demande d'arret global depuis le panneau).
    Chaque boucle principale de robot l'interroge a chaque cycle."""
    return os.path.exists(STOP_FILE)


def instance_unique(nom):
    """Verrou mono-instance au niveau OS (un seul exemplaire du robot par script).
    Retourne le handle a garder ouvert, ou None si une instance tourne deja.
    NB : sous Windows, msvcrt.locking verrouille l'octet a la position COURANTE
    du fichier. Il faut donc seek(0) AVANT de verrouiller, sinon le verrou
    tombe sur l'octet de fin et une 2e instance passe le test puis crashe
    en ecriture (PermissionError Errno 13)."""
    import os as _os
    doss = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "locks")
    _os.makedirs(doss, exist_ok=True)
    f = open(_os.path.join(doss, nom + ".lock"), "a+")
    try:
        f.seek(0)
        if _os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    try:
        f.seek(0)
        f.truncate()
        f.write(str(_os.getpid()))
        f.flush()
    except OSError:
        # octet 0 encore tenu par une instance vivante : arret propre
        f.close()
        return None
    return f


def parse_iso(s):
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return None


_DB_PRET = False


def connect_db():
    """Migrations DDL/backfill jouees une seule fois par process. Rejouer les
    CREATE/UPDATE a chaque connexion faisait de chaque ouverture un ecrivain
    (verrou + scan complet de sales_cache) d'ou les 'database is locked' en
    serie entre les process. Connexion suivante = ouverture pure."""
    global _DB_PRET
    db = sqlite3.connect(DB_FILE, timeout=30)
    # busy_timeout : attendre jusqu'a 15 s qu'un verrou se libere au lieu de
    # jeter "database is locked" (panneau + robots concurrents en WAL, 54
    # Tracebacks dans analyse_marche et 1272 au panneau avant ce correctif ;
    # 08/12 : 5 s effectifs (la PRAGMA ecrase le timeout=30) ont encore laisse
    # passer 2 state_erreur + 1 backoff_erreur pendant les rafales du matin)
    db.execute("PRAGMA busy_timeout=15000")
    db.execute("PRAGMA journal_mode=WAL")
    if _DB_PRET:
        return db
    db.executescript("""
    CREATE TABLE IF NOT EXISTS auctions_seen(
        auction_id TEXT PRIMARY KEY,
        card_id TEXT, seller_id TEXT, rarity TEXT, is_shiny INTEGER,
        base_amount REAL, last_bid REAL, duration_min REAL,
        first_seen TEXT, last_seen TEXT, end_at TEXT,
        status TEXT, final_price REAL, settled_at TEXT);
    CREATE TABLE IF NOT EXISTS sales_cache(
        sale_id TEXT PRIMARY KEY,
        card_id TEXT, final_price REAL, settled_at TEXT,
        rarity TEXT, is_shiny INTEGER DEFAULT 0, fetched_at TEXT);
    CREATE TABLE IF NOT EXISTS estimates(
        card_id TEXT, computed_at TEXT, estimate REAL,
        source TEXT, confidence REAL,
        PRIMARY KEY (card_id, computed_at));
    CREATE TABLE IF NOT EXISTS market_state(
        rarity TEXT, is_shiny INTEGER, updated_at TEXT,
        median REAL, p25 REAL, p75 REAL, min_recent REAL, max_recent REAL,
        n INTEGER, confidence REAL,
        PRIMARY KEY (rarity, is_shiny));
    CREATE TABLE IF NOT EXISTS listings(
        auction_id TEXT PRIMARY KEY,
        card_id TEXT, listed_at TEXT, base_price REAL, est_price REAL,
        duration_min REAL, strategy TEXT, status TEXT,
        final_price REAL, repriced INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS price_history(
        card_id TEXT, rarity TEXT, bucket TEXT, start TEXT,
        avg REAL, min REAL, max REAL, count INTEGER, computed_at TEXT,
        PRIMARY KEY(card_id, rarity, bucket, start));
    CREATE TABLE IF NOT EXISTS auction_live(
        auction_id TEXT PRIMARY KEY,
        card_id TEXT, title TEXT, current_bid REAL, bid_count INTEGER,
        end_at TEXT, base_price REAL, updated_at TEXT, bids_json TEXT,
        start_at TEXT);
    CREATE TABLE IF NOT EXISTS estimation_quality(
        sold_at TEXT, card_id TEXT, rarity TEXT,
        est REAL, base_price REAL, final_price REAL, ecart REAL);
    CREATE TABLE IF NOT EXISTS solde_reel(
        id INTEGER PRIMARY KEY CHECK(id=1),
        val REAL, ts TEXT);
    """)
    _cols = {r[1] for r in db.execute("PRAGMA table_info(sales_cache)")}
    db.commit()
    if "is_shiny" not in _cols:
        db.execute("ALTER TABLE sales_cache ADD COLUMN is_shiny INTEGER NOT NULL DEFAULT 0")
        db.commit()
    if "source" not in _cols:
        db.execute("ALTER TABLE sales_cache ADD COLUMN source TEXT")
        db.commit()
    _al = {r[1] for r in db.execute("PRAGMA table_info(auction_live)")}
    if _al and "start_at" not in _al:
        db.execute("ALTER TABLE auction_live ADD COLUMN start_at TEXT")
        db.commit()
    try:
        db.execute("UPDATE sales_cache SET source='live' WHERE source IS NULL")
        db.commit()
    except sqlite3.OperationalError:
        try:
            db.rollback()
        except Exception:
            pass
    _req = {
        "auction_id": "TEXT", "card_id": "TEXT", "seller_id": "TEXT", "rarity": "TEXT",
        "is_shiny": "INTEGER", "base_amount": "REAL", "last_bid": "REAL",
        "duration_min": "REAL", "first_seen": "TEXT", "last_seen": "TEXT",
        "end_at": "TEXT", "status": "TEXT", "final_price": "REAL", "settled_at": "TEXT",
    }
    _have = {r[1] for r in db.execute("PRAGMA table_info(auctions_seen)")}
    for _c, _t in _req.items():
        if _c not in _have:
            db.execute(f"ALTER TABLE auctions_seen ADD COLUMN {_c} {_t}")
            db.commit()
    db.commit()
    _DB_PRET = True
    return db


# --------------------------------------------------------------------------
# API
# --------------------------------------------------------------------------

def human_sleep(a=1.5, b=4.0):
    time.sleep(random.uniform(a, b))


MAX_429_RETRIES = 3
MAX_429_WAIT_S = 900


def _retry_after(r):
    """Secondes d'attente du header Retry-After, borne [0, MAX_429_WAIT_S].
    Valeur absente/non numerique -> 60."""
    raw = r.headers.get("Retry-After", "")
    try:
        wait = int(float(raw))
    except (TypeError, ValueError):
        wait = 60
    return max(0, min(wait, MAX_429_WAIT_S))


def api_get(session, path, params=None):
    tentatives = 0
    while True:
        human_sleep()
        _backoff_attendre()
        try:
            r = session.get(BASE_URL + path, params=params, timeout=20)
        except requests.RequestException as e:
            log("http_error", path=path, error=str(e)[:120])
            return None
        if r.status_code == 429:
            tentatives += 1
            if tentatives > MAX_429_RETRIES:
                log("rate_limited_abandon", path=path, tentatives=tentatives - 1,
                    note="429 persistant : abandon de cette requete (borne atteinte)")
                return None
            log("rate_limited", path=path, wait=int(_retry_after(r)), tentative=tentatives)
            wait_local = backoff_declenche(_retry_after(r))
            if backoff_restant() <= 0:
                # coordination morte (table illisible) : repli local borne,
                # par tranches de 15 s avec refresh du watchdog (N1)
                reste = min(wait_local, BACKOFF_CAP_S)
                while reste > 0:
                    tranche = min(reste, 15.0)
                    time.sleep(tranche)
                    reste -= tranche
                    _LAST_LOG_TS[0] = time.time()
            continue
        break
    if r.status_code < 300:
        backoff_succes()
    if r.status_code == 401:
        _AUTH_KO_TS[0] = time.time()
        log("session_failed", status=401)
        return None
    if r.status_code != 200:
        log("http_unexpected", path=path, status=r.status_code)
        return None
    try:
        return r.json()
    except Exception:
        return None


def _session_pour_post(session):
    """Session clonee pour les POST, a l'identique du navigateur (preuve HAR 201) :
    cookie Supabase seul, sous le format decoupe .0/.1 quand le token depasse la
    taille de chunk, et SANS header Authorization. Les GETs continuent d'utiliser
    la session d'origine (ils marchent tels quels)."""
    s = requests.Session()
    s.headers.update({k: v for k, v in session.headers.items()
                      if k.lower() not in ("authorization", "content-length")})
    s.headers["Content-Type"] = "application/json"
    if AUTH_TOKEN:
        nom = COOKIE_NAME
        if len(AUTH_TOKEN) > 3180:
            s.cookies.set(nom + ".0", AUTH_TOKEN[:3180], domain="www.wiki-masters.com", path="/")
            s.cookies.set(nom + ".1", AUTH_TOKEN[3180:], domain="www.wiki-masters.com", path="/")
        else:
            s.cookies.set(nom, AUTH_TOKEN, domain="www.wiki-masters.com", path="/")
    return s


def _write_guard(method, path):
    """Verrou central de TOUTE ecriture distante (POST/DELETE/PUT/PATCH).
    Retourne None si autorisee, sinon une reponse de blocage."""
    if not ALLOW_WRITES:
        log("dry_run_blocked_write", method=method, path=path)
        return {"__error__": "writes_disabled", "__sent__": False, "__blocked__": True}
    return None


def api_post(session, path, payload=None, use_bypass=False):
    """Ecriture POST. Bloquee sauf si WIKI_DRY_RUN=0 ET WIKI_ALLOW_WRITES=1.
    Contrat de retour :
      - dict json en cas de succes 2xx ;
      - {"__error__": ..., "__sent__": True}  : requete partie, resultat INCONNU -> jamais rejoue ;
      - {"__error__": ..., "__sent__": False} : rien n'a ete envoye (verrou, 429, 401) -> rejouable.
    Toute ecriture doit passer par ici (ou api_delete) : jamais de session.post/delete direct."""
    blocked = _write_guard("POST", path)
    if blocked:
        return blocked
    human_sleep(2.0, 6.0)
    _backoff_attendre()   # un POST respecte la pause 429 globale comme un GET
    try:
        r = _session_pour_post(session).post(BASE_URL + path, json=payload, timeout=20)
    except requests.RequestException as e:
        log("post_error", path=path, error=str(e)[:120])
        return {"__error__": str(e)[:120], "__sent__": True}  # envoye mais resultat inconnu
    if r.status_code == 401:
        log("session_failed", status=401)
        return {"__error__": "session_expired", "__sent__": False}
    if r.status_code == 429:
        backoff_declenche(_retry_after(r))
        return {"__error__": "rate_limited", "__sent__": False}
    if r.status_code >= 400:
        log("post_rejected", path=path, status=r.status_code, body=str(r.text)[:120])
        corps = {}
        try:
            corps = r.json()
        except Exception:
            corps = {}
        if not isinstance(corps, dict):
            corps = {}
        # le corps (error/code) DOIT remonter a l'appelant : la detection
        # captcha de ventes_auto.list_card cherche "human"/"anti-bot" dedans.
        # Sans cette propagation, un 403 human_verification_required passait
        # inapercu (plus aucun human_check_requis depuis le 03/12).
        return {"__error__": "http_" + str(r.status_code), "__sent__": True,
                "__rejected__": True, "status": r.status_code,
                "error": corps.get("error"), "code": corps.get("code")}
    log("post_done", path=path, status=r.status_code)
    backoff_succes()
    try:
        return r.json()
    except Exception:
        return {}


def api_delete(session, path, ident=None):
    """Ecriture DELETE, meme verrou central que api_post. ident (optionnel) est
    valide comme identifiant technique avant de construire le chemin."""
    blocked = _write_guard("DELETE", path)
    if blocked:
        return blocked
    _backoff_attendre()   # un DELETE respecte la pause 429 globale comme un GET
    if ident is not None:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", str(ident)):
            log("delete_rejected_id", ident=str(ident)[:40])
            return {"__error__": "invalid_id", "__sent__": False}
        path = path.rstrip("/") + "/" + str(ident)
    try:
        r = _session_pour_post(session).delete(BASE_URL + path, timeout=20)
    except requests.RequestException as e:
        log("delete_error", path=path, error=str(e)[:120])
        return {"__error__": str(e)[:120], "__sent__": True}
    if r.status_code == 401:
        log("session_failed", status=401)
        return {"__error__": "session_expired", "__sent__": False}
    if r.status_code == 429:
        backoff_declenche(_retry_after(r))
        return {"__error__": "rate_limited", "__sent__": False}
    if r.status_code >= 400:
        log("delete_rejected", path=path, status=r.status_code)
        return {"__error__": "http_" + str(r.status_code), "__sent__": True,
                "__rejected__": True, "status": r.status_code}
    log("delete_done", path=path, status=r.status_code)
    backoff_succes()
    try:
        return r.json()
    except Exception:
        return {}


# --------------------------------------------------------------------------
# Pricing
# --------------------------------------------------------------------------

def _weight(age_days: float) -> float:
    return 0.5 ** (max(age_days, 0) / HALF_LIFE_DAYS)


def _drift_carte(db, card_id):
    """Tendance propre a la carte : dernier bucket hebdo / dernier bucket
    mensuel de price_history. Borne [0.85, 1.20] ; 1.0 sans donnee.
    Personnalise l'estimation "groupe" (niveau 2) par le mouvement recent
    de CELE carte au lieu de lui appliquer la mediane de sa rarete telle quelle."""
    try:
        w = db.execute("SELECT avg FROM price_history WHERE card_id=? AND bucket='weekly' "
                       "AND avg>0 ORDER BY start DESC LIMIT 1", (card_id,)).fetchone()
        m = db.execute("SELECT avg FROM price_history WHERE card_id=? AND bucket='monthly' "
                       "AND avg>0 ORDER BY start DESC LIMIT 1", (card_id,)).fetchone()
    except Exception:
        return 1.0
    if not w or not m or not m[0]:
        return 1.0
    return max(0.80, min(1.20, w[0] / m[0]))   # borne ±20 % (choix 07/12, avant ±15 %)


def _peu_fiable(n, iqr_ratio=None):
    """Estimation peu fiable (cf. docs/ESTIMATION_NIVEAU2_recherche.md) :
    moins de 5 ventes de reference, ou prix trop disperses
    (IQR/mediane > 0.35). Cote vente : depart abaissé de 10 %."""
    if n < 5:
        return True
    return bool(iqr_ratio is not None and iqr_ratio > 0.35)


def weighted_median(pairs):
    """pairs = [(prix, poids)] -> mediane ponderee."""
    if not pairs:
        return None
    pairs = sorted(pairs)
    total = sum(w for _, w in pairs)
    if total <= 0:
        return None
    cum = 0.0
    for price, w in pairs:
        cum += w
        if cum >= total / 2:
            return price
    return pairs[-1][0]


def confidence_score(n: int, last_sale_age_days) -> float:
    if n <= 0:
        return 0.05
    c_n = min(n, CONF_N_MAX) / CONF_N_MAX
    if last_sale_age_days is None:
        return 0.2
    # demi-vie de fraichure alignee sur celle des ventes : 7 j (choix 07/12)
    c_fresh = 0.5 ** (max(last_sale_age_days, 0) / 7)
    return round(min(1.0, c_n * (0.4 + 0.6 * c_fresh)), 2)


def _hedonic_estimate(db, card_id, rarity):
    """Estimation par modele hedonique entraine (hedonic_model). None si inutilisable.
    Toute erreur (table absente avant le premier entrainement, donnees incompletes)
    revient a None : la cascade continue sur le plancher, jamais d'exception."""
    import json
    import math
    try:
        row = db.execute("SELECT value FROM hedonic_model WHERE key='model'").fetchone()
        if not row:
            return None
        m = json.loads(row[0])
    except Exception:
        return None
    if m.get("n", 0) < 25 or m.get("r2", 0) < 0.2:
        return None
    conf = m.get("conf")
    if conf is None:
        conf = 0.35 if m.get("n", 0) >= 40 else 0.2
    try:
        feats = db.execute(
            "SELECT pageviews, q_score FROM collection_analytics WHERE card_id=?",
            (card_id,)).fetchone()
        if not feats:
            feats = db.execute(
                "SELECT pageviews, q_score FROM auctions_seen WHERE card_id=? AND pageviews IS NOT NULL",
                (card_id,)).fetchone()
    except Exception:
        return None
    if not feats or not feats[0] and not feats[1]:
        return None
    x = [1.0] + [1.0 if rarity == r else 0.0 for r in ("C", "PC", "R", "SR")]         + [math.log1p(max(0, feats[0] or 0)), (feats[1] or 0) / 10.0]
    est = math.exp(min(sum(a * b for a, b in zip(x, m["coef"])), 8.0))
    if rarity in ("UR", "L"):
        return None
    return {"estimate": round(est, 1), "source": "hedonic(n=" + str(m["n"]) + ")",
            "confidence": conf, "n_ventes": 0, "peu_fiable": True}


def _pooling_estimate(db, card_id, rarity):
    """Modele P3 (modele_prix2) : pooling bayesien + tendance, fourchette P10/P50/P90.
    Gated P4 : ne conduit que si la carte a des ventes propres (source pooling)
    ET une confiance >= POOLING_MIN_CONF, sinon None (la cascade garde la main).
    Le modele est re-entraine au plus toutes les POOLING_TTL secondes."""
    import modele_prix2
    try:
        now_s = time.time()
        if _pooling_cache["model"] is None or now_s - _pooling_cache["t"] > POOLING_TTL:
            _pooling_cache["model"] = modele_prix2.entrainer(db)
            _pooling_cache["t"] = now_s
        model = _pooling_cache["model"]
        if model is None:
            return None
        q = modele_prix2.predict_db(model, db, card_id, rarity)
    except Exception:
        return None
    if q.get("source") != "pooling" or not q.get("n"):
        return None
    newest = db.execute("SELECT MAX(settled_at) FROM sales_cache "
                        "WHERE card_id=? AND final_price > 0", (card_id,)).fetchone()[0]
    dt = parse_iso(newest or "")
    age = (datetime.now(timezone.utc) - dt).days if dt else None
    conf = confidence_score(q["n"], age)
    if conf < POOLING_MIN_CONF:
        return None
    return {"estimate": round(q["p50"], 1),
            "source": "pooling(n=%s,w=%s)" % (q["n"], q["w_eff"]),
            "confidence": round(conf, 2),
            "p10": round(q["p10"], 1), "p90": round(q["p90"], 1)}


def estimate_card(db, card_id: str, rarity: str, is_shiny: bool = False) -> dict:
    """Cascade : pooling (gated) -> ventes reelles de la carte -> agregats
    hebdo (price_history) -> etat du marche -> plancher.
    Les ventes reelles (source != 'price_history') et les agregats hebdomadaires
    (moyennes par semaine) ne sont JAMAIS melangees : les agregats sont une
    source distincte, a confiance plafonnee."""
    now = datetime.now(timezone.utc)
    ventes_reelles = "(source IS NULL OR source != 'price_history')"
    # Normalisation d'entree : l'API collection renvoie des libelles ("Super Rare")
    # alors que sales_cache/market_state sont indexes par codes ("SR", vu chez
    # l'utilisateur). Sans ca, le niveau 2 (etat du marche) etait rate pour ces
    # cartes et l'estimation tombait direct au plancher.
    rarity = rarity_code(rarity)

    # Niveau 1 bis (P4) : pooling P3, gated. Il ne conduit que s'il a assez de
    # ventes propres et fraiches ; sinon la cascade historique continue.
    p = _pooling_estimate(db, card_id, rarity)
    if p:
        return p

    # Niveau 1 : ventes REELLES de CETTE carte (base locale, alimentee par analyse_marche)
    rows = db.execute(
        "SELECT final_price, settled_at FROM sales_cache WHERE card_id=? "
        "AND is_shiny=? AND " + ventes_reelles
        + " ORDER BY settled_at DESC", (card_id, int(bool(is_shiny)))).fetchall()
    if not rows and is_shiny:
        # pas de donnee shiny : repli explicite sur les ventes non shiny
        rows = db.execute(
            "SELECT final_price, settled_at FROM sales_cache WHERE card_id=? "
            "AND is_shiny=0 AND " + ventes_reelles, (card_id,)).fetchall()
    if rows:
        pairs = []
        for price, settled in rows:
            dt = parse_iso(settled or "")
            age = (now - dt).days if dt else HALF_LIFE_DAYS
            pairs.append((price, _weight(age)))
        iqr = None
        if len(pairs) >= 5:
            ps = sorted(p for p, _ in pairs)
            q1 = ps[len(ps) // 4]
            q3 = ps[(3 * len(ps)) // 4]
            iqr = q3 - q1
            lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
            kept = [(p, w) for p, w in pairs if lo <= p <= hi]
            if kept:
                pairs = kept
        med = weighted_median(pairs)
        newest = parse_iso(rows[0][1] or "")
        age_newest = (now - newest).days if newest else None
        # tendance : les 2 ventes plus recentes vs les 2 plus anciennes
        trend = 1.0
        if len(rows) >= 4:
            recent = statistics.mean(p for p, _ in pairs[:2])
            old = statistics.mean(p for p, _ in pairs[-2:])
            if old > 0:
                trend = max(0.85, min(1.20, recent / old))
        est_item = round(med * trend, 1)
        n = len(pairs)
        # Shrinkage (recherche estimation niveau 2, docs/ESTIMATION_NIVEAU2_recherche.md
        # §3) : avec 1 ou 2 ventes seulement, tirer l'estimation vers la mediane du
        # groupe (meme rarete, etat du marche < 14 j) au lieu de suivre une unique
        # vente potentiellement aberrante : est = (n*item + 5*groupe) / (n + 5).
        shrink = ""
        if n < 3:
            grp = None
            for shiny_g in (int(bool(is_shiny)), 0):
                grow = db.execute("SELECT median, updated_at FROM market_state "
                                  "WHERE rarity=? AND is_shiny=?", (rarity, shiny_g)).fetchone()
                if grow and grow[0] and (now - (parse_iso(grow[1] or "") or now)).days <= 14:
                    grp = grow[0]
                    break
            if grp:
                est_item = round((n * est_item + 5 * grp) / (n + 5), 1)
                shrink = "+shrink"
        conf = confidence_score(len(rows), age_newest)
        if shrink:
            # la carte reste listable avec une estimation shrinkee : le flag
            # peu_fiable fait baisser le prix de depart a sa place
            conf = max(conf, 0.42)
        return {"estimate": est_item, "source": f"card_sales(n={n}/{len(rows)}){shrink}",
                "confidence": conf, "n_ventes": n,
                "peu_fiable": _peu_fiable(n, (iqr / med) if (iqr and med) else None)}

    # Niveau 1.5 : agregats hebdomadaires (price_history) de cette carte.
    # Moyennes de semaines entieres : source distincte, confiance plafonnee.
    hist = db.execute(
        "SELECT avg FROM price_history WHERE card_id=? AND bucket='weekly' "
        "AND avg IS NOT NULL", (card_id,)).fetchall()
    if hist and not is_shiny:
        prix = sorted(a[0] for a in hist)
        med_hist = prix[len(prix) // 2]
        return {"estimate": round(med_hist, 1),
                "source": f"history_weekly(n={len(prix)})",
                "confidence": 0.3, "n_ventes": 0, "peu_fiable": True}
        # conf PLAFONNEE a 0.3 : ce sont des moyennes de semaines entieres, pas
        # des ventes individuelles (source distincte, cf. docstring). 0.3 <
        # MIN_CONFIDENCE (0.4, ventes_auto) : ces cartes ne partent plus en
        # vente automatique ; retour au contrat "agregats = jamais listables".

    # Niveau 2 : etat du marche par (rarete, shiny). TTL : un etat trop vieux
    # n'autorise plus une decision automatique (confiance ramenee sous tout seuil).
    MARKET_TTL_DAYS = 14
    for shiny in (int(is_shiny), 0):
        row = db.execute(
            "SELECT median, n, updated_at FROM market_state WHERE rarity=? AND is_shiny=?",
            (rarity, shiny)).fetchone()
        if row and row[0]:
            age = (now - (parse_iso(row[2]) or now)).days
            if age > MARKET_TTL_DAYS:
                continue
            # estimation = valeur marche BRUTE x drift de la carte (le drift
            # suit le mouvement recent de CETTE carte, ce n'est pas la decote
            # d'enchere courte qui reste une decision de mise en vente dans
            # ventes_auto.compute_base_price).
            drift = _drift_carte(db, card_id)
            return {"estimate": round(row[0] * drift, 1),
                    "source": f"market({rarity},shiny={shiny},n={row[1]})"
                              + ("+drift" if abs(drift - 1.0) > 0.005 else ""),
                    "confidence": round(min(row[1], CONF_N_MAX) / CONF_N_MAX * (0.5 if age > 7 else 1.0), 2),
                    "n_ventes": int(row[1] or 0), "peu_fiable": _peu_fiable(int(row[1] or 0))}

    # Niveau 2.5 : modele hedonique (entraine sur les ventes reelles)
    h = _hedonic_estimate(db, card_id, rarity)
    if h:
        return h

    # Niveau 3 : plancher (code de rarete normalise : "Super Rare" -> "SR")
    return {"estimate": RARITY_FLOOR.get(rarity_code(rarity), 5),
            "source": "floor", "confidence": 0.1, "n_ventes": 0, "peu_fiable": True}


def compute_market_state(db):
    """Agregue sales_cache par (rarete, shiny) sur les 30 derniers jours.
    Seules les ventes REELLES comptent : les agregats hebdomadaires
    (source='price_history') restent dans price_history et ne sont pas
    recomptes ici comme des ventes individuelles."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=FRESH_DAYS)).isoformat()
    rows = db.execute(
        "SELECT rarity, is_shiny, final_price, settled_at FROM sales_cache "
        "WHERE settled_at>=? AND (source IS NULL OR source != 'price_history')",
        (cutoff,)).fetchall()
    groups = {}
    for rarity, shiny, price, settled in rows:
        groups.setdefault((rarity or "?", shiny or 0), []).append((price, settled))
    for (rarity, shiny), sales in groups.items():
        prices = sorted(p for p, _ in sales)
        pairs = []
        now = datetime.now(timezone.utc)
        for p, s in sales:
            dt = parse_iso(s or "")
            pairs.append((p, _weight((now - dt).days if dt else HALF_LIFE_DAYS)))
        n = len(prices)
        med = weighted_median(pairs)
        p25 = prices[max(0, int(0.25 * (n - 1)))]
        p75 = prices[min(n - 1, int(0.75 * (n - 1)))]
        newest = max(parse_iso(s or "") or now for _, s in sales)
        conf = confidence_score(n, (now - newest).days)
        db.execute("""INSERT OR REPLACE INTO market_state
            (rarity, is_shiny, updated_at, median, p25, p75, min_recent, max_recent, n, confidence)
            VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (rarity, shiny, now_iso(), med, p25, p75, prices[0], prices[-1], n, conf))
    db.commit()


# --------------------------------------------------------------------------
# KPI partages panneau/dashboard (audit P3) : gain realise FIFO, solde reel,
# libelles de source en francais. UNE seule implementation, ici : le panneau
# et le dashboard affichent les memes chiffres, calculs de la meme facon.
# --------------------------------------------------------------------------

def gain_realise(db) -> float:
    """Gain realise en wb : pour chaque vente confirmee (flux_wb), prix de
    vente moins le cout du lot d'achat le plus ancien encore ouvert, matche
    FIFO par titre ; une vente sans achat connu (carte sortie d'un paquet,
    cout de base nul) compte entiere. flux_wb absent (panneau jamais lance)
    -> 0.0 : KPI d'affichage, jamais d'exception."""
    try:
        achats = {}
        for titre, montant in db.execute(
                "SELECT titre, montant FROM flux_wb WHERE type_n='achat' ORDER BY ts"):
            achats.setdefault(titre, []).append(montant)
        gain = 0.0
        for titre, montant in db.execute(
                "SELECT titre, montant FROM flux_wb WHERE type_n='vente' ORDER BY ts"):
            lots = achats.get(titre)
            if lots:
                gain += montant - lots.pop(0)
            else:
                gain += montant
        return round(gain, 2)
    except sqlite3.OperationalError:
        return 0.0


def ecrire_solde(db, montant: float):
    """Persiste le solde reel (wb disponibles en jeu, relu sur /api/wikibidous)
    dans bot.db : le dashboard l'affiche meme panneau ferme et la valeur
    survit aux redemarrages. Une seule ligne (id=1), le dernier etat gagne.
    busy_timeout releve + 1 retry : le 'database is locked' du panneau en
    rafale (state_erreur 07/12) ne remonte plus."""
    db.execute("PRAGMA busy_timeout=15000")   # connexion de l'appelant parfois sans ce reglage
    for tentative in range(2):
        try:
            db.execute("INSERT OR REPLACE INTO solde_reel(id, val, ts) VALUES(1, ?, ?)",
                       (float(montant), now_iso()))
            db.commit()
            return
        except sqlite3.OperationalError as e:
            if tentative or "database is locked" not in str(e):
                raise
            time.sleep(1.5)


def lire_solde(db) -> dict:
    """Dernier solde reel persiste : {"val": float|None, "ts": iso|None}.
    Table absente (vieille base pas encore migree) -> {"val": None, "ts": None}."""
    try:
        row = db.execute("SELECT val, ts FROM solde_reel WHERE id=1").fetchone()
    except sqlite3.OperationalError:
        return {"val": None, "ts": None}
    if not row:
        return {"val": None, "ts": None}
    return {"val": row[0], "ts": row[1]}


_LIBELLES_SOURCE = {
    "card_sales": "ventes réelles",
    "market": "marché",
    "hedonic": "modèle",
    "pooling": "ventes groupées",
    "floor": "plancher",
}


def libelle_source(source) -> str:
    """Traduit un code de source technique en libelle francais pour l'interface.
    Les parametres entre parentheses sont conserves (sauf shiny=, detail
    technique inutile a l'affichage), les suffixes +shrink/+drift sont
    rattaches ; toute source inconnue est renvoyee telle quelle."""
    s = str(source or "")
    m = re.match(r"^([a-z_]+)\((.*)\)(.*)$", s)
    if not m:
        return _LIBELLES_SOURCE.get(s, s)
    nom, params, suffixe = m.groups()
    if nom not in _LIBELLES_SOURCE:
        return s
    gardes = [p for p in params.split(",") if p and not p.strip().startswith("shiny=")]
    if not gardes:
        return _LIBELLES_SOURCE[nom] + suffixe
    return _LIBELLES_SOURCE[nom] + " (" + ",".join(gardes) + ")" + suffixe
