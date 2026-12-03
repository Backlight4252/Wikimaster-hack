@echo off
cd /d %USERPROFILE%\wikimasters-bot
python arrete_dashboard.py
timeout /t 3
