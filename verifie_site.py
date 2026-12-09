"""Verifie_site - sante du site WikiMasters vue par le bot. LECTURE SEULE.
Aucun POST/DELETE/PUT/PATCH (le double verrou n'est meme pas sollicite) :
cette verif ne peut jamais ecrire sur le compte, contourner un captcha ou
rejouer une action. Verifs basees sur tout ce que le projet sait du site :
  - session (cookie Supabase + Bearer) : 401 = cookie expire -> refresh_cookie.py
  - token .env : expires_at (~1 h de vie) -> si < 15 min, la chaine de maintenance doit passer
  - 429 : le site limite le rythme -> attendre, JAMAIS insister
  - captcha / verification humaine : arret propre, resolution manuelle Firefox
  - structure des endpoints : un changement de format casse les robots sans bruit
  - composants locaux : panneau (port PANEL_PORT), dashboard (dashboard_data.js),
    bot.db en lecture seule, fraicheur des logs des chaines (refresh_cookie, 45 min)
Chaque anomalie est logguee dans log.jsonl avec les evenements que le panneau
traduit deja (session_ok, session_failed, rate_limited, http_error...).
Apres toute modification de la stack (endpoint, robot, composant, log), ce
script DOIT etre mis a jour : voir la competence .vibe/skills/verif-stack/.

Usage :
  python verifie_site.py            -> verification complete (site + local)
  python verifie_site.py rapide     -> joignabilite + session + token (2 GET)
  python verifie_site.py boucle 10  -> complete toutes les 10 min (stop.txt respecte)
Codes retour : 0 = sain, 1 = au moins un probleme (utilisable en .bat).
"""
import base64
import json
import os
import sqlite3
import sys
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import requests

import wiki_api as w


def _sortie_utf8():
    """Sortie en UTF-8 meme capturee (pipe, .bat, CI). Sous Windows, une
    sortie non-console herite de cp1252 : le premier symbole Unicode
    (✓/✗/⚠/═) leve UnicodeEncodeError et tue la verification sans aucun
    diagnostic (code != 0). Sans effet si stdout est remplace (tests)."""
    for _f in (sys.stdout, sys.stderr):
        if hasattr(_f, "reconfigure"):
            try:
                _f.reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                pass


_sortie_utf8()

BASE = w.BASE_URL
# Ancrage des fichiers locaux au dossier du script (comme wiki_api.BASE_DIR) :
# verifie_site doit trouver bot.db, log.jsonl, les logs de chaines et les .bat
# quel que soit le repertoire courant (lance depuis un autre CWD, tout etait
# « absent » -> faux negatifs sur toutes les verifs locales).
RACINE = os.path.dirname(os.path.abspath(__file__))


def _chemin(nom):
    return nom if os.path.isabs(nom) else os.path.join(RACINE, nom)


def _db_ro():
    """URI sqlite lecture seule de bot.db, ancrée à RACINE (l'URI exige des /)."""
    return "file:" + _chemin("bot.db").replace(os.sep, "/") + "?mode=ro"
CAPTCHES_MARQUEURS = ("captcha", "human_verification", "anti-bot", "vérification humaine",
                      "verification humaine", "just a moment", "challenge-platform")
CONSEILS = {
    "site": "Site injoignable ou anormal : reessaie dans quelques minutes ; si le panneau "
            "affiche des donnees perimees, c'est la cause probable.",
    "session": "Session expiree : lance refresh_cookie.py (ou attends la chaine de maintenance) puis relance.",
    "token": "Token du .env expire : refresh_cookie.py le reconstruit depuis Firefox.",
    "rate_limit": "Le site limite le rythme : attends quelques minutes, ne relance pas en boucle serree.",
    "captcha": "Verification humaine demandee : resous-la dans Firefox puis relance. Aucun "
               "contournement n'est fait ni possible depuis ce script.",
    "panneau": "Panneau local ne repond pas : relance redemarre_tout.bat (ou panneau.bat), "
               "puis recharge l'onglet du panneau.",
    "dashboard": "Dashboard fige : le process dashboard.py ne regenere plus dashboard_data.js "
                 "- relance dashboard.bat.",
    "bdd": "bot.db illisible en lecture seule : ne lance aucun robot et investigue "
           "(disque plein, antivirus, WAL corrompu).",
    "chaine": "La chaine de maintenance (refresh_cookie, toutes les 45 min) n'a rien ecrit "
              "depuis plus de 1 h30 : le token expirera sans etre renouvele - relance la "
              "chaine (demarre_tout.bat).",
    "watchdog": "Redemarrages watchdog recurrents en 24 h : un robot se bloque souvent "
                "(site ou reseau lent, ou veille S0 du PC : kills en grappe au reveil). "
                "Compare l'heure des watchdog_kill de log.jsonl aux reveils du PC : tous "
                "regroupes au reveil = residu de veille, a ignorer ; repetes sur le meme "
                "robot hors veille = blocage ou seuil a investiguer.",
}


def _scan_captcha(texte):
    bas = str(texte or "").lower()
    return [m for m in CAPTCHES_MARQUEURS if m in bas]


def get_simple(session, path, params=None):
    """GET brut sans retry 429 : le but est de RAPPORTER, pas d'insister."""
    t0 = time.perf_counter()
    r = session.get(BASE + path, params=params, timeout=20)
    if r.status_code == 401:
        # verifie_site n'utilise pas wiki_api.api_get (le seul endroit qui
        # pose _AUTH_KO_TS) : sans cette ligne, auth_ko_recent() reste faux
        # pour toujours et le recharge_env() de boucle() ne s'executait
        # jamais — .env jamais recharge, 401 repetes en boucle meme apres un
        # refresh_cookie. Meme convention qu'api_get (wiki_api.py:498).
        w._AUTH_KO_TS[0] = time.time()
    return r, round((time.perf_counter() - t0) * 1000)


def _decode_token():
    """Champs du token Supabase du .env (sans jamais afficher le token)."""
    try:
        payload = w.AUTH_TOKEN.split("base64-", 1)[-1]
        payload += "=" * (-len(payload) % 4)
        return json.loads(base64.urlsafe_b64decode(payload))
    except Exception:
        return {}


def verdict(symbole, msg):
    print(f"  {symbole} {msg}")


def verif_site_joignable(session):
    print("1. Site joignable")
    try:
        r, ms = get_simple(session, "/")
    except requests.RequestException as e:
        w.log("http_error", verif="site", error=str(e)[:120])
        verdict("✗", f"site injoignable ({str(e)[:80]})")
        return "site", None
    cap = _scan_captcha(r.text[:4000])
    if r.status_code == 200 and not cap:
        verdict("✓", f"accueil 200 en {ms} ms")
        return None, ms
    if cap or r.status_code in (403, 503):
        w.log("human_verification_required", verif="site", status=r.status_code,
              note="page d'accueil = challenge (Cloudflare/captcha) - resolution manuelle dans Firefox")
        verdict("✗", f"challenge/blocage en acces libre (HTTP {r.status_code}) - "
                     f"resous la verification dans Firefox, n'insiste pas")
        return "captcha", ms
    if r.status_code == 429:
        wait = r.headers.get("Retry-After", "?")
        w.log("rate_limited", verif="site", wait=wait,
              note="429 sur l'accueil : le site limite - attendre avant toute verification")
        verdict("✗", f"429 sur l'accueil (Retry-After: {wait}) - le site demande un ralentissement")
        return "rate_limit", ms
    w.log("http_unexpected", verif="site", status=r.status_code)
    verdict("⚠", f"accueil HTTP {r.status_code} en {ms} ms (le site repond mais anormal)")
    return "site", ms


def verif_session(session):
    print("2. Session (cookie + Bearer)")
    try:
        r, ms = get_simple(session, "/api/wikibidous")
    except requests.RequestException as e:
        w.log("http_error", verif="session", error=str(e)[:120])
        verdict("✗", f"requete session impossible ({str(e)[:80]})")
        return "site", None
    if r.status_code == 429:
        wait = r.headers.get("Retry-After", "?")
        w.log("rate_limited", verif="session", wait=wait,
              note="429 des la premiere requete : le site limite - attendre avant toute verification")
        verdict("✗", f"429 des la 1re requete (Retry-After: {wait}) - le site demande un ralentissement")
        return "rate_limit", ms
    if r.status_code == 401:
        w.log("session_failed", verif="session", status=401,
              note="cookie/token refuses - lance refresh_cookie.py (ou attends la chaine de maintenance)")
        verdict("✗", "401 : session expiree - lance refresh_cookie.py pour un cookie frais")
        return "session", ms
    if r.status_code != 200:
        w.log("http_unexpected", verif="session", status=r.status_code)
        verdict("⚠", f"HTTP {r.status_code} sur /api/wikibidous (inattendu)")
        return "site", ms
    solde = None
    try:
        solde = r.json().get("balance")
    except Exception:
        pass
    w.log("session_ok", verif="session", solde=solde, latence_ms=ms)
    verdict("✓", f"session acceptee en {ms} ms" + (f" - solde {solde} wb" if solde is not None else ""))
    return None, ms


def verif_token():
    print("3. Token du .env (expiration)")
    if not w.AUTH_TOKEN:
        return "token"
    d = _decode_token()
    exp = d.get("expires_at")
    if not exp:
        verdict("⚠", "expires_at absent du token : expiration non verifiable")
        return None
    reste = exp - time.time()
    if reste <= 0:
        w.log("session_failed", verif="token", note="token .env deja expire - refresh_cookie.py requis")
        verdict("✗", f"token EXPIRE depuis {round(-reste / 60)} min - lance refresh_cookie.py")
        return "token"
    if reste < 900:
        w.log("site_verif", verif="token", reste_min=round(reste / 60),
              note="token bientot expire : la chaine de maintenance (refresh_cookie) doit passer")
        verdict("⚠", f"token expire dans {round(reste / 60)} min - laisse la chaine de maintenance rafraichir ; "
                     f"lance refresh_cookie.py seulement si les robots prennent des 401")
        return None
    verdict("✓", f"token valide encore {round(reste / 60)} min")
    return None


def verif_endpoint(session, nom, path, params, champ_attendu):
    print(f"  - {nom}")
    try:
        r, ms = get_simple(session, path, params=params)
    except requests.RequestException as e:
        w.log("http_error", verif="endpoint", path=path, error=str(e)[:120])
        verdict("✗", f"requete impossible ({str(e)[:80]})")
        return "site"
    if r.status_code == 429:
        w.log("rate_limited", verif="endpoint", path=path, note="429 - verifier plus tard")
        verdict("⚠", "429 (limite de rythme) - a reverifier plus tard")
        return "rate_limit"
    if r.status_code == 401:
        verdict("✗", "401 : session expirée")
        return "session"
    if r.status_code != 200:
        w.log("http_unexpected", verif="endpoint", path=path, status=r.status_code)
        verdict("⚠", f"HTTP {r.status_code}")
        return "site"
    cap = _scan_captcha(r.text[:4000])
    if cap:
        w.log("human_verification_required", verif="endpoint", path=path,
              note="signal captcha dans la reponse - arret propre conseille, resolution dans Firefox")
        verdict("✗", f"signal de verification humaine dans la reponse ({', '.join(cap)})")
        return "captcha"
    try:
        d = r.json()
    except Exception:
        w.log("site_structure", path=path, note="reponse non JSON")
        verdict("⚠", "200 mais reponse non JSON - l'API a peut-etre change")
        return None
    if champ_attendu and (not isinstance(d, dict) or champ_attendu not in d):
        w.log("site_structure", path=path, attendu=champ_attendu,
              note="champ attendu absent : l'API a peut-etre change de format")
        verdict("⚠", f"200 mais champ '{champ_attendu}' absent - format d'API change ?")
        return None
    verdict("✓", f"200 en {ms} ms, format conforme")
    return None


def verif_horloge(session):
    print("  - horloge du site vs PC")
    try:
        r = session.head(BASE + "/", timeout=10)
        srv = parsedate_to_datetime(r.headers.get("Date"))
        ecart = abs((datetime.now(timezone.utc) - srv).total_seconds())
        if ecart > 120:
            verdict("⚠", f"decalage de {round(ecart)} s : les durees d'enchere affichees seraient "
                         f"faussees (regler l'heure Windows)")
            return None
        verdict("✓", f"horloge synchronisee (ecart {round(ecart)} s)")
    except Exception:
        verdict("⚠", "impossible de lire l'horloge du site (sans gravite)")
    return None


# --- Composants locaux (aucune requete vers le site) -------------------------

PANEL_PORT = int(os.environ.get("PANEL_PORT", "8765"))

# logs des chaines : age max avant alerte, et bloquant ou non.
# refresh_cookie est relance par demarre_tout toutes les 45 min
# (REFRESH_COOKIE_EVERY = 45*60, demarre_tout.py:22, mesure du 07/12) :
# au-dela de 1 h30 sans ecriture (2 cycles manques), le token est deja
# mort ou meurt imminent -> bloquant. L'ancien seuil 7 h datait de
# l'epoque « chaine toutes les 6 h » : l'alerte arrivait ~9 cycles trop tard.
# Les autres robots ont des rythmes variables : au-dela de 24 h on alerte
# sans bloquer le code retour.
LOGS_CHAINES = (
    ("refresh_cookie_chaine.log", 1.5, True),
    ("ventes_auto.log", 24.0, False),
    ("sniper.log", 24.0, False),
    ("tresorie.log", 24.0, False),
    ("analyse_marche.log", 24.0, False),
    ("packs_auto.log", 24.0, False),
    ("sales_from_history_chaine.log", 24.0, False),
    ("flip_scan_chaine.log", 24.0, False),
    ("historique_prix_chaine.log", 24.0, False),
    ("entrainer_modele_chaine.log", 24.0, False),
    ("analyse_horaire_chaine.log", 24.0, False),
    ("lanceur.log", 24.0, False),
)

BATS_ESSENTIELS = ("verifie_site.bat", "redemarre_tout.bat", "demarre_tout.bat",
                   "arrete_tout.bat", "panneau.bat", "dashboard.bat")


def _age_heures(fichier):
    try:
        return (time.time() - os.path.getmtime(fichier)) / 3600.0
    except OSError:
        return None


def verif_panneau():
    print("  - panneau local (port %d)" % PANEL_PORT)
    try:
        r = requests.get(f"http://127.0.0.1:{PANEL_PORT}/static/app.js", timeout=5)
    except requests.RequestException as e:
        w.log("site_verif", verif="panneau", note="panneau injoignable", error=str(e)[:100])
        verdict("✗", f"panneau injoignable sur le port {PANEL_PORT}")
        return "panneau"
    if r.status_code != 200:
        w.log("site_verif", verif="panneau", status=r.status_code,
              note="panneau repond mais statut anormal")
        verdict("⚠", f"panneau repond avec HTTP {r.status_code} (anormal)")
        return None
    try:
        st = requests.get(f"http://127.0.0.1:{PANEL_PORT}/api/state", timeout=5)
        protege = st.status_code in (401, 403)
    except requests.RequestException:
        protege = False
    w.log("site_verif", verif="panneau", bilan="ok", pin=protege)
    verdict("✓", "panneau vivant, UI servie" + (" (PIN actif)" if protege else ""))
    return None


def verif_dashboard():
    print("  - dashboard (dashboard_data.js)")
    age = _age_heures(_chemin("dashboard_data.js"))
    if age is None:
        w.log("site_verif", verif="dashboard", note="dashboard_data.js absent")
        verdict("✗", "dashboard_data.js absent : dashboard.py jamais lance ou casse")
        return "dashboard"
    if age > 1.0 / 6:   # regenere toutes les ~5 s : au-dela de 10 min, le process est mort
        w.log("site_verif", verif="dashboard", age_min=round(age * 60),
              note="dashboard fige : le process ne regenere plus")
        verdict("✗", f"dashboard fige depuis {round(age * 60)} min - relance dashboard.bat")
        return "dashboard"
    verdict("✓", f"dashboard frais (maj il y a {max(1, round(age * 3600))} s)")
    return None


def verif_bdd():
    print("  - base bot.db (lecture seule)")
    try:
        cnx = sqlite3.connect(_db_ro(), uri=True, timeout=3)
        n = cnx.execute("SELECT count(*) FROM sqlite_master").fetchone()[0]
        # colonnes critiques des proposals : les robots (panneau, ventes_auto)
        # les SELECT explicitement — une colonne absente casse _build_state
        cols = {r[1] for r in cnx.execute("PRAGMA table_info(proposals)").fetchall()}
        manquantes = [c for c in ("peu_fiable", "relist", "est") if c not in cols]
        # table vente_stop (pauses de vente du panneau) : lisible ? le drain
        # ventes_auto la recree si absente, mais une table illisible ferait
        # sauter les pauses en silence
        try:
            n_stop = cnx.execute("SELECT count(*) FROM vente_stop").fetchone()[0]
        except Exception:
            n_stop = -1
        # table rate_backoff (backoff 429 coordonne, wiki_api) : lisible ? si
        # absente chaque robot en recree une a sa prochaine requete, mais une
        # table corrompue ferait des replis locaux silencieux (plus de
        # coordination) — a signaler
        try:
            cnx.execute("SELECT pause_until, count FROM rate_backoff WHERE id=1").fetchone()
            backoff_ok = True
        except Exception:
            backoff_ok = False
        cnx.close()
    except Exception as e:
        w.log("site_verif", verif="bdd", note="bot.db illisible", error=str(e)[:100])
        verdict("✗", f"bot.db illisible ({str(e)[:60]}) - n'arrete pas les robots d'un "
                     f"Ctrl+C brutal avant d'avoir investigue")
        return "bdd"
    verdict("✓", f"bot.db lisible ({n} objets)")
    if n_stop >= 0:
        verdict("✓", f"vente_stop lisible ({n_stop} pause(s) de vente)"
                     + ("" if n_stop else " — aucune carte suspendue"))
    else:
        w.log("site_verif", verif="bdd", note="vente_stop absente ou illisible")
        verdict("⚠", "vente_stop absente/illisible — les pauses de vente du panneau "
                     "ne sont plus garanties ; recree-la en ouvrant le panneau (il fait _ensure)")
    if backoff_ok:
        verdict("✓", "rate_backoff lisible (backoff 429 partagé entre robots)")
    else:
        verdict("⚠", "rate_backoff absente/illisible — la coordination 429 retombe "
                     "en repli local (pas bloquant, les robots recréent la table)")
    if manquantes:
        w.log("site_verif", verif="bdd", note="colonne proposals manquante",
              colonnes=",".join(manquantes))
        verdict("✗", f"proposals sans colonne(s) {', '.join(manquantes)} — "
                     f"lance une fois : python -c \"import ventes_auto,sqlite3;"
                     f"d=sqlite3.connect('bot.db');ventes_auto.ensure_sales_tables(d)\"")
        return "bdd"
    return None


def verif_chaines():
    print("  - chaines (fraicheur des logs)")
    problemes = []
    ages = {}
    for fichier, max_h, bloquant in LOGS_CHAINES:
        age = _age_heures(_chemin(fichier))
        if age is None:
            continue   # log absent : robot jamais lance, pas une panne
        ages[fichier] = round(age, 2)
        if age > max_h:
            if bloquant:
                w.log("site_verif", verif="chaine", log=fichier, age_h=round(age, 1),
                      note=f"{fichier} muet depuis {round(age)} h : la chaine de maintenance est morte")
                verdict("✗", f"{fichier} muet depuis {round(age)} h : chaine refresh_cookie morte")
                problemes.append("chaine")
            else:
                verdict("⚠", f"{fichier} muet depuis {round(age)} h (robot jamais lance ou en pause ?)")
    manquants = [b for b in BATS_ESSENTIELS if not os.path.exists(_chemin(b))]
    if manquants:
        verdict("⚠", "scripts .bat absents : " + ", ".join(manquants))
    # watchdog anti-blocage (wiki_api.start_watchdog) : 1-2 kills = auto-reparation
    # normale ; >=3 en 24 h = le robot se bloque souvent (reseau/site a investiguer)
    wd = 0
    try:
        import json as _json
        from datetime import datetime as _dt, timezone as _tz
        seuil = time.time() - 24 * 3600
        with open(_chemin("log.jsonl"), encoding="utf-8") as f:
            for ligne in f:
                if "watchdog_kill" not in ligne:
                    continue
                try:
                    ts = _json.loads(ligne).get("ts", "")
                    dt = _dt.fromisoformat(ts.replace("Z", "+00:00"))
                    if dt.timestamp() >= seuil:
                        wd += 1
                except (ValueError, AttributeError):
                    wd += 1
    except OSError:
        pass
    if wd >= 3:
        verdict("⚠", f"{wd} redemarrages watchdog en 24 h : blocages recurrents, a investiguer")
        problemes.append("watchdog")
    elif wd:
        verdict("✓", f"watchdog actif ({wd} auto-redemarrage(s) en 24 h, systeme auto-repare)")
    if not problemes:
        verdict("✓", f"{len([f for f, _, _ in LOGS_CHAINES if _age_heures(_chemin(f)) is not None])} logs de "
                     f"chaines presents, refresh_cookie dans les temps")
    return problemes


def verif_blacklist():
    print("  - blacklist (protection anti-vente)")
    n_db = 0
    try:
        cnx = sqlite3.connect(_db_ro(), uri=True, timeout=3)
        n_db = cnx.execute("SELECT count(*) FROM blacklist").fetchone()[0]
        cnx.close()
    except Exception:
        pass   # la table n'existe pas encore : verif_bdd l'aura deja signale
    age = _age_heures(_chemin("blacklist.txt"))
    n_fichier = 0
    if age is not None:
        try:
            with open(_chemin("blacklist.txt"), encoding="utf-8-sig") as f:
                n_fichier = len([l for l in f.read().splitlines() if l.strip()])
        except OSError:
            pass
    w.log("site_verif", verif="blacklist", n_db=n_db, n_fichier=n_fichier)
    if n_db == 0 and n_fichier == 0:
        verdict("⚠", "blacklist vide : aucune carte protegee contre la re-vente")
        return None
    verdict("✓", f"protection active : {n_db} entree(s) durable(s) en base, "
                 f"{n_fichier} ligne(s) dans blacklist.txt")
    return None


def verif_recoit_cookie():
    print("  - écouteur cookie (userscript -> .env)")
    try:
        r = requests.get("http://127.0.0.1:8766/etat", timeout=3)
        r.raise_for_status()
        etat = r.json()
    except Exception:
        w.log("site_verif", verif="recoit_cookie", note="ecouteur 8766 absent")
        verdict("⚠", "écouteur cookie absent sur 127.0.0.1:8766 : le userscript ne peut "
                     "ni alerter ni rafraîchir .env (relance demarre_tout.py, ou négligeable "
                     "si tu n'utilises pas le userscript)")
        return None
    cap = [d for d, ts in etat.get("captcha", {}).items() if ts]
    ko = etat.get("session", {}).get("ko")
    w.log("site_verif", verif="recoit_cookie", captcha=cap, session_ko=bool(ko))
    if cap or ko:
        verdict("⚠", "captcha actif (" + ", ".join(cap) + (", session KO" if ko else "")
                     + ") : résous la vérification sur le site")
        return None
    verdict("✓", "écouteur cookie actif, ni captcha ni 401 en cours")
    return None


def verif_stats():
    print("  - stats_ever (cumuls du bot)")
    try:
        cnx = sqlite3.connect(_db_ro(), uri=True, timeout=3)
        row = cnx.execute("SELECT jour FROM stats_ever ORDER BY jour DESC LIMIT 1").fetchone()
        cnx.close()
    except Exception:
        w.log("site_verif", verif="stats", note="table stats_ever absente : lance stats_ever.py")
        verdict("⚠", "table stats_ever absente : lance python stats_ever.py une fois")
        return None
    if not row:
        verdict("⚠", "aucun snapshot stats_ever : lance python stats_ever.py")
        return None
    aujourdhui = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    hier = datetime.fromtimestamp(time.time() - 86400, timezone.utc).strftime("%Y-%m-%d")
    if row[0] not in (aujourdhui, hier):
        w.log("site_verif", verif="stats", dernier=row[0],
              note="snapshot stats_ever vieux de plus de 26 h : la chaine ne passe plus par stats_ever.py")
        verdict("⚠", f"dernier snapshot stats du {row[0]} : la chaine de maintenance doit relancer stats_ever.py")
        return None
    verdict("✓", f"snapshot du {row[0]} present")
    return None


# --- Orchestration -----------------------------------------------------------


def sequence_complete():
    """Toutes les verifs, en s'arretant des qu'elles n'apportent plus rien.
    Retourne (problemes, details) sans jamais interrompre le processus."""
    problemes, details = [], {}
    session = w.make_session()
    p, ms = verif_site_joignable(session)
    details["accueil_ms"] = ms
    if p:
        problemes.append(p)
    if p in ("site", "captcha"):
        return problemes, details          # site entier inaccessible : inutile d'insister
    p, _ = verif_session(session)
    if p:
        problemes.append(p)
    if p in ("session", "rate_limit"):
        p2 = verif_token()
        if p2:
            problemes.append(p2)
        print("  (verifs authentifiees suivantes sautees : inutiles sans session)")
        return problemes, details
    p = verif_token()
    if p:
        problemes.append(p)
    # Endpoints GET reellement utilises par la stack (lecture seule, jamais de POST) :
    # marketplace+my-collection+notifications (analyse_marche), marketplace/mine
    # (ventes_auto), trades (tresorie), friends (transferts), wikibidous (session).
    print("4. Endpoints du site utilises par les robots (lecture seule)")
    for nom, path, params, champ in (
            ("marketplace", "/api/marketplace", {"page": 1, "limit": 1}, "auctions"),
            ("marketplace/mine", "/api/marketplace/mine", None, "sellingCount"),
            ("notifications", "/api/notifications", None, None),
            ("my-collection", "/api/my-collection", {"page": 0, "limit": 1, "stats": 0}, "collection"),
            ("trades", "/api/trades", None, None),
            ("friends", "/api/friends", None, "friendships")):
        w.human_sleep(1.0, 2.5)
        p = verif_endpoint(session, nom, path, params, champ)
        if p:
            problemes.append(p)
    print("5. Horloge")
    verif_horloge(session)
    print("6. Composants locaux (panneau, dashboard, bot.db, chaines)")
    for verif_locale in (verif_panneau, verif_dashboard, verif_bdd, verif_chaines,
                         verif_recoit_cookie,
                         verif_blacklist, verif_stats):
        try:
            p = verif_locale()
        except Exception as e:
            print(f"  ⚠ erreur inattendue pendant {verif_locale.__name__} : {e}")
            w.log("http_error", verif="local", fonction=verif_locale.__name__, error=str(e)[:120])
            p = None
        if p:
            problemes.extend(p if isinstance(p, list) else [p])
    return problemes, details


def affiche_rapport(problemes, details, court=False):
    print()
    print("═" * 62)
    if not problemes:
        print("BILAN : tout sain - site, session, API, panneau, dashboard, bot.db, chaines.")
    else:
        print(f"BILAN : {len(problemes)} probleme(s) -> " + ", ".join(sorted(set(problemes))))
        for p in sorted(set(problemes)):
            print("  - " + p + " : " + CONSEILS.get(p, ""))
    w.log("site_verif", bilan="ok" if not problemes else "|".join(sorted(set(problemes))),
          **details)
    if not court:
        print()
        print("QUAND VERIFIER :")
        print("  - des que le panneau affiche des donnees perimees ou une bande rouge captcha")
        print("  - apres un 401 / une deconnexion visible sur le site")
        print("  - en continu : python verifie_site.py boucle 10   (toutes les 10 min, stop.txt respecte)")
        print("  - apres chaque redemarrage des robots (la session doit repartir sans 401)")


def verif_complete():
    problemes, details = sequence_complete()
    affiche_rapport(problemes, details)
    sys.exit(0 if not problemes else 1)


def verif_rapide():
    problemes, details = [], {}
    session = w.make_session()
    p, ms = verif_site_joignable(session)
    details["accueil_ms"] = ms
    if p:
        problemes.append(p)
        affiche_rapport(problemes, details)
        sys.exit(1)
    p, _ = verif_session(session)
    if p:
        problemes.append(p)
    p = verif_token()
    if p:
        problemes.append(p)
    affiche_rapport(problemes, details)
    sys.exit(0 if not problemes else 1)


def boucle(minutes):
    handle = w.instance_unique("verifie_site")
    if handle is None:
        print("verifie_site boucle tourne deja (verrou OS).")
        return
    # watchdog anti-blocage comme les robots (wiki_api.start_watchdog) : un
    # read SSL peut rester suspendu des heures. Chaque tour logge au moins
    # une fois (affiche_rapport ou l'except ci-dessous) -> calibrage doc
    # wiki_api : ~3x la periode de boucle, plancher 30 min (tour complet
    # pire cas ~4 min : 8 GET timeout 20 s + pauses humaines + locaux).
    w.start_watchdog(max(30, int(round(minutes * 3))))
    print(f"Surveillance du site toutes les {minutes} min (arret : stop.txt ou Ctrl+C)")
    while not w.check_stop():
        print()
        print("─" * 62)
        t0 = datetime.now().strftime("%H:%M:%S")
        try:
            if w.auth_ko_recent(120):
                w.recharge_env()   # refresh_cookie a peut-etre renouvele le .env entre deux tours
            problemes, details = sequence_complete()
            affiche_rapport(problemes, details, court=True)
        except Exception as e:
            print(f"[{t0}] erreur inattendue pendant la verification : {e}")
            w.log("http_error", verif="boucle", error=str(e)[:120])
        # sommeil par tranches : reagir a stop.txt en moins de 5 s
        fin = time.time() + minutes * 60
        while time.time() < fin and not w.check_stop():
            time.sleep(min(5.0, max(0.5, fin - time.time())))
    print("stop.txt detecte : surveillance arretee proprement.")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "rapide":
        verif_rapide()
    elif mode == "boucle":
        try:
            minutes = float(sys.argv[2]) if len(sys.argv) > 2 else 10.0
        except ValueError:
            minutes = 10.0
        boucle(max(1.0, minutes))
    else:
        verif_complete()
