# 09_IMPLICIT_KNOWLEDGE — Connaissances implicites et dépendances cachées

## Dépendances cachées entre fichiers

1. **wiki_api.py est le point de passage obligatoire** : toute écriture distante doit passer par `api_post`/`api_delete` (garde `_write_guard`). Créer un `requests.post` direct dans un robot = contourner la sécurité = régression majeure.
2. **`estimate_card` importe `modele_prix2`** (pooling). Tout bac de test doit contenir `wiki_api.py`, `ventes_auto.py`, `analyse_marche.py`, **`modele_prix2.py`**.
3. **`connect_db()` crée le schéma** : inutile (et erroné) de chercher `ensure_tables` dans wiki_api ; en revanche `ventes_auto.ensure_sales_tables(db)` existe pour proposals/rarity_fails.
4. **Les clés de rareté** : `market_state`, `sales_cache`, `auctions_seen` sont indexés par codes courts ; `candidates()` normalise désormais en amont. Si un nouveau code lit une rareté directement depuis l'API collection, il DOIT passer par `rarity_code()` avant tout lookup base.
5. **panneau.py = un seul fichier livrable** : JS embarqué dans `PAGE`. Modifier le JS de l'utilisateur sans re-valider la syntaxe = risque de dashboard mort (bug déjà réalisé). En cas de doute : extraire et `node --check`.
6. **`demarre_tout.py` n'est PAS sur la branche principale** chez l'utilisateur (version ui-harmonisation). Ne pas lui livrer un `demarre_tout.py` de la branche f63679 sans le prévenir — il perdrait le refresh cookie 90 min.

## Chaînes de cause à effet à connaître

- **Drapeaux `.env` figés au démarrage** : DRY_RUN/ALLOW_WRITES/SNIPER_BID_OK sont lus une fois par process. Changer le `.env` sans redémarrer ne change rien pour les robots (mais le token, lui, est relu — asymétrie volontaire, D-07).
- **Le drain trésorerie dépend de l'utilisateur** : le wb quitte le compte principal à la création du trade, mais n'arrive sur `Wikimaster727272` que s'il **accepte l'échange**. Un solde qui reste haut après `transferts_envoye` = trade non accepté (log `trade_en_cours`).
- **Planchers vs auto-correcteur** : `rarity_fails ≥ 2` → floor ×0.9 par rareté. Si l'utilisateur se plaint de cartes invendues, c'est le mécanisme prévu ; ne pas le désactiver, mais vérifier que l'estimation n'est pas artificiellement haute (ASK_DISCOUNT, market_state périmé).
- **La fenêtre du sniper** (fin entre `DELAI_MIN_S`=45 s et `SNIPER_FIN_MIN`=10 min) + `SNIPER_SOLDE_MIN` : au solde portillon 100, la mise max est 5 wb et le robot reste « dormant » si le solde passe sous 100.
- **les statuts `settled`/`settled_sold`** libèrent les slots ; une enchère absente du serveur ne libère le slot qu'après 3 vérifications (`_absent_compt`) — pendant une panne réseau, les slots restent occupés un certain temps : c'est voulu.

## Conventions tacites

- **Français intégral** — y compris les clés de logs (`listing_skip`, `tresorie_ok`...) sans accents dans les identifiants/événements (logs ASCII), avec accents dans la doc/commits.
- **Messages de commit = documentation** : symptôme (vécu chez l'utilisateur) + cause + fix + tests. Un futur `git log` doit suffire à comprendre.
- **Marqueurs de livraison** : choisir des chaînes stables et uniques par fix, les compter par grep, et donner le nombre EXACT. Utiliser `-SimpleMatch` chez l'utilisateur (regex interdite).
- **Bacs de test** : un dir neuf par suite, `rm -f bot.db` avant rerun, copier `modele_prix2.py`, ne jamais lancer depuis le repo (pollution log.jsonl — gitignoré mais bruit).
- **Durations autorisées** : (10, 30, 60, 180, 360, 720) min — tout nouveau prix/durée doit respecter cette liste côté POST.

## Raccourcis de langage de l'utilisateur

- « wb » = wikibidous (monnaie). « drain » = envoi de l'excédent. « le site » = www.wiki-masters.com. « SR/UR/L » = Super Rare / Ultra Rare / Legendary. « la file » = propositions status='accepted'. « redemarre » = `redemarre_tout.bat`. « les comptes » = les processus pythonw (le lanceur en attend ~7 après la chaîne).
- « c'est mort » / « ça marche pas » est presque toujours accompagné de logs : chercher l'anomalie dans les logs AVANT de poser des questions.

## Points de vigilance pour une nouvelle IA

- Ne jamais « réparer » `blacklist.txt` (mojibake CP850 en console = faux positif).
- Ne jamais supposer le contenu du `.env` utilisateur : les logs (`tresorie_start ... auto=True writes=ON`) sont la source de vérité.
- Les commits de sessions parallèles peuvent arriver entre deux push : `git fetch` systématique ; en cas de rebase, re-tester avant push.
- L'utilisateur installe par zip : tout fichier modifié doit être listé explicitement dans le bloc de copie (il n'y a pas de `git pull` chez lui).
- Le compte `Wikimaster727272` (id `9bb6f392`) est la destination unique du drain — paramètre `dest` de tresorie.py.
