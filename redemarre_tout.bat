@echo off
cd /d %USERPROFILE%\wikimasters-bot
python arrete_tout.py
powershell -NoProfile -Command "$t=0; while($t -lt 20){ Start-Sleep -Seconds 2; $t+=2; $n=@(Get-Process pythonw -ErrorAction SilentlyContinue).Count; if($n -le 1){break} }; if(Test-Path '%USERPROFILE%\wikimasters-bot\demarre.lock'){Remove-Item '%USERPROFILE%\wikimasters-bot\demarre.lock' -Force}; Write-Host ('Attente reelle : '+$t+' s')"
start "" "C:\Users\utilisateur\AppData\Local\Programs\Python\Python313\pythonw.exe" demarre_tout.py
echo Relance effectuee.
