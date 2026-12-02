import glob, os, shutil, sqlite3, tempfile

rows, profil = [], ""
for src in sorted(glob.glob(os.path.expandvars(r"%APPDATA%\Mozilla\Firefox\Profiles\*\cookies.sqlite")),
                  key=os.path.getmtime, reverse=True):
    tmp = os.path.join(tempfile.gettempdir(), "wiki_cookies.sqlite")
    for ext in ("", "-wal", "-shm"):
        if os.path.exists(src + ext):
            try: shutil.copyfile(src + ext, tmp + ext)
            except Exception: pass
    db = sqlite3.connect(tmp)
    r = db.execute("SELECT name, value FROM moz_cookies WHERE host LIKE '%wiki-masters.com' AND name LIKE 'sb-%'").fetchall()
    db.close()
    for ext in ("", "-wal", "-shm"):
        if os.path.exists(tmp + ext): os.remove(tmp + ext)
    if r:
        rows, profil = r, os.path.basename(os.path.dirname(src))
        break

names = sorted(n for n, v in rows)
print("profil utilise :", profil or "AUCUN")
print("cookies trouves :", names if names else "AUCUN (connecte-toi au site dans Firefox puis relance)")
if not rows:
    raise SystemExit("stop")

parts = dict(rows)
token = parts.get("sb-cyrxjeppjqsxxjayfrur-auth-token.0", "") + parts.get("sb-cyrxjeppjqsxxjayfrur-auth-token.1", "")
if len(token) < 200:
    token = parts.get("sb-cyrxjeppjqsxxjayfrur-auth-token", "")
if len(token) < 200:
    raise SystemExit("token pas assez long (" + str(len(token)) + ") : colle-moi la liste des cookies affichee ci-dessus (les NOMS uniquement).")

envp = ".env"
lines = open(envp, encoding="utf-8").read().splitlines()
out, done = [], False
for line in lines:
    if line.strip().startswith("WIKI_AUTH_TOKEN"):
        out.append("WIKI_AUTH_TOKEN=" + token)
        done = True
    else:
        out.append(line)
if not done:
    out.append("WIKI_AUTH_TOKEN=" + token)
open(envp, "w", encoding="utf-8", newline="\n").write("\n".join(out) + "\n")
print("WIKI_AUTH_TOKEN mis a jour | longueur =", len(token))
