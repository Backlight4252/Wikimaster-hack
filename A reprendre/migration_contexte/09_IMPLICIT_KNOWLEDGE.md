# 09_IMPLICIT_KNOWLEDGE — Connaissances implicites, règles tacites, pièges de compréhension (fusion)

## 1. Le double mode « code / production »

- Le code du dépôt est **neutre** : aucune écriture par défaut. La « production » est définie **par le `.env` de l'utilisateur** (jamais vu, jamais copié). « Que fait le bot ? » a deux réponses : celle du code (sûre) et celle de son `.env` (écritures actives vente/packs/liste, veille sniper/trésorerie selon opt-ins). **EXPLICITE.**
- Conséquence : ne jamais « tester en réel » ; le seul monde réel est chez lui, et c'est lui qui déclenche. Les tests doivent passer indifféremment avec ou sans `.env` (D-12).
- Le compte 2 (`Wikimaster727272`, id `9bb6f392`) est un **coffre-fort, pas un compte de trading** : on y pousse (transferts, drain), on n'y achète rien, on ne l'automatise pas.
- Le repo GitHub ≠ la machine : le code fait foi au dépôt, l'état réel est sur son PC (`.env`, `bot.db`, logs). Une divergence dépôt/machine est possible et attendue (ex. `AUTO_LISTE=1` sur la machine, 0 dans le code).

## 2. La sécurité est en couches, volontairement redondante

- Verrou global `_write_guard` (une écriture exige `WIKI_DRY_RUN=0` **ET** `WIKI_ALLOW_WRITES=1`) + opt-ins dédiés (`SNIPER_BID_OK`, `TREASURY_AUTO`, `AUTO_LISTE`, tous 0 par défaut) + `stop.txt` + arrêt propre captcha + whitelist robots du panneau. Un correctif qui retire une couche « pour simplifier » détruit une décision assumée (D-04 à D-07). **VÉRIFIÉ.**
- **wiki_api.py est le point de passage obligatoire** : toute écriture distante passe par `api_post`/`api_delete`. Un `requests.post` direct dans un robot = contourner la sécurité = régression majeure.
- Le compte est une ressource à haut risque : chaque interaction peut déclencher un captcha, dépenser des wb, lister une carte, ouvrir un paquet — RIEN ne part sans verrou. Même en lecture, ne pas agresser l'API (anti-429 borné : 3 essais, attente ≤ 900 s — ne pas le contourner). La discrétion prime le volume : `human_sleep` n'est pas négociable.
- **Mode propositions** : rien n'est listé sans validation humaine via le panneau (si repassé à ce mode). « Interesting cards » est une décision humaine : blacklist ✗ = parole définitive.
- `.env` jamais commité ; ne jamais lire/exporter de valeurs de secrets (`WIKI_AUTH_TOKEN`, cookie) ; ne citer que des **noms** de variables. Le PIN de test 1234 est volontaire (compte factice) ; le PIN de production est [SECRET_NON_EXPORTÉ].

## 3. Dépendances cachées entre fichiers et fonctionnalités

1. **`estimate_card` importe `modele_prix2`** (pooling) : tout bac de test doit contenir `wiki_api.py`, `ventes_auto.py`, `analyse_marche.py`, **`modele_prix2.py`**.
2. **`connect_db()` crée le schéma** : `ensure_tables` n'existe pas dans wiki_api ; `ventes_auto.ensure_sales_tables(db)` existe pour proposals/rarity_fails.
3. **Clés de rareté** : `market_state`, `sales_cache`, `auctions_seen` indexés par codes courts ; `candidates()` normalise en amont — tout nouveau code lisant la rareté de l'API DOIT passer par `rarity_code()` avant lookup.
4. **panneau.py = un seul fichier livrable** (JS embarqué dans `PAGE`) : modifier le JS sans re-valider la syntaxe = risque de dashboard mort (déjà réalisé) ; extraire et `node --check`.
5. **`demarre_tout.py` n'est PAS sur la branche principale chez l'utilisateur** (version ui-harmonisation) : ne pas lui livrer celui de f63679 sans prévenir — il perdrait le refresh cookie 90 min.
6. **panneau.py persiste le solde** (`ecrire_solde`) à chaque `compute_state` → le dashboard affiche le « Solde réel ». Si le panneau ne tourne pas, le KPI reste vide : couplage voulu, pas un bug.
7. **`wiki_api.gain_realise` dépend de `flux_wb`** : table absente/vide → gain = 0.0 (fail-soft testé). Toute refonte des mouvements wb doit préserver la sémantique FIFO par titre.
8. **`demarre_tout.py` adopte le panneau s'il est déjà up** ⇒ un `taskkill` global + redémarrage laisse un panneau orphelin si on ne relance pas tout ; le watchdog le protège mais ne le relance pas (il est « adopté »).
9. **La chaîne initiale rafraîchit le cookie** ; depuis `fd0f48a`, aussi toutes les 90 min **et** après la chaîne 6 h (`dernier_refresh` reset). Modifier un timer sans l'autre recrée des fenêtres de 401.
10. **`refresh_cookie.py` → tous les robots** : si le cookie meurt, tout s'arrête en cascade ; `tresorie.py` sait recréer sa session (`4f44c47`), les autres dépendent du renouvellement du `.env`.
11. **`sales_cache.source` → estimation → scoring → listing** : un agrégat `history_weekly` qui s'invite en `live` décale tout l'arbre de décision. Vérifier la source AVANT toute enquête « pourquoi ça vend mal ».
12. **`stop.txt` → panneau « Tout arrêter » → lanceur** : seul canal d'arrêt propre ; tuer les processus contourne la pause captcha propre.
13. **Portillon sniper ↔ réserve trésorerie** : le sniper ne doit jamais manger la réserve 100 wb (`mise_max = min(plafond, solde − réserve)`) ; toucher à l'un casse l'autre.
14. **Blacklist (✗) ↔ scoring** : consultée avant le score ; une carte blacklistée ne revient jamais, même avec un score haut.
15. **`AUTO_LISTE=1` ↔ table `proposals`** : en mode auto, les propositions continuent d'être écrites (traçabilité) mais listées sans `ok`.
16. **Drapeaux `.env` figés au démarrage** : DRY_RUN/ALLOW_WRITES/SNIPER_BID_OK lus une fois par process ; changer le `.env` sans redémarrer ne change rien (le token, lui, est relu — asymétrie volontaire, D-07).
17. **Le drain dépend de l'utilisateur** : le wb quitte le compte à la création du trade mais n'arrive sur le compte 2 que s'il **accepte l'échange** ; un solde haut après `transferts_envoye` = trade non accepté (`trade_en_cours`).
18. **Planchers vs auto-correcteur** : `rarity_fails ≥ 2` → floor ×0.9 par rareté. Cartes invendues = mécanisme prévu ; ne pas le désactiver, vérifier que l'estimation n'est pas artificiellement haute (ASK_DISCOUNT, market_state périmé).
19. **Fenêtre du sniper** (fin entre `DELAI_MIN_S`=45 s et `SNIPER_FIN_MIN`=10 min) + `SNIPER_SOLDE_MIN` : mise max 5 wb au portillon 100 ; robot « dormant » si solde < 100. Les statuts `settled`/`settled_sold` libèrent les slots ; une enchère absente ne libère le slot qu'après 3 vérifications (`_absent_compt`) — pendant une panne réseau, les slots restent occupés un temps : c'est voulu.
20. **Granularité `day` vs `weekly` de `price_history`** : le schéma stocke des buckets **jour** ; toute agrégation côté estimation DOIT séparer ventes réelles et agrégats hebdo (`source='history_weekly'`, conf ≤ 0.3) — AUD-05/11 ; l'Erreur 9 montre la discipline pas encore totale côté rendu.
21. **Le dashboard est statique** (HTML régénéré) : toute fonction « temps réel » passe par le panneau (`/api/state`, cache 20 s), pas par le dashboard. Après un changement de données, attendre le rebuild avant de tester l'affichage.

## 4. Conventions tacites

- **Français intégral** : code (`collecter`, `fraicheur`, `ventes_auto`), logs traduits, UI, commits, docs. Clés de logs sans accents (`listing_skip`, `tresorie_ok` — logs ASCII), accents dans doc/commits. Commits sans préfixe conventionnel (feat/fix) — une phrase descriptive. **VÉRIFIÉ.**
- **Messages de commit = documentation** : symptôme (vécu chez lui) + cause + fix + tests ; un futur `git log` doit suffire.
- **Marqueurs de livraison** : chaînes stables et uniques par fix, comptées par grep, nombre EXACT ; `-SimpleMatch` chez l'utilisateur (regex interdite). Durées autorisées côté POST : **(10, 30, 60, 180, 360, 720) min**.
- **Bacs de test** : dir neuf par suite, `rm -f bot.db` avant rerun, copier `modele_prix2.py`, ne jamais lancer depuis le repo (pollution log.jsonl — gitignoré mais bruit).
- **Les `.bak` sont l'historique de confiance** de la machine : `x.py.bak_TAG` = version d'avant le patch TAG. Ne jamais les nettoyer sans ordre.
- Tests : jamais de connexion, d'heure réelle locale, ni de `.env` en dépendance. **VÉRIFIÉ.**
- SQLite partagée (WAL) entre 5+ processus : pas d'écriture dans les connexions, pas de transactions longues.
- Déploiement : dossier plat sans git chez lui — zip codeload + `.bak_*` + restauration auto si `py_compile` échoue + compteurs exacts ; bump de version du panneau (v14 → v15) à chaque refonte.

## 5. Raccourcis de langage (union)

| Terme | Signification réelle |
|---|---|
| « wb » | wikibidous (monnaie du jeu) |
| « le panneau » | WikiPanneau, `panneau.py`, 127.0.0.1:8765 |
| « le dashboard » / « vrai dashboard » | selon la session : `dashboard.py` (« legacy ») ou WikiPanneau — **se référer aux fichiers, pas aux noms** (une IA qui corrige `dashboard.py` en croyant corriger l'interface principale se trompe de cible) |
| « la chaîne » / « chaine initiale » | `refresh_cookie → historique_prix → sales_from_history → entrainer_modele → flip_scan → analyse_horaire` (bloquante, ~40-60 s) |
| « 7 pythonw » | lanceur + panneau + 5 robots (régime établi) ; 2-3 pendant la chaîne |
| « VEILLE » | robot opt-in absent : logue mais n'agit jamais |
| « portillon » | seuil de solde minimal du sniper (100 wb) |
| « drain » | trésorerie : pousser l'excédent vers le compte 2 |
| « la file » | propositions status='accepted' |
| « slots fantômes » | enchères finies restant actives localement (B02) |
| « le Bern » | carte « Stéphane Bern », blacklistée (exemple canonique de ✗) |
| « 409 » | l'incident de listing (B01) — réglé, exemple d'école |
| « 401 » | cookie/token de session expiré (site), pas un bug du code |
| « captcha » | 403 `human_verification_required` — pause + Firefox manuel |
| « les compteurs » | compteurs `Select-String` de validation de déploiement |
| « MAJ » | commande de compaction du contexte (protocole v3.0) |
| « D1-D8 / P1-P4 » | incohérences visuelles de la passe 3 (questionnaire point par point) |
| « passe 1 / 2 / 3 » | P0-P1 / P2-P3 / interface |
| « redemarre » | `redemarre_tout.bat` |
| « les comptes » | les processus pythonw |

Deux « v13 » ont existé dans l'histoire (AUD-25 a unifié la version du panneau) : vérifier les fichiers, pas les numéros.

## 6. Hypothèses partagées jamais formalisées

- Le bot ne doit jamais être « rentable sur le papier » au prix du réel : toute estimation se mesure en ventes réelles ; les agrégats hebdo sont un pis-aller.
- « Le dashboard » est tout ce qui est opérationnel doit finir visible dans WikiPanneau (logs FR, pastilles santé, bannières) — le cockpit unique.
- Les temps mesurés en sandbox ne prédisent pas la production : cold start 2,0 s ici vs 15-40 s documentés (pas de `human_sleep` réel, API qui échoue vite). Toute optimisation de perf se mesure sur la vraie machine.
- Windows est la plateforme de production (`.bat`, `pythonw`, `taskkill`, `powershell`, cookies Firefox) ; en sandbox Linux, ces actions ne peuvent être que lues. Aucun correctif « multi-OS » n'a été demandé.
- `/tmp` est reproductible mais volatile : tout est reconstructible via `guide_reproduction_audit.md` ; dépôt et `/workspace/.vibe/audit/` sont stables.
- Les rapports sont écrits pour un auditeur indépendant : chemins exacts, captures nommées, JSON bruts, limites listées — ne jamais « nettoyer » un rapport en supprimant ses preuves ou ses limites.
- Pièges de formulation : messages très courts = feu vert d'autonomie, pas désintérêt ; les restrictions viennent après coup si le périmètre déborde — confirmer le périmètre d'un livrable volumineux, ou le produire modulaire.

## 7. Points de vigilance pour une nouvelle IA (union)

1. Ne jamais « simplifier » le double verrou ni fusionner les opt-ins : chaque drapeau existe à cause d'un incident précis (AUD-01..32).
2. Ne pas rejouer un POST incertain, même « pour tester ».
3. Ne pas corriger l'UTC des logs (+1 h vs France), le décalage du panneau, ni « moderniser » le dashboard (conservé volontairement, D21).
4. Ne pas supprimer le conteneur `cloudflared` ni proposer son retrait (D23).
5. Ne pas réintroduire le formulaire de vente manuelle (D25) ni le seuil 100 (D03).
6. Le payload listing attend l'**ID d'ITEM** — relire D11 avant toute modification du listing.
7. Les 3 AUD non corrigés (13/17/30) sont des choix — lire `docs/rapport_final.md`.
8. Toute commande `.bat` chez lui se lance avec `.\` et pythonw en chemin complet ; ne jamais livrer un patch non compilé (`compile(src, p, "exec")`).
9. Chiffres de production cités = instantanés datés (`balance=164`, `cards=1261`, `total_value=18040.0`) — re-mesurer avant de raisonner dessus.
10. Ne jamais « réparer » `blacklist.txt` (mojibake CP850 en console = faux positif).
11. Ne jamais supposer le contenu du `.env` : les logs (`tresorie_start ... auto=True writes=ON`) sont la source de vérité.
12. Commits de sessions parallèles possibles entre deux push : `git fetch` systématique ; en cas de rebase, re-tester avant push.
13. L'utilisateur installe par zip : tout fichier modifié doit être listé explicitement dans le bloc de copie.
14. Éditer `wiki_api.py`/`panneau.py` : caractères réels vs `\u00e9` littéraux (06 §B.1) ; ancres mono-ligne ; patch scripté pour le CSS massif.
15. Ne pas « réparer » le test du verrou en réimposant DRY_RUN=True (régression de D-12) ; ne pas relancer/remplacer un panneau qui répond déjà sur 8765 (D-20) ; ne pas augmenter la fréquence de la chaîne 6 h pour régler les 401 (D-21) ; ne pas activer d'opt-ins dans le code ou un script (décision personnelle dans son `.env`) ; ne pas fusionner PR#2/#3 sans autorisation explicite.
16. Collaboration : blocs prêts à copier dans le style validé, rollback séparés/étiquetés ; correctifs au-delà de la demande si vérifiés et expliqués en une ligne — bien reçus ; il teste lui-même en prod et colle des sorties brutes : lire, ne pas supposer le succès.

## 8. Culture de preuve

Toute affirmation d'état s'appuie sur : un fichier, un `git log`, un test exécuté, ou une sortie collée par l'utilisateur. Sinon : statut DÉDUIT/INCERTAIN/INCONNU affiché. Norme constante : « un test non exécuté ne doit jamais être présenté comme réussi » ; distinguer mesuré (navigateur) / lecture de code / EXPLICITE.
