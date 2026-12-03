@echo off
cd /d %USERPROFILE%\wikimasters-bot
taskkill /IM pythonw.exe /F >nul 2>&1
taskkill /IM python.exe /F >nul 2>&1
powershell -NoProfile -Command "$t=0; while($t -lt 20){ Start-Sleep -Seconds 2; $t+=2; $n=@(Get-Process pythonw,python -ErrorAction SilentlyContinue).Count; if($n -eq 0){break} }; if(Test-Path '%USERPROFILE%\wikimasters-bot\demarre.lock'){Remove-Item '%USERPROFILE%\wikimasters-bot\demarre.lock' -Force}; if(Test-Path '%USERPROFILE%\wikimasters-bot\stop.txt'){Remove-Item '%USERPROFILE%\wikimasters-bot\stop.txt' -Force}; Write-Host ('Attente reelle : '+$t+' s')"
start "" "C:\Users\utilisateur\AppData\Local\Programs\Python\Python313\pythonw.exe" demarre_tout.py
echo Relance effectuee.
