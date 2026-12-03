@echo off
cd /d %USERPROFILE%\wikimasters-bot
start "" "C:\Users\utilisateur\AppData\Local\Programs\Python\Python313\pythonw.exe" dashboard.py
timeout /t 2 /nobreak >nul
start "" "%USERPROFILE%\wikimasters-bot\dashboard.html"
