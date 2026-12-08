"""Écouteur local qui reçoit le cookie frais du navigateur (userscript Tampermonkey)
et met à jour .env — l'équivalent piloté de refresh_cookie.py, sans manipulation manuelle.

- GET  /etat   : {"captcha": {"packs": ts|null, "vente": ts|null},
                  "session": {"ko": bool, "depuis": ts|null}, "now": iso}
  Parsé de log.jsonl avec les MÊMES règles que panneau._human_state
  (domaines indépendants, banderole effacée par l'événement de reprise lié) :
  garder les deux listes synchronisées en cas de changement.
- POST /cookie : body {"cookies": [{"name": "...", "value": "..."}, ...]}
  → concaténation identique à refresh_cookie.py (.0 + .1, ou cookie entier)
  → VALIDATION par un vrai GET /api/wikibidous avant toute écriture
  → écriture .env ATOMIQUE (temp + fsync + os.replace, comme refresh_cookie.py).
- POST /xhr : body {"entrees": [{ts, url, st, req, rep}, ...]}
  → POST capturés par le userscript v2.5 (wrapper fetch/XHR sur le site) ;
    append dans xhr_captures.jsonl (plafonné à 2 Mo, queue écrêtée) — sert à
    étudier le flux captcha/paquet du site. Aucun header capturé, cookie jamais
    transmis ici (le userscript n'en a pas le droit).

Sécurité :
- bind 127.0.0.1 uniquement (jamais accessible du réseau) ;
- CORS limité à l'origine du site (le userscript tourne sur www.wiki-masters.com) ;
- un cookie refusé par le site n'est JAMAIS écrit dans .env ;
- aucun token n'est loggé (longueurs uniquement).

Ce service n'automatise AUCUNE vérification humaine : il ne fait que relayer un
cookie que l'utilisateur a déjà un session valide pour fournir.
"""
import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote

import requests

import wiki_api as w

PORT = 8766
ORIGINE_OK = "https://www.wiki-masters.com"
LOG_JSONL = os.path.join(w.BASE_DIR, "log.jsonl")
ENV_FILE = os.path.join(w.BASE_DIR, ".env")
XHR_FILE = os.path.join(w.BASE_DIR, "xhr_captures.jsonl")
XHR_MAX_OCTETS = 2 * 1024 * 1024
XHR_TRONQUE = 800          # par champ req/rep (capturé tronqué côté userscript aussi)
XHR_ENTREES_MAX = 40       # écrêtage par POST reçu

# Mêmes ensembles que panneau._human_state (déclaration 07/12/2026) — SYNCHRONISER
CAPTCHA_DOMAINES = {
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
# session considérée KO si l'un de ces événements est plus récent qu'une reprise
SESSION_CAP = {"session_failed", "sniper_session_ko", "session_expired"}
SESSION_REC = {"session_ok", "session_recree", "post_done"}

# événements exposés par GET /logs (vue "nuit" : captcha, session, cookies)
EVENTS_LOGS = {
    "pack_human_check", "drain_stopped_human_check", "pack_opened",
    "card_pulled", "pack_none_available", "pack_open_uncertain",
    "listing_pause", "human_check_requis", "human_verification_required",
    "drain_stopped_human_check_vente", "captcha_resolu",
    "session_failed", "sniper_session_ko", "session_ok", "session_recree",
    "post_done", "cookie_from_navigateur", "cookie_refuse", "watchdog_kill",
}


def logs(heures=12, limite=400):
    """Événements filtrés des dernières `heures`, du plus récent au plus ancien.
    Aucun secret dans log.jsonl (jamais de token loggé), CORS limité au site."""
    from datetime import datetime as _dt, timezone as _tz
    try:
        with open(LOG_JSONL, encoding="utf-8", errors="replace") as f:
            lignes = f.readlines()[-3000:]
    except OSError:
        return []
    seuil = time.time() - heures * 3600
    out = []
    for ligne in reversed(lignes):
        try:
            e = json.loads(ligne)
            t = _dt.fromisoformat(str(e.get("ts", ""))).timestamp()
        except (ValueError, TypeError):
            continue
        if t < seuil:
            break   # log chronologique : plus rien de récent ensuite
        if str(e.get("event", "")) in EVENTS_LOGS:
            out.append({"ts": e.get("ts"), "event": e.get("event"),
                        "detail": str(e.get("note") or e.get("detail")
                                     or e.get("card") or "")[:120]})
            if len(out) >= limite:
                break
    return out


def _evenements_recents(n=200):
    """Derniers événements de log.jsonl, du plus récent au plus ancien."""
    try:
        with open(LOG_JSONL, encoding="utf-8", errors="replace") as f:
            lignes = f.readlines()[-n:]
    except OSError:
        return []
    out = []
    for ligne in reversed(lignes):
        try:
            out.append(json.loads(ligne))
        except ValueError:
            continue
    return out


def etat():
    parsed = _evenements_recents()
    captcha = {}
    for domaine, regles in CAPTCHA_DOMAINES.items():
        idx_cap = idx_rec = None
        for i, e in enumerate(parsed[:120]):
            event = str(e.get("event", ""))
            if idx_cap is None and event in regles["cap"]:
                idx_cap = i
            if idx_rec is None and event in regles["rec"]:
                idx_rec = i
            if idx_cap is not None and idx_rec is not None:
                break
        captcha[domaine] = (parsed[idx_cap].get("ts")
                            if idx_cap is not None and (idx_rec is None or idx_cap < idx_rec)
                            else None)
    idx_cap = idx_rec = None
    for i, e in enumerate(parsed[:120]):
        event = str(e.get("event", ""))
        if idx_cap is None and event in SESSION_CAP:
            idx_cap = i
        if idx_rec is None and event in SESSION_REC:
            idx_rec = i
        if idx_cap is not None and idx_rec is not None:
            break
    session = {"ko": idx_cap is not None and (idx_rec is None or idx_cap < idx_rec),
               "depuis": parsed[idx_cap].get("ts") if idx_cap is not None else None}
    return {"captcha": captcha, "session": session,
            "now": w.now_iso()}


def _token_actuel():
    try:
        for line in open(ENV_FILE, encoding="utf-8"):
            if line.strip().startswith("WIKI_AUTH_TOKEN="):
                return line.strip().split("=", 1)[1]
    except OSError:
        pass
    return ""


def _ecrire_env(token):
    """Écriture .env atomique (même logique que refresh_cookie.py)."""
    lines = open(ENV_FILE, encoding="utf-8").read().splitlines()
    out, done = [], False
    for line in lines:
        if line.strip().startswith("WIKI_AUTH_TOKEN"):
            out.append("WIKI_AUTH_TOKEN=" + token)
            done = True
        else:
            out.append(line)
    if not done:
        out.append("WIKI_AUTH_TOKEN=" + token)
    tmp = ENV_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, ENV_FILE)
    if "WIKI_AUTH_TOKEN=" + token not in open(ENV_FILE, encoding="utf-8").read():
        raise RuntimeError(".env relu differemment apres remplacement")


def _valide(token):
    """Vrai test réseau : le site accepte-t-il ce cookie ? (aucune écriture sinon)"""
    try:
        r = requests.get(
            w.BASE_URL + "/api/wikibidous",
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                              "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
                "Accept": "application/json",
                "Origin": w.BASE_URL,
                "Referer": w.BASE_URL + "/",
                "Authorization": "Bearer " + w.extract_access_token(token),
            },
            cookies={w.COOKIE_NAME: token},
            timeout=20)
        return r.status_code == 200
    except requests.RequestException:
        return False


def ecrire_xhr(entrees):
    """Append les POST capturés par le userscript dans xhr_captures.jsonl.
    Retourne le nombre d'entrées écrites ; ne lève jamais (le capture est
    accessoire : la réception de cookie ne doit pas dépendre de lui)."""
    from datetime import datetime as _dt, timezone as _tz
    if not isinstance(entrees, list):
        return 0
    lignes = []
    for e in entrees[:XHR_ENTREES_MAX]:
        if not isinstance(e, dict):
            continue
        try:
            lignes.append(json.dumps({
                "ts": _dt.now(_tz.utc).isoformat(),
                "t_client": str(e.get("ts", ""))[:40],
                "url": str(e.get("url", ""))[:300],
                "st": e.get("st"),
                "req": str(e.get("req", ""))[:XHR_TRONQUE],
                "rep": str(e.get("rep", ""))[:XHR_TRONQUE],
            }, ensure_ascii=False))
        except (TypeError, ValueError):
            continue
    if not lignes:
        return 0
    try:
        if os.path.exists(XHR_FILE) and os.path.getsize(XHR_FILE) > XHR_MAX_OCTETS:
            with open(XHR_FILE, encoding="utf-8", errors="replace") as f:
                vieux = f.readlines()[-2000:]
            tmp = XHR_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.writelines(vieux)
            os.replace(tmp, XHR_FILE)
        with open(XHR_FILE, "a", encoding="utf-8") as f:
            f.write("\n".join(lignes) + "\n")
    except OSError:
        return 0
    return len(lignes)


def _assembler_token(cookies):
    """Même règle de concaténation que refresh_cookie.py."""
    parts = {str(c.get("name", "")): str(c.get("value", ""))
             for c in cookies if str(c.get("name", "")).startswith("sb-")}
    if not parts:
        return None
    token = (parts.get(w.COOKIE_NAME + ".0", "")
             + parts.get(w.COOKIE_NAME + ".1", ""))
    if len(token) < 200:
        token = parts.get(w.COOKIE_NAME, "")
    return token or None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass   # pas de log console : pythonw n'a pas de stderr, et w.log suffit

    def _cors(self):
        if self.headers.get("Origin") == ORIGINE_OK:
            self.send_header("Access-Control-Allow-Origin", ORIGINE_OK)
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Max-Age", "600")

    def _repondre(self, code, obj):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self._cors()
        self.end_headers()

    def do_GET(self):
        if self.path == "/etat":
            self._repondre(200, etat())
        elif self.path.startswith("/logs"):
            heures = 12
            try:
                q = dict(p.split("=", 1) for p in self.path.split("?", 1)[1].split("&")
                         if "=" in p)
                heures = max(1, min(48, int(q.get("heures", 12))))
            except (IndexError, ValueError):
                pass
            self._repondre(200, logs(heures=heures))
        else:
            self._repondre(404, {"ok": False, "erreur": "path inconnu"})

    def do_POST(self):
        if self.path == "/xhr":
            try:
                taille = int(self.headers.get("Content-Length", "0"))
                if taille <= 0 or taille > 65536:
                    self._repondre(400, {"ok": False, "erreur": "corps absent ou trop gros"})
                    return
                data = json.loads(self.rfile.read(taille).decode("utf-8"))
            except (ValueError, json.JSONDecodeError):
                self._repondre(400, {"ok": False, "erreur": "JSON invalide"})
                return
            n = ecrire_xhr(data.get("entrees"))
            w.log("xhr_captures", n=n,
                  note="POST capturés reçus du userscript (traçabilité)")
            self._repondre(200, {"ok": True, "notees": n})
            return
        if self.path != "/cookie":
            self._repondre(404, {"ok": False, "erreur": "path inconnu"})
            return
        try:
            taille = int(self.headers.get("Content-Length", "0"))
            if taille <= 0 or taille > 65536:
                self._repondre(400, {"ok": False, "erreur": "corps absent ou trop gros"})
                return
            data = json.loads(self.rfile.read(taille).decode("utf-8"))
        except (ValueError, json.JSONDecodeError):
            self._repondre(400, {"ok": False, "erreur": "JSON invalide"})
            return
        token = _assembler_token(data.get("cookies") or [])
        if not token or len(token) < 200:
            self._repondre(400, {"ok": False, "erreur": "token pas assez long ou absent"})
            return
        if token == _token_actuel():
            self._repondre(200, {"ok": True, "note": "deja_a_jour"})
            return
        # le site peut encoder différemment selon la source : on essaie la valeur
        # brute puis sa version décodée, et seule une version VALIDÉE est écrite
        for candidat in dict.fromkeys([token, unquote(token)]):
            if _valide(candidat):
                try:
                    _ecrire_env(candidat)
                except RuntimeError as e:
                    self._repondre(500, {"ok": False, "erreur": str(e)})
                    return
                w.log("cookie_from_navigateur", longueur=len(candidat),
                      note="cookie recu du navigateur (userscript), valide par le site, .env mis a jour")
                self._repondre(200, {"ok": True, "note": "env_mis_a_jour"})
                return
        w.log("cookie_refuse", longueur=len(token),
              note="cookie du navigateur rejete par le site : .env inchange")
        self._repondre(400, {"ok": False, "erreur": "cookie refuse par le site (401/403 ?)"})


def main():
    lock = w.instance_unique("recoit_cookie")
    if lock is None:
        print("recoit_cookie deja en marche : cette instance s arrete")
        return
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"=== Écouteur cookie : http://127.0.0.1:{PORT} (local uniquement) ===")
    srv.serve_forever()


if __name__ == "__main__":
    main()
