@echo off
cd /d %USERPROFILE%\wikimasters-bot
python arrete_tout.py
echo Redemarrage : arret en cours (60 s), puis relance...
timeout /t 70 /nobreak
start "" "C:\Users\utilisateur\AppData\Local\Programs\Python\Python313\pythonw.exe" demarre_tout.py
echo Relance effectuee.
timeout /t 5
