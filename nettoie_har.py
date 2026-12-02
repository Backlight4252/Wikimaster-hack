import json, os, re, sys

JWT = re.compile(r"eyJ[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}")
URL_SECRET = re.compile(r"([?&](?:token|apikey|access_token|key|api_key|auth)=)[^&]+")
HEADERS_SENSIBLES = ("cookie", "auth", "token", "key", "session", "jwt")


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
    out_txt = os.path.splitext(out)[0] + ".txt"
    with open(out_txt, "w", encoding="utf-8") as f:
        json.dump(j, f, ensure_ascii=False)
    return n


if __name__ == "__main__":
    doss = os.path.dirname(os.path.abspath(__file__))
    dossiers = [doss]
    caps = os.path.join(doss, "captures")
    if os.path.isdir(caps):
        dossiers.append(caps)
    har = []
    for d in dossiers:
        har += [os.path.join(d, f) for f in os.listdir(d)
                if f.lower().endswith(".har") and not f.startswith("clean_")]
    if not har:
        print("Aucun .har trouve dans : " + doss + " (ni dans captures\\)")
        print("Mets tes fichiers .har dans " + caps + " puis relance : python nettoie_har.py")
        sys.exit(0)
    for h in har:
        try:
            k = nettoie(h)
            print("OK     " + os.path.basename(h) + " -> clean_" + os.path.basename(h)
                  + " (" + str(k) + " secrets remplaces)")
        except Exception as e:
            print("ERREUR " + h + " : " + str(e))
    print("")
    print("Verifie avec : Select-String -Path captures\\clean_*.txt -Pattern 'eyJ|LEAK' ")
    print("Si 0 resultat : tu peux envoyer UNIQUEMENT les fichiers clean_*.txt (copy txt du har nettoye)")
