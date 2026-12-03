# Artefacts de la SESSION_01 — blocs d'installation PowerShell livrés (verbatim)

Reproduits ici pour conservation historique. Chaque bloc a été exécuté tel quel par l'utilisateur sur sa machine ; les compteurs attendus ont tous été confirmés par lui.

## Bloc 1 — Lot prix/estimations (`f93bea8`) : installé, compteurs conformes

```powershell
cd $HOME\wikimasters-bot
Copy-Item wiki_api.py wiki_api.py.bak_prix -Force
Copy-Item ventes_auto.py ventes_auto.py.bak_prix -Force
Copy-Item analyse_marche.py analyse_marche.py.bak_prix -Force
Invoke-WebRequest -Uri "https://codeload.github.com/Backlight4252/Wikimaster-hack/zip/refs/heads/vibe/import-scripts-f63679" -OutFile br.zip
Expand-Archive br.zip -DestinationPath br_tmp -Force
Copy-Item "br_tmp\Wikimaster-hack-vibe-import-scripts-f63679\wiki_api.py" wiki_api.py -Force
Copy-Item "br_tmp\Wikimaster-hack-vibe-import-scripts-f63679\ventes_auto.py" ventes_auto.py -Force
Copy-Item "br_tmp\Wikimaster-hack-vibe-import-scripts-f63679\analyse_marche.py" analyse_marche.py -Force
Remove-Item br.zip ; Remove-Item -Recurse -Force br_tmp
python -m py_compile wiki_api.py ventes_auto.py analyse_marche.py
if ($?) { .\redemarre_tout.bat } else { Copy-Item wiki_api.py.bak_prix wiki_api.py -Force ; Copy-Item ventes_auto.py.bak_prix ventes_auto.py -Force ; Copy-Item analyse_marche.py.bak_prix analyse_marche.py -Force ; Write-Host "RESTAURE" }
```

Vérifications attendues (confirmées 2/2/1/1/2/1/1) :
```powershell
(Select-String -Path wiki_api.py -SimpleMatch -Pattern "rarity_code").Count            # 2 (à l'époque du commit f93bea8)
(Select-String -Path wiki_api.py -SimpleMatch -Pattern "ASK_DISCOUNT = 0.85").Count    # 1
(Select-String -Path ventes_auto.py -SimpleMatch -Pattern "percentile 25").Count       # 1
(Select-String -Path ventes_auto.py -SimpleMatch -Pattern "plancher absolu par rarete").Count  # 1
(Select-String -Path ventes_auto.py -SimpleMatch -Pattern "mots_bl").Count             # 2
(Select-String -Path analyse_marche.py -SimpleMatch -Pattern "rarity_code(rarity)").Count      # 1
(Select-String -Path ventes_auto.py -SimpleMatch -Pattern "blacklistee depuis son acceptation").Count  # 1
```

## Bloc 2 — Complément normalisation rareté à l'entrée (`3c60099`) : installé, compteurs conformes

Identique au Bloc 1 avec sauvegardes `.bak_prix2`. Vérifications (confirmées 3/1/1/2) :
```powershell
(Select-String -Path wiki_api.py -SimpleMatch -Pattern "rarity_code").Count               # 3 (2 -> 3 après 3c60099)
(Select-String -Path wiki_api.py -SimpleMatch -Pattern "Normalisation d'entree").Count    # 1
(Select-String -Path ventes_auto.py -SimpleMatch -Pattern "rarete normalisee").Count      # 1
(Select-String -Path analyse_marche.py -SimpleMatch -Pattern "rarity_code(a.get").Count   # 2
```

## Confirmation de données clé de l'utilisateur (verbatim PowerShell)

```
python -c "import sqlite3;db=sqlite3.connect('bot.db');print(db.execute('SELECT DISTINCT rarity FROM sales_cache LIMIT 10').fetchall())"
[('C',), ('PC',), ('R',), ('SR',), ('UR',), ('L',)]
```
→ preuve que `sales_cache` est indexé par codes courts ; a motivé le commit `3c60099`.

## Logs de production confirmant le drain trésorerie (extrait, verbatim)

```
[18:21:13] tresorie_drain solde=174 excedent=74 dest=Wikimaster727272
[18:21:19] post_done path=/api/trades status=201
[18:21:19] transferts_envoye trade=c5c20491 dest=Wikimaster727272 cartes=0 wb=74 at=2026-12-03T18:21:19.329618+00:00
...
[19:05:29] tresorie_ok solde=100 reserve=100
```
