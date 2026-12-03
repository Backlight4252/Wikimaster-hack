"""Rafraichit le cookie WIKI_AUTH_TOKEN depuis le profil Firefox.
- Base cookies lue via l'API de sauvegarde SQLite (jamais de copie manuelle des
  fichiers actifs -wal/-shm, source d'incoherence, AUD-24) ;
- dossier temporaire unique (deux executions paralleles ne se marchent plus) ;
- ecriture .env ATOMIQUE : fichier temporaire + fsync + os.replace, puis
  relecture de verification ; un .env tronque ne peut plus exister ;
- le token n'est jamais affiche (seuls les NOMS des cookies sont imprimes)."""
import glob
import os
import sqlite3
import tempfile

rows, profil = [], ""
tmpdir = tempfile.mkdtemp(prefix="wiki_cookie_")
for src in sorted(glob.glob(os.path.expandvars(
        r"%APPDATA%\Mozilla\Firefox\Profiles\*\cookies.sqlite")),
        key=os.path.getmtime, reverse=True):
    tmp = os.path.join(tmpdir, "cookies.sqlite")
    try:
        src_db = sqlite3.connect("file:" + src.replace("\\", "/") + "?mode=ro", uri=True)
        dst = sqlite3.connect(tmp)
        src_db.backup(dst)
        dst.close()
        r = sqlite3.connect(tmp).execute(
            "SELECT name, value FROM moz_cookies "
            "WHERE host LIKE '%wiki-masters.com' AND name LIKE 'sb-%'").fetchall()
        sqlite3.connect(tmp).close()
    except Exception as e:
        print("  lecture impossible :", os.path.basename(os.path.dirname(src)), "-", str(e)[:80])
        continue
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

envp = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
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

tmp_env = envp + ".tmp"
with open(tmp_env, "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(out) + "\n")
    f.flush()
    os.fsync(f.fileno())
os.replace(tmp_env, envp)

relit = open(envp, encoding="utf-8").read()
if "WIKI_AUTH_TOKEN=" + token not in relit:
    raise SystemExit("ERREUR : .env relu differemment apres remplacement - verifie manuellement.")
print("WIKI_AUTH_TOKEN mis a jour | longueur =", len(token))
