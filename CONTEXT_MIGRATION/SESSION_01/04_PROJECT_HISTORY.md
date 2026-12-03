# 04_PROJECT_HISTORY — Historique chronologique

Les premières phases proviennent de résumés de session structurés (pas de messages verbatim) ; les phases récentes sont documentées par les messages réels de l'utilisateur et le dépôt. Horodatages machine utilisateur (2026-12-03).

## Période pré-session (fondations, antérieures aux messages visibles)

- Création du projet Wikimaster-hack par l'utilisateur : robots d'arbitrage WikiMasters, estimation, vente en mode propositions, dashboard local. (EXPLICITE via README + docs/rapport_final.md)
- Session parallèle de « sécurisation » : audit indépendant 14 anomalies, corrections P0→P3, 59 tests, verrou d'écriture central `_write_guard`, opt-ins dédiés, anti-rejeu des POST incertains. Commits `77edb15`, `4a4372c`, `a3b89fb`, `889237a`, `50694b3`. Fusionnée sur main (PR #1, `9c74107`). (EXPLICITE via docs/rapport_final.md + git log)

## Phase A — Détection des enchères manuelles (commit `a206517`)

- **Besoin** : l'utilisateur place des enchères à la main sur le site ; il veut que le système les détecte (« je voulais que le scripte détecte lorqsque je met une carte aux encheres manuelement... c tout »). Il a **refusé** un bouton de saisie manuelle proposé initialement.
- **Problème** : `/api/marketplace/mine` ne renvoie que `sellingCount` (pas de liste).
- **Solution** : `reconcile_listings()` — si `sellingCount` > enchères actives bot, scan `/api/marketplace` pages 1-3 (`sort=ending_soon`), import des enchères `seller_id == USER_ID` (`listing_importe`). Statuts `settled`/`settled_sold` = terminé.
- **Résultat** : confirmé fonctionnel par l'utilisateur.

## Phase B — « database is locked » (commit `1aff227`)

- `connect_db()` exécutait `UPDATE sales_cache SET source='live'` à chaque connexion → SQLITE_BUSY sous contention → /api/state 500. Fix try/except + commit. Confirmé.

## Phase C — Timeout /api/state, dashboard vide (commit `654ba48`)

- Chaque requête navigateur refaisait ~8 appels site (× human_sleep 1,5-4 s ; +60 s sur 429). Fix : snapshot en cache (`_STATE`, `_state_lock`), rebuild ≤ 20 s, verrou non bloquant, thread `_rafraichi_state()`, ancien snapshot conservé si erreur. Confirmé (HTTP 200, 189 908 octets).

## Phase D — Trésorerie bloquée à 252 wb (commit `4f44c47`)

- Deux causes : `tresorie.py` ne recréait jamais sa session (cookie expiré = drain mort à vie) ; le lanceur abandonnait un robot après 3 crashes. Fix : `session_recree`, `drain_sans_effet` (échange en attente d'acceptation), relance lente 10 min. Confirmé : drain 252→100.

## Lot 6 — Dashboard + sniper V2 (commits `ecf3ae2`, `9eb75dd`, `5444f38`)

> Note de vérification : les résumés de session mentionnaient un commit `4324635` (« Lot 6 créé, push rejeté, rebase lancé »). Ce SHA a été **réécrit lors du rebase** sur les commits de sécurisation parallèles : il n'existe plus ni localement ni sur le remote (vérifié `gh api` → 422 « No commit found »). Le contenu du Lot 6 est livré sous `5444f38` + `ecf3ae2` + `9eb75dd`. C'est la même situation que tout SHA pré-rebase : ne jamais chercher à le restaurer.

1. Graphe invisible : `spark()` jamais appelée après rendu de l'onglet → `';spark()}` en fin de branche `port`. **Incident en cours de route** : un fragment du message de commit s'était incrusté dans la chaîne `PAGE` → JS cassé, dashboard mort → retiré dans `ecf3ae2`, validation JS (node --check) ajoutée au process.
2. Boutons globaux santé : déjà présents → rien à faire.
3. Fil notifications : `st["notifs"]` affiché (« Notifications du site »).
4. Heures réelles : `quand=str(created_at)` + conversion locale (vérifiée TZ Europe/Paris).
5. Gains cartes gratuites : `st["couts"]` pairing FIFO des achats ; gratuit = estimation entière.
6. Sniper V2 : planification T-15 s (`sniper_plan`), exécution boucle 3 s, re-vérifications, 409 → `cible_perimee`, `DELAI_MIN_S` 20→45. Tests sandbox 6/6.
- Rebase délicat sur les commits de sécurisation parallèles (conflits panneau.py, sniper.py résolus).
- **Changement important hérité de la session parallèle** : `SNIPER_BID_OK` défaut 0 — l'utilisateur devait l'ajouter à son `.env` (fait : `Add-Content .env "`nSNIPER_BID_OK=1"`).
- Livré ; utilisateur a confirmé graphes/notifications (compteurs `Notifications du site`=2 après correction d'un doublon, `_rafraichi_state`=2, `sniper_plan`=7, `cible_perimee`=4, `quand=str(n.get`=1).

## Session 401 — auto-récupération (commit `b35f4a2`)

- Observation utilisateur : sniper en `session_failed status=401` toutes les 2 min ; après `refresh_cookie.py`, tous les robots bouclaient sur `session_ko` — le token était figé au démarrage de chaque process.
- Fix : `auth_ko_recent()`, `recharge_env()` (relit WIKI_AUTH_TOKEN/ACCESS_TOKEN/USER_ID du .env), hook 401 dans `api_get`, `make_session()` recharge si 401 récent (120 s), sniper/ventes_auto/packs_auto recréent leur session (cooldown 2 min), analyse_marche au lieu de s'arrêter.
- Confirmé installé (compteurs `recharge_env`=2, `auth_ko_recent`=2 par robot ; l'utilisateur avait annoncé 4/3 mais les compteurs réels sont 2/2 — erreur de prévision de compteurs corrigée).

## Trésorerie — drain réparé puis « tout l'excédent » (commits `f8cfb24`, `cee917b`)

- Drain mort réel : `TREASURY_AUTO=0` (nouveau défaut opt-in de la session de sécurisation). L'utilisateur a ajouté `TREASURY_AUTO=1` au `.env`. Sonde 4-6 min → 90 s ±20 s (`f8cfb24`), `trade_en_cours` explique l'attente d'acceptation.
- Preuve de sécurité clé : le site **déduit les wb à la création de l'échange** (solde 174 → trade 74 → solde relu 100). L'utilisateur demande alors : « tout les wb au-dessus de 100 doivent etre envoyé pas grave les doublons » → suppression du verrou anti-doublon (`cee917b`), lecture des trades = log seul, fail-closed conservé.
- **Confirmé en production** : `tresorie_drain solde=174 excedent=74` → `transferts_envoye trade=c5c20491 wb=74` POST 201 → échange accepté par `Wikimaster727272` → `tresorie_ok solde=100` en boucle toutes les ~90 s.
- L'utilisateur a aussi adopté `demarre_tout.py` de la branche `vibe/ui-harmonisation-caf032` (vérifié compatible).

## Blacklist contournée (commit `00baf59`)

- Signal utilisateur : une carte blacklistée a été vendue. Investigation : la blacklist n'était vérifiée qu'à la **génération** des propositions, pas à la mise en vente ; une carte acceptée AVANT blacklisage partait quand même.
- Fix : re-vérification dans la boucle des acceptées avant chaque POST (→ `refusee` + `listing_skip`). Confirmé (compteur 1).

## Lot prix/estimations (commits `f93bea8`, `3c60099`) — « prb de prix !! estimations !!! »

- Porsche 959 Super Rare vendue 6 wb alors que le marché SR ~55 wb. 3+ bugs trouvés :
  1. `RARITY_FLOOR` indexé par codes courts mais rareté reçue en libellés → plancher 5 au lieu de 30 ;
  2. `ASK_DISCOUNT = 0.5` → estimation marché ÷2 ;
  3. `best_ask` = MIN des enchères actives → une enchère trollée à 6 wb tirait le cap vers le bas.
- Fixes `f93bea8` : `RARITY_ALIAS`/`rarity_code()`, ASK_DISCOUNT 0.85, best_ask p25 anti-troll, plancher absolu par rareté dans `compute_base_price`, blacklist par **titre** dans la file (`mots_bl`, SELECT + title — la blacklist de l'utilisateur contient `Stéphane Bern`, un titre).
- Test sandbox d'abord interrompu par une erreur de l'IA (appel `wiki_api.ensure_tables` inexistant) → bac frais `/tmp/pt10`, test 6 points puis 8 points : **8/8 PASS**.
- Donnée utilisateur déterminante : `SELECT DISTINCT rarity FROM sales_cache` → codes courts (C/PC/R/SR/UR/L) ⇒ le libellé vient de l'API collection ⇒ complément `3c60099` : normalisation à l'**entrée** de `estimate_card`, dans `candidates()`, et aux INSERT d'`analyse_marche`.
- **Installé par l'utilisateur, tous les compteurs conformes** (rarity_code=3, Normalisation d'entree=1, rarete normalisee=1, rarity_code(a.get=2, + les compteurs du lot précédent).

## État final SESSION_01

Tout livré et confirmé. En attente : observations des nouveaux prix SR chez l'utilisateur. Rien de commitable en suspens.
