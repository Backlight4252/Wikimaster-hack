# -*- coding: utf-8 -*-
"""Test de chaîne « userscript → écouteur cookie » en ISOLATION TOTALE.

- COPIE de recoit_cookie.py + wiki_api.py dans un répertoire temporaire :
  le .env, log.jsonl et les locks du test vivent dans ce temporaire ;
  le VRAI .env n'est ni lu ni modifié (aucune valeur affichée) ;
- serveur lancé sur 127.0.0.1:8767 (JAMAIS 8766) via ThreadingHTTPServer ;
- `_valide` remplacé par un stub (True/False) : AUCUN appel réseau au site ;
- le dernier scénario rejoue le payload EXACT capturé par le harnais Node
  de l'userscript (outils/_payload_fix_tmp.json) = preuve de compatibilité
  userscript v2.7 ↔ écouteur tel qu'en production.

Usage : python outils/test_chaine_cookie.py   (aucun argument, aucun réseau)
"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import threading
import urllib.request
from http.server import ThreadingHTTPServer

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT_TEST = 8767            # la prod écoute 8766 : on ne la touche jamais
ORIGINE = "https://www.wiki-masters.com"

echecs = []


def check(ok, msg):
    print(("  ✓ " if ok else "  ✗ ") + msg)
    if not ok:
        echecs.append(msg)


def fabrique_token(prefixe):
    """Token factice au format réel du site : base64-<base64url(JSON session)>. """
    import base64
    session = {
        "access_token": prefixe + "." + base64.urlsafe_b64encode(b"payload-test").decode().rstrip("="),
        "refresh_token": "rt-" + prefixe,
        "token_type": "bearer",
        "user": {"id": "00000000-0000-4000-8000-000000000000"},
    }
    valeur = "base64-" + base64.urlsafe_b64encode(
        json.dumps(session).encode()).decode().rstrip("=")
    assert len(valeur) >= 200
    return valeur


def en_morceaux(valeur):
    """Découpe façon Supabase : cookie principal chunké en .0 + .1."""
    coupe = len(valeur) // 2
    return [{"name": "sb-cyrxjeppjqsxxjayfrur-auth-token.0", "value": valeur[:coupe]},
            {"name": "sb-cyrxjeppjqsxxjayfrur-auth-token.1", "value": valeur[coupe:]}]


def post_cookie(cookies, port=PORT_TEST):
    req = urllib.request.Request(
        "http://127.0.0.1:%d/cookie" % port,
        data=json.dumps({"cookies": cookies}).encode("utf-8"),
        headers={"Content-Type": "application/json", "Origin": ORIGINE})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def dernier_event(log_jsonl):
    try:
        with open(log_jsonl, encoding="utf-8") as f:
            lignes = [l for l in f.read().splitlines() if l.strip()]
        return json.loads(lignes[-1]) if lignes else None
    except (OSError, ValueError):
        return None


def token_du_env(chemin_env):
    with open(chemin_env, encoding="utf-8") as f:
        for ligne in f:
            if ligne.strip().startswith("WIKI_AUTH_TOKEN="):
                return ligne.strip().split("=", 1)[1]
    return None


def main():
    temp = tempfile.mkdtemp(prefix="wiki_chaine_cookie_")
    print("isolation : répertoire de test = " + temp)
    shutil.copy(os.path.join(RACINE, "recoit_cookie.py"), temp)
    shutil.copy(os.path.join(RACINE, "wiki_api.py"), temp)
    env_test = os.path.join(temp, ".env")
    log_test = os.path.join(temp, "log.jsonl")

    # .env de TEST : token T1 (factice), jamais la production
    t1 = fabrique_token("T1")
    with open(env_test, "w", encoding="utf-8") as f:
        f.write("WIKI_AUTH_TOKEN=" + t1 + "\n")

    sys.path.insert(0, temp)          # la copie importe SA copie de wiki_api
    spec = importlib.util.spec_from_file_location(
        "recoit_cookie_copie_test", os.path.join(temp, "recoit_cookie.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    srv = ThreadingHTTPServer(("127.0.0.1", PORT_TEST), mod.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    check(srv.server_address[1] == PORT_TEST, "le serveur de test écoute sur %d (jamais 8766)" % PORT_TEST)

    t2 = fabrique_token("T2")
    t3 = fabrique_token("T3")

    # C1 — write path : cookie neuf, validation OK → .env de test mis à jour
    print("\nC1 — cookie neuf accepté → écriture .env de test")
    mod._valide = lambda token: True          # stub : aucun appel réseau
    st, rep = post_cookie(en_morceaux(t2))
    check(st == 200 and rep.get("note") == "env_mis_a_jour",
          "POST /cookie → 200 %s" % rep)
    check(token_du_env(env_test) == t2, ".env de test = nouveau token (concat .0+.1)")
    ev = dernier_event(log_test)
    check(ev is not None and ev.get("event") == "cookie_from_navigateur"
          and ev.get("longueur") == len(t2),
          "event logué : cookie_from_navigateur longueur=%s" % (ev or {}).get("longueur"))

    # C2 — déjà à jour : SILENCIEUX (aucun event), .env inchangé
    print("\nC2 — même token reposté → deja_a_jour silencieux")
    avant = os.path.getsize(log_test) if os.path.exists(log_test) else 0
    st, rep = post_cookie(en_morceaux(t2))
    apres = os.path.getsize(log_test) if os.path.exists(log_test) else 0
    check(st == 200 and rep.get("note") == "deja_a_jour", "POST /cookie → 200 %s" % rep)
    check(avant == apres, "aucun event logué (silencieux, comme en prod)")

    # C3 — refus : le site rejette → JAMAIS écrit
    print("\nC3 — cookie refusé par la validation → .env inchangé")
    mod._valide = lambda token: False         # stub : le site dirait 401
    st, rep = post_cookie(en_morceaux(t3))
    check(st == 400 and "refuse" in rep.get("erreur", ""), "POST /cookie → 400 %s" % rep)
    check(token_du_env(env_test) == t2, ".env de test INCHANGÉ après un refus")
    ev = dernier_event(log_test)
    check(ev is not None and ev.get("event") == "cookie_refuse",
          "event logué : cookie_refuse")

    # C4 — compatibilité userscript : payload EXACT capturé par le harnais Node
    print("\nC4 — payload EXACT de l'userscript v2.7 (harnais Node) → écouteur")
    fixture = os.path.join(RACINE, "outils", "_payload_fix_tmp.json")
    if not os.path.exists(fixture):
        # la fixture est (re)générée par le harnais de régression de l'userscript
        import subprocess
        try:
            subprocess.run(["node", os.path.join("outils", "test_userscript.js"),
                            os.path.join("docs", "wikimasters_garde_session.user.js")],
                           cwd=RACINE, check=True, capture_output=True, timeout=60)
        except (OSError, subprocess.CalledProcessError) as e:
            print("  (fixture absente et harnais Node indisponible : C4 ignoré — %s)" % e)
    check(os.path.exists(fixture), "fixture du harnais Node présente")
    if os.path.exists(fixture):
        with open(fixture, encoding="utf-8") as f:
            payload_userscript = f.read()
        req = urllib.request.Request(
            "http://127.0.0.1:%d/cookie" % PORT_TEST,
            data=payload_userscript.encode("utf-8"),
            headers={"Content-Type": "application/json", "Origin": ORIGINE})
        mod._valide = lambda token: True
        with urllib.request.urlopen(req, timeout=10) as r:
            st, rep = r.status, json.loads(r.read().decode("utf-8"))
        data = json.loads(payload_userscript)
        assemble = "".join(c["value"] for c in data["cookies"]
                           if c["name"].endswith(".0") or c["name"].endswith(".1"))
        check(st == 200 and rep.get("note") == "env_mis_a_jour",
              "payload userscript accepté tel quel → 200 %s" % rep)
        check(token_du_env(env_test) == assemble,
              ".env de test = concat exact des morceaux envoyés par l'userscript")

    srv.shutdown()
    srv.server_close()

    # Contrôle croisé : l'écouteur de PRODUCTION n'a jamais été touché
    print("\nContrôle croisé — écouteur de production (GET /etat, lecture seule)")
    try:
        with urllib.request.urlopen("http://127.0.0.1:8766/etat", timeout=5) as r:
            etat_prod = json.loads(r.read().decode("utf-8"))
        check(r.status == 200 and "captcha" in etat_prod,
              "production : GET /etat sur 8766 répond toujours (aucun POST envoyé)")
    except Exception as e:
        check(False, "écouteur de production injoignable : %s" % e)

    print("\n=== %s ===" % ("TOUS LES CHECKS PASSENT" if not echecs
                            else str(len(echecs)) + " ÉCHEC(S)"))
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
