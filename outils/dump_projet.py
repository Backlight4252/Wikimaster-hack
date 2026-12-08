"""Genere PROJET_DUMP.txt : tous les scripts + schema DB + cles de config.
Aucun secret : .env exclu (seuls les NOMS de variables sont listes)."""
import glob
import os
import sqlite3

DOSSIER = os.path.dirname(os.path.abspath(__file__))
os.chdir(DOSSIER)
OUT = "PROJET_DUMP.txt"

def est_script(nom):
    if not nom.endswith((".py", ".bat", ".txt")):
        return False
    if nom in (OUT, "dump_projet.py"):
        return False
    if ".bak" in nom or ".old" in nom or nom.startswith("patch_"):
        return False
    if nom in (".env",):
        return False
    return True

fichiers = sorted(n for n in os.listdir(DOSSIER) if est_script(n))
parties = []
parties.append("=== DUMP PROJET WIKIMASTERS-BOT ===")
parties.append("Contenu exact des scripts apres tous les patches. Aucun secret inclus.")

parties.append("")
parties.append("===== CONFIG : cles de .env (valeurs masquees) =====")
try:
    for ligne in open(".env", encoding="utf-8-sig"):
        ligne = ligne.strip()
        if ligne and not ligne.startswith("#") and "=" in ligne:
            cle = ligne.split("=", 1)[0].strip()
            parties.append(cle + "=<masque>")
except FileNotFoundError:
    parties.append("(pas de .env)")

parties.append("")
parties.append("===== SCHEMA bot.db =====")
try:
    db = sqlite3.connect("bot.db")
    for (sql,) in db.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND sql IS NOT NULL "
            "ORDER BY name"):
        parties.append(sql + ";")
    parties.append("")
    parties.append("--- lignes par table ---")
    for (nom,) in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
        n = db.execute("SELECT COUNT(*) FROM " + nom).fetchone()[0]
        parties.append(nom + " : " + str(n))
    db.close()
except Exception as e:
    parties.append("erreur sqlite : " + repr(e))

for nom in fichiers:
    try:
        contenu = open(nom, encoding="utf-8-sig", errors="replace").read()
    except OSError as e:
        contenu = "(illisible : " + repr(e) + ")"
    parties.append("")
    parties.append("===== FICHIER : " + nom + " =====")
    parties.append(contenu)

texte = "\n".join(parties)
with open(OUT, "w", encoding="utf-8") as f:
    f.write(texte)
print("ecrit :", OUT, "|", len(fichiers), "scripts |", texte.count("\n"), "lignes")
print("inclus :", ", ".join(fichiers))
