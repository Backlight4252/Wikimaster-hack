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

BASE_URL = "https://www.wiki-masters.com"
CF_BYPASS_BASE = "http://localhost:8000"
CF_BYPASS_HOSTNAME = "wiki-masters.com"
COOKIE_NAME = "sb-cyrxjeppjqsxxjayfrur-auth-token"
# Tous les fichiers du projet sont ancrés au répertoire du script (AUD-23) :
# lancer un robot depuis un autre répertoire courant ne crée plus de base ni de
# logs parallèles, et .env est toujours trouvé.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_FILE = os.path.join(BASE_DIR, ".env")
DB_FILE = os.path.join(BASE_DIR, "bot.db")
LOG_FILE = os.path.join(BASE_DIR, "log.jsonl")

# --- Parametres de pricing (ajustables) ---
HALF_LIFE_DAYS = 14          # une vente de 14 jours pese 2x moins qu'une d'hier
FRESH_DAYS = 30              # fenetre pour les stats du marche
CONF_N_MAX = 5               # nb de ventes pour une confiance maximale
POOLING_MIN_CONF = 0.4       # gate P4 : le pooling ne conduit qu'au-dessus
POOLING_TTL = 600.0          # re-entrainement du modele pooling au plus toutes les 10 min
RARITY_FLOOR = {"C": 5, "PC": 10, "R": 20, "SR": 30, "UR": 50, "L": 200}
ASK_DISCOUNT = 0.5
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


def make_session():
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
    print(f"[{entry['ts'][11:19]}] {event} " + " ".join(f"{k}={v}" for k, v in data.items()))


def now_iso():
    return datetime.now(timezone.utc).isoformat()


STOP_FILE = os.path.join(BASE_DIR, "stop.txt")


def check_stop():
    """Vrai si stop.txt existe (demande d'arret global depuis le panneau).
    Chaque boucle principale de robot l'interroge a chaque cycle."""
    return os.path.exists(STOP_FILE)


def instance_unique(nom):
    """Verrou mono-instance au niveau OS (un seul exemplaire du robot par script).
    Retourne le handle a garder ouvert, ou None si une instance tourne deja."""
    import os as _os
    doss = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "locks")
    _os.makedirs(doss, exist_ok=True)
    f = open(_os.path.join(doss, nom + ".lock"), "a+")
    try:
        if _os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    f.seek(0)
    f.truncate()
    f.write(str(_os.getpid()))
    f.flush()
    return f


def parse_iso(s):
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return None


def connect_db():
    db = sqlite3.connect(DB_FILE, timeout=30)
    db.execute("PRAGMA journal_mode=WAL")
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
    CREATE TABLE IF NOT EXISTS app_kv(
        k TEXT PRIMARY KEY, v TEXT NOT NULL);
    """)
    _cols = {r[1] for r in db.execute("PRAGMA table_info(sales_cache)")}
    db.commit()
    if "is_shiny" not in _cols:
        db.execute("ALTER TABLE sales_cache ADD COLUMN is_shiny INTEGER NOT NULL DEFAULT 0")
        db.commit()
    if "source" not in _cols:
        db.execute("ALTER TABLE sales_cache ADD COLUMN source TEXT")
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
            wait = _retry_after(r)
            log("rate_limited", path=path, wait=wait, tentative=tentatives)
            time.sleep(wait)
            continue
        break
    if r.status_code == 401:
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
    try:
        r = _session_pour_post(session).post(BASE_URL + path, json=payload, timeout=20)
    except requests.RequestException as e:
        log("post_error", path=path, error=str(e)[:120])
        return {"__error__": str(e)[:120], "__sent__": True}  # envoye mais resultat inconnu
    if r.status_code == 401:
        log("session_failed", status=401)
        return {"__error__": "session_expired", "__sent__": False}
    if r.status_code == 429:
        time.sleep(_retry_after(r))
        return {"__error__": "rate_limited", "__sent__": False}
    if r.status_code >= 400:
        log("post_rejected", path=path, status=r.status_code, body=str(r.text)[:120])
        return {"__error__": "http_" + str(r.status_code), "__sent__": True,
                "__rejected__": True, "status": r.status_code}
    log("post_done", path=path, status=r.status_code)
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
        time.sleep(_retry_after(r))
        return {"__error__": "rate_limited", "__sent__": False}
    if r.status_code >= 400:
        log("delete_rejected", path=path, status=r.status_code)
        return {"__error__": "http_" + str(r.status_code), "__sent__": True,
                "__rejected__": True, "status": r.status_code}
    log("delete_done", path=path, status=r.status_code)
    try:
        return r.json()
    except Exception:
        return {}


# --------------------------------------------------------------------------
# Pricing
# --------------------------------------------------------------------------

def _weight(age_days: float) -> float:
    return 0.5 ** (max(age_days, 0) / HALF_LIFE_DAYS)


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
    c_fresh = 0.5 ** (max(last_sale_age_days, 0) / 14)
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
            "confidence": conf}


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
        return {"estimate": round(med * trend, 1), "source": f"card_sales(n={len(pairs)}/{len(rows)})",
                "confidence": confidence_score(len(rows), age_newest)}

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
                "confidence": 0.3}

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
            return {"estimate": round(row[0] * ASK_DISCOUNT, 1),
                    "source": f"market({rarity},shiny={shiny},n={row[1]})",
                    "confidence": round(min(row[1], CONF_N_MAX) / CONF_N_MAX * (0.5 if age > 7 else 1.0), 2)}

    # Niveau 2.5 : modele hedonique (entraine sur les ventes reelles)
    h = _hedonic_estimate(db, card_id, rarity)
    if h:
        return h

    # Niveau 3 : plancher
    return {"estimate": RARITY_FLOOR.get(rarity, 5), "source": "floor", "confidence": 0.1}


def libelle_source(source):
    """Traduit une source technique de la cascade en libell\u00e9 fran\u00e7ais
    affichable ; le nombre de donn\u00e9es (n=) est conserv\u00e9 quand il existe."""
    s = str(source or "")
    if "(" in s and s.endswith(")"):
        base, detail = s.split("(", 1)
        detail = detail.rstrip(")")
    else:
        base, detail = s, ""
    label = {"pooling": "ventes group\u00e9es", "card_sales": "ventes r\u00e9elles",
             "history_weekly": "historique hebdo", "market": "march\u00e9",
             "hedonic": "mod\u00e8le", "floor": "plancher"}.get(base)
    if label is None:
        return s or "?"
    if base == "market" and detail:
        detail = ",".join(p for p in detail.split(",") if not p.startswith("shiny="))
    return label + (" (" + detail + ")" if detail else "")


def gain_realise(db):
    """Gain r\u00e9alis\u00e9 = reventes - achats (FIFO par titre, pertes incluses).
    Une vente sans achat correspondante (carte tir\u00e9e d'un paquet) compte au
    prix de vente entier (co\u00fbt d'acquisition nul). Source unique partag\u00e9e par
    le panneau et le dashboard."""
    try:
        achats = {}
        for titre, montant in db.execute(
                "SELECT titre, montant FROM flux_wb WHERE type_n='achat' ORDER BY ts"):
            achats.setdefault(titre, []).append(montant)
        total = 0.0
        for titre, montant in db.execute(
                "SELECT titre, montant FROM flux_wb WHERE type_n='vente' ORDER BY ts"):
            file_a = achats.get(titre)
            if file_a:
                total += montant - file_a.pop(0)
            else:
                total += montant
        return round(total, 1)
    except sqlite3.OperationalError:
        return 0.0


def ecrire_solde(db, solde):
    """Persiste le dernier solde r\u00e9el connu (lu du site par le panneau) pour
    que les autres outils (dashboard) l'affichent sans nouvel appel API."""
    db.execute("INSERT OR REPLACE INTO app_kv(k, v) VALUES('solde_wb', ?)",
               (json.dumps({"val": solde,
                            "ts": datetime.now(timezone.utc).isoformat()}),))
    db.commit()


def lire_solde(db):
    """Renvoie {val, ts} du dernier solde r\u00e9el persist\u00e9, ou None."""
    try:
        row = db.execute("SELECT v FROM app_kv WHERE k='solde_wb'").fetchone()
        return json.loads(row[0]) if row else None
    except Exception:
        return None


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
