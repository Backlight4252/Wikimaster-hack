@echo off
cd /d C:\Users\utilisateur\wikimasters-bot
start "" cmd /c "timeout /t 2 >nul & start http://127.0.0.1:8765"
"C:\Users\utilisateur\AppData\Local\Programs\Python\Python313\pythonw.exe" panneau.py
