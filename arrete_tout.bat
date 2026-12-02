@echo off
cd /d %USERPROFILE%\wikimasters-bot
python arrete_tout.py
echo Arret demande : tout sera ferme d'ici 60 secondes.
timeout /t 8
