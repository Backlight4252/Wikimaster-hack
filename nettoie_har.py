import json, os, re, sys

JWT = re.compile(r"eyJ[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}")
URL_SECRET = re.compile(r"([?&](?:token|apikey|access_token|key|api_key|auth)=)[^&]+")
HEADERS_SENSIBLES = ("cookie", "auth", "token", "key", "session", "jwt")
# cookies de session (texte console : « sb-xxx-auth-token.0=valeur »)
COOKIE_SB = re.compile(r"(sb-[A-Za-z0-9_\-]+(?:\.\d)?=)[^;\"'\s\\]{20,}")


def scrub_texte(texte):
    """Scrub d'un export console TEXTE : cookies sb-*, JWT (eyJ...), paramètres
    d'URL sensibles -> X. Retourne (texte_nettoye, nb_remplacements).
    Les fins de ligne ne sont PAS touchées ici (le CLEAN passe en LF à part)."""
    n = 0
    texte, k = COOKIE_SB.subn(r"\1X", texte)
    n += k
    texte, k = JWT.subn("X", texte)
    n += k
    texte, k = URL_SECRET.subn(r"\1X", texte)
    n += k
    return texte, n


def nettoie_texte(chemin, dest=None):
    """Nettoie un export console Firefox (.log) : scrub secrets + CRLF -> LF
    (convention CLEAN du 08/12/2026). Le fichier source n'est jamais modifié."""
    with open(chemin, encoding="utf-8-sig") as f:
        texte = f.read()
    texte, n = scrub_texte(texte)
    texte = texte.replace("\r\n", "\n")
    if dest is None:
        dest = os.path.join(os.path.dirname(os.path.abspath(chemin)),
                            "clean_" + os.path.basename(chemin))
    with open(dest, "w", encoding="utf-8", newline="\n") as f:
        f.write(texte)
    return n


def _nettoie_partie(part):
    n = 0
    for h in part.get("headers", []):
        nom = h.get("name", "").lower()
        if nom in ("cookie", "authorization", "set-cookie") or any(s in nom for s in HEADERS_SENSIBLES):
            h["value"] = "X"
            n += 1
    if part.get("cookies"):
        n += len(part["cookies"])
        part["cookies"] = []
    return n


def nettoie(har_path):
    with open(har_path, encoding="utf-8-sig") as f:
        j = json.load(f)
    n = 0
    for e in j.get("log", {}).get("entries", []):
        for side in ("request", "response"):
            part = e.get(side) or {}
            n += _nettoie_partie(part)
        req = e.get("request") or {}
        url = req.get("url", "")
        new_url, k = URL_SECRET.subn(r"\1X", url)
        if k:
            req["url"] = new_url
            n += k
        for bloc in (req.get("postData") or {},
                     (e.get("response", {}).get("content") or {})):
            body = bloc.get("text") or ""
            if len(body) < 200000:
                body2, k2 = JWT.subn("X", body)
                if k2:
                    bloc["text"] = body2
                    n += k2
    out = os.path.join(os.path.dirname(os.path.abspath(har_path)), "clean_" + os.path.basename(har_path))
    with open(out, "w", encoding="utf-8") as f:
        json.dump(j, f, ensure_ascii=False)
    return n


if __name__ == "__main__":
    doss = os.path.dirname(os.path.abspath(__file__))
    # chemins passés à la main, sinon scan du dossier : .har + console-export-*.log
    fichiers = sys.argv[1:] or (
        [os.path.join(doss, f) for f in os.listdir(doss)
         if f.lower().endswith(".har") and not f.startswith("clean_")]
        + [os.path.join(doss, f) for f in os.listdir(doss)
           if f.lower().endswith(".log") and not f.startswith("clean_")
           and f.startswith("console-export-")])
    if not fichiers:
        print("Aucun .har (ni console-export-*.log) trouve dans : " + doss)
        print("Mets tes fichiers ici, ou passe le chemin : python nettoie_har.py <fichier>")
        sys.exit(0)
    for h in fichiers:
        try:
            k = (nettoie(h) if h.lower().endswith(".har") else nettoie_texte(h))
            nom = os.path.basename(h)
            print("OK     " + nom + " -> clean_" + nom + " (" + str(k) + " secrets remplaces)")
        except Exception as e:
            print("ERREUR " + h + " : " + str(e))
    print("")
    print("Verifie avec : Select-String -Path clean_* -Pattern 'eyJ|LEAK' ")
    print("Si 0 resultat : tu peux envoyer UNIQUEMENT les fichiers clean_*")
