# 06_BUGS_AND_SOLUTIONS — Registre des bugs, erreurs et expériences

Objectif : empêcher une nouvelle IA de refaire les mêmes investigations. Chaque entrée = symptôme → cause → fix → leçon.

## Bugs corrigés (productions utilisateur)

### BUG-01 — Dashboard vide / enchères manuelles invisibles
- Symptôme : enchères placées manuellement sur le site non affichées dans « Ventes en cours ».
- Cause : `/api/marketplace/mine` ne renvoie pas de liste.
- Fix : `reconcile_listings()` scan marketplace si écart (`a206517`). Confirmé.
- Leçon : l'API `mine` est minimaliste ; croiser avec `/api/marketplace` pages 1-3.

### BUG-02 — « database is locked », dashboard 500
- Cause : UPDATE à chaque `connect_db()` sous contention WAL.
- Fix : try/except + commit autour (`1aff227`).
- Leçon : ne jamais faire d'écriture non critique dans `connect_db()`.

### BUG-03 — Timeout /api/state
- Cause : ~8 appels site par requête navigateur (human_sleep 1,5-4 s, +60 s sur 429).
- Fix : snapshot cache 20 s + thread + verrou non bloquant (`654ba48`).
- Leçon : un handler HTTP ne doit jamais appeler l'API distante directement.

### BUG-04 — Trésorerie morte à 252 wb
- Causes : session jamais recréée + lanceur abandonnant après 3 crashes.
- Fix : `session_recree`, `drain_sans_effet`, relance lente (`4f44c47`).

### BUG-05 — Drain auto désactivé sans le savoir (le plus instructif)
- Symptôme : `tresorie_drain_auto_desactive solde=... excedent=...` en boucle pendant des heures.
- Cause : `TREASURY_AUTO=0` (opt-in hérité de la session de sécurisation) — pas un bug de code.
- Fix : utilisateur ajoute `TREASURY_AUTO=1` ; logs plus explicites (`f8cfb24`).
- Leçon : **avant de chercher un bug de code, vérifier les drapeaux `.env`** et rendre les logs auto-diagnostiques.

### BUG-06 — Robots morts après 401 (`session_failed` en boucle)
- Cause : token figé au démarrage du process.
- Fix : `auth_ko_recent`/`recharge_env`/recréation de session en boucle (`b35f4a2`).
- Leçon : tout state dérivé du `.env` doit prévoir un rechargement (sauf drapeaux de sécurité, volontairement figés).

### BUG-07 — JS du dashboard cassé (dashboard mort)
- Cause : fragment du message de commit incrusté dans la chaîne `PAGE` de panneau.py pendant un rebase.
- Fix : retrait (`ecf3ae2`) ; le process inclut désormais la validation du JS extrait (node --check).
- Leçon : après TOUTE modification de `PAGE`, valider la syntaxe JS ; rebaser avec prudence sur ce fichier.

### BUG-08 — Enchères actives archivées à tort pendant une coupure réseau
- Symptôme : `sale_settled ... resultat=expire note=archivee par le panneau (absente du serveur)` juste après des `http_error Max retries exceeded` (logs 13h13-13h14 utilisateur).
- Cause : le repli âge archivait dès la 1ʳᵉ vérification détail non concluante — None = panne réseau indistinguable d'une vraie disparition.
- Fix : 3 vérifications consécutives (`_absent_compt`) (`9eb75dd`).
- Leçon : None (erreur réseau/429/401) ≠ « absent » ; compter les absences.

### BUG-09 — Carte blacklistée vendue
- Cause : blacklist vérifiée seulement à la génération des propositions.
- Fix : re-vérification avant chaque POST (`00baf59`), étendue aux **titres** (`f93bea8`) — la blacklist utilisateur contient `Stéphane Bern` (titre, pas ID).

### BUG-10 — Porsche 959 Super Rare vendue 6 wb (marché ~55)
- Causes cumulées (3) : plancher de rareté jamais atteint (clé libellé vs codes), `ASK_DISCOUNT=0.5`, `best_ask=MIN` suivant les enchères trollées.
- Fixes : `f93bea8` + `3c60099` (voir D-12/13/14/15). Tests sandbox 8/8. Installé, compteurs conformes.
- Leçon : **trois couches de défense des prix** (plancher absolu, estimation saine, cap anti-troll) — retirer une couche peut réactiver le bug.

### BUG-10 bis (réserve, NON corrigée) — spirale de prix possible
- Hypothèse : si l'estimation 7 wb venait de ventes réelles bon marché auto-alimentées (niveau card_sales de la cascade), la cause racine demeure.
- Mitigation en place : les planchers par rareté rendent le scénario inoffensif en pratique (SR jamais < 30).
- À surveiller : si l'utilisateur rapporte des SR systématiquement invendues, investiguer `sales_cache` de la carte.

## Erreurs commises par l'IA (à ne pas répéter)

1. **Compteurs de marqueurs annoncés sans vérification** — plusieurs fois (« 4 attendus » vs 2 réels sur `recharge_env`/`auth_ko_recent` ; « Notifications du site » 2 annoncés vs 3 réels). Règle : **grep avant envoi, toujours**.
2. **`wiki_api.ensure_tables()` appelé dans un test** — la fonction n'existe pas (les CREATE sont dans `connect_db()`). Le test plantait ; corrigé en utilisant `connect_db()` + `ventes_auto.ensure_sales_tables(db)`.
3. **Bac de test pollué** — `/tmp/pt9` contenait un `bot.db` résiduel du test raté. Règle : `rm -f bot.db` ou dir frais par suite (`/tmp/pt10`).
4. **Module manquant en sandbox** — `estimate_card` importe `modele_prix2.py` (pooling) : le copier dans tout bac de test, sinon `ModuleNotFoundError`.
5. **Fragment de commit incrusté dans `PAGE`** pendant un rebase (BUG-07) — valider le JS après rebase de panneau.py.
6. **Prévision erronée de compteurs liée à des marqueurs inexistants** — ex. `p25 des prix de depart` annoncé alors que le texte réel est `percentile 25` ; vérifier le libellé exact du marqueur dans le fichier.
7. **Conflits de rebase mal finis** — doublon de boucle `main()` dans sniper.py après résolution de conflit ; réparé par remplacement exact de chaîne + py_compile + tests.

## Pièges d'environnement

- Sandbox réinitialisable : `/tmp` et le clone disparaissent → re-clone `/workspace/github__Backlight4252__Wikimaster-hack`, re-vérifier `git log` (les modifications non committées peuvent être perdues — vérifier `git status`/`git diff` avant de supposer).
- `connect_db()` crée `bot.db` dans le **cwd** → tests dans un dir dédié.
- `load_blacklist()` lit `blacklist.txt` **relatif au cwd**.
- Console PowerShell de l'utilisateur en CP850 : `Get-Content blacklist.txt` affiche `StÃ©phane` pour un fichier UTF-8 valide — ne pas « réparer » le fichier à tort (chargé en `utf-8-sig`).
- `Select-String` sans `-SimpleMatch` interprète la regex : `quand=str(n.get` → erreur « Nombre de ) insuffisant ». Toujours `-SimpleMatch`.
- Python 3.13 chez l'utilisateur ; stdlib uniquement pour panneau/dashboard (pas de dépendance web) ; `requests` pour l'API.
