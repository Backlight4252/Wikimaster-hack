# 03_TECHNICAL_ARCHITECTURE — Architecture technique (état vérifié au commit `3c60099`)

Tout ce qui suit est vérifié directement dans le dépôt sandbox sauf mention contraire.

## Environnements

| Environnement | Chemin | Rôle |
|---|---|---|
| Machine utilisateur | `C:\Users\utilisateur\wikimasters-bot` (Windows, Python 3.13) | Production. `.env` avec secrets `[SECRET_NON_EXPORTÉ]` + drapeaux. `bot.db` réel. |
| Sandbox IA | `/workspace/github__Backlight4252__Wikimaster-hack` (clone, branche `vibe/import-scripts-f63679`) | Développement/tests. Peut être réinitialisé (recloner, `/tmp` perdu). |
| Bacs de test | `/tmp/pt7`…`/tmp/pt10` | Copies des modules + scripts de test monkeypatchés. `connect_db()` crée un `bot.db` dans le cwd → un dir frais par suite. |

## Branches git

| Branche | État | Rôle |
|---|---|---|
| `vibe/import-scripts-f63679` | à `3c60099`, poussée | **Branche de travail principale** de cette session |
| `origin/main` | `9c74107` = merge PR #1 | Contient déjà le programme d'audit P0→P3 (session parallèle) |
| `vibe/ui-harmonisation-caf032` | `fd0f48a` | Session parallèle : lanceur amélioré (panneau lancé avant la chaîne, refresh cookie toutes les 90 min, watchdog, adoption d'un panneau déjà up). L'utilisateur utilise **son** `demarre_tout.py` — vérifié compatible |

⚠️ Des sessions parallèles poussent sur la même branche : **toujours `git fetch` avant commit/push**, rebase si nécessaire.

## Modules (tailles vérifiées : ~5 272 lignes Python au total)

### wiki_api.py (636 lignes) — bibliothèque commune
- **API site** : `api_get` / `api_post` / `api_delete` (toute écriture passe par là ; `_write_guard` vérifie `DRY_RUN`/`ALLOW_WRITES`) ; 429 géré en boucle bornée (3 essais, attente ≤ 900 s) ; 401 mémorisé par `_AUTH_KO_TS` + `auth_ko_recent(secondes=180)` ; `recharge_env()` relit le `.env` (token + USER_ID ; les drapeaux DRY_RUN/ALLOW_WRITES/SNIPER_BID_OK restent **figés au démarrage**) ; `make_session()` recharge le token si 401 récent.
- **Constantes** : `WIKI_AUTH_TOKEN`, `DRY_RUN = ENV.get("WIKI_DRY_RUN","1")=="1"`, `ALLOW_WRITES = (not DRY_RUN) and ENV.get("WIKI_ALLOW_WRITES","0")=="1"`.
- **Base** : `connect_db()` — SQLite `bot.db` en WAL, **crée toutes les tables** (executescript) : `auctions_seen` (16 colonnes dont `pageviews`, `q_score`), `sales_cache`, `estimates`, `market_state` (PK `(rarity,is_shiny)`), `listings`, `price_history`. Migrations de colonnes `sales_cache` (is_shiny, source). ⚠️ Il n'existe **pas** de `wiki_api.ensure_tables` (erreur de test déjà commise).
- **Estimation `estimate_card(db, card_id, rarity, is_shiny)`** — cascade :
  1. normalisation d'entrée `rarity = rarity_code(rarity)` (ajout `3c60099`) ;
  2. pooling P3 gated (`POOLING_MIN_CONF=0.4`, importe `modele_prix2.py` — le copier dans tout bac de test) ;
  3. ventes réelles de la carte (`sales_cache`, `source != 'price_history'`, weighted_median + IQR + trend, ≥ 5 ventes) ;
  4. agrégats hebdo `price_history` (conf 0.3, jamais mélangés aux ventes réelles) ;
  5. `market_state` : `median × ASK_DISCOUNT` (**0.85** depuis `f93bea8`), TTL 14 j ;
  6. modèle hédonique ;
  7. plancher `RARITY_FLOOR.get(rarity_code(rarity), 5)` — `RARITY_FLOOR = {"C":5,"PC":10,"R":20,"SR":30,"UR":50,"L":200}`.
- **`RARITY_ALIAS` + `rarity_code(rarity)`** : normalise libellés↔codes courts ("Super Rare"→"SR", "common"→"C", …). Motif du fix : l'API collection renvoie des libellés, la base indexe par codes (confirmé chez l'utilisateur : `SELECT DISTINCT rarity FROM sales_cache` → C/PC/R/SR/UR/L).
- Divers : `check_stop()` (stop.txt), `instance_unique(nom)` (verrou OS msvcrt/fcntl), `log(event, **kw)` (JSONL, fichier par robot), `parse_iso`, `now_iso`, `compute_market_state`, `confidence_score`, `human_sleep`.

### ventes_auto.py (649 lignes) — mise en vente
- Constantes : `AUTO_LISTE` (défaut **0**), `FILE_MAX=20`, `MIN_CONFIDENCE=0.4`, `DURATION_MIN=60`, `STRATEGY="optimal"`, `STRAT_FACTOR={"quick":0.90,"optimal":1.00,"patient":1.15}`, `LOOP_EVERY=240` (jitter 60), `DURATIONS_ALLOWED=(10,30,60,180,360,720)`.
- `candidates(db, session, blacklist)` : 15 pages de `/api/my-collection`, filtre blacklist **ID + titre** (mots ≥ 3 caractères), **normalise `card["rarity"]`** depuis `3c60099`.
- `best_ask(db, rarity)` : **p25 des enchères actives solides** (trolls < 0.4 × médiane ignorés) — ancien MIN supprimé (`f93bea8`).
- `compute_base_price(db, est, rarity)` : `est_v = est × STRAT_FACTOR` ; cap `min(est_v, best_ask×0.95)` ; `floor = max(market_floor(min_recent), RARITY_FLOOR[rarity_code(rarity)])` (plancher absolu) ; `rarity_fails ≥ 2` → floor ×0.9 ; clamp final `max(price, est_v×0.85)` ; `round(max(1, price))`.
- `sales_tick(db, session)` : auto-acceptation (si AUTO_LISTE), file des `accepted` (SELECT inclut `title`), **re-vérification blacklist ID + titre avant chaque POST** (`listing_skip "carte blacklistee depuis son acceptation"`), garde captcha (`HUMAN_PAUSE`), `list_card` → POST marketplace, puis régénération des propositions.
- `ensure_sales_tables(db)` : crée `proposals` (id, card_id, title, rarity, est, conf, base_price, duration_min, score, proposed_at, status + colonnes final_price, sold_at, is_shiny, prio) et `rarity_fails`.
- `load_blacklist()` : lit `blacklist.txt` en `utf-8-sig` (⚠️ chemin relatif au cwd).

### sniper.py (309 lignes)
- `SNIPER_SOLDE_MIN=100`, `SNIPER_MAX_BID=5`, `SNIPER_MARGE=0.40`, `SNIPER_CONF_MIN=0.5`, `SNIPER_FIN_MIN=10` (fenêtre de scan : fin entre 45 s et 10 min), `SNIPER_DELAI_MISE=15`, `LOOP_EVERY=120`, `DELAI_MIN_S=45`, `BID_OK = ENV.get("SNIPER_BID_OK","0")=="1"` (opt-in dédié, défaut 0).
- V2 (`5444f38`) : `tick()` planifie dans la table `sniper_plan` (aucun POST) ; `tick_bids()` (boucle 3 s) exécute les mises dues avec re-vérification complète (statut actif, > 8 s restants, recalcul sur surenchère `mise2`, marge, `mise_max(solde)=min(SNIPER_MAX_BID, solde−SNIPER_SOLDE_MIN)`) ; 409 « Cette enchère est terminée » → `cible_perimee` (cas normal, pas une erreur) ; `sniper_seen` écrit **après** le résultat.

### tresorie.py (124 lignes)
- `RESERVE = int(ENV.get("TRANSFERT_RESERVE","100"))`, `TREASURY_AUTO = ENV.get("TREASURY_AUTO","0")=="1"`, `LOOP_EVERY=90` (± 20 s de jitter).
- Drain : `ex = max(0, solde − RESERVE)` ; si ex > 0 et TREASURY_AUTO : POST `/api/trades` vers `Wikimaster727272` (`9bb6f392`) — **pas de verrou anti-doublon** (supprimé `cee917b` à la demande de l'utilisateur ; lecture des trades en attente = log seul, fail-closed conservé : illisible = aucun envoi).
- Fait site établi : les wb sont **déduits à la création** de l'échange (solde 174 → trade 74 → solde relu 100), donc l'excédent courant est toujours réellement disponible.

### panneau.py (1 362 lignes) — dashboard web
- Serveur stdlib `http.server`/`ThreadingHTTPServer`, port 8765, PIN `PANEL_PIN` (défaut 1234 signalé).
- JS **embarqué dans la chaîne Python `PAGE`** — toute erreur de syntaxe JS tue le dashboard (déjà arrivé, cf. bug `ecf3ae2`). Valider le JS extrait (node --check) après toute modification de PAGE.
- Snapshot state : `_STATE`/`_state_lock`, rebuild ≤ toutes les 20 s (`_rafraichi_state`), verrou non bloquant, ancien snapshot conservé en cas d'erreur.
- `reconcile_listings()` : détecte les enchères manuelles (si `sellingCount` > actives bot, scan `/api/marketplace` pages 1-3, import `seller_id == USER_ID` → `listing_importe`) ; archivage : statuts serveur `settled`/`settled_sold` immédiats ; repli âge seulement après **3** vérifications détail non concluantes (`_absent_compt`, fix `9eb75dd`).
- `st["notifs"]` (fil « Notifications du site », `quand=str(created_at)` converti en heure locale), `st["couts"]` (pairing FIFO des achats `flux_wb` → gain = est − coût ; cartes gratuites = est entière), `';spark()}` en fin de branche portefeuille (graphe rendu).
- Boutons globaux santé robots (stop/relancer/redémarrer) : présents, via actions `stop`/`relancer`/`redemarrer` + liste blanche `ROBOTS_AUTORISES`.

### Lanceurs et chaîne de maintenance
- `demarre_tout.py` (version utilisateur = branche ui-harmonisation) : panneau d'abord, robots (analyse_marche, packs_auto, ventes_auto, sniper, tresorie), chaîne 6 h (refresh_cookie, historique_prix, entrainer_modele, flip_scan), refresh cookie toutes les 90 min, verrou anti-double-lancement, relance lente 10 min (pas d'abandon après 3 crashes).
- `refresh_cookie.py` recrée le token depuis les cookies Firefox ; avec `recharge_env()` (b35f4a2), les robots reprennent **sans redémarrage**.

## Schéma des données (bot.db, WAL)

Tables principales (VÉRIFIÉ dans les CREATE) : `auctions_seen`, `sales_cache` (avec `source` : 'live' vs 'price_history' — jamais mélangées), `estimates`, `market_state` (rarity, is_shiny, updated_at, median, p25, p75, min_recent, max_recent, n, confidence), `listings`, `price_history`, `proposals`, `rarity_fails`, plus `flux_wb` (notifications wb, pairing FIFO des coûts), `collection_analytics`, `sniper_plan`, `market_state_history`. Schéma complet : `docs/schema_bot_db.sql`.

## Faits API site (établis expérimentalement, à ne pas réinterroger)

- `/api/marketplace/mine` → `sellingCount` + `maxConcurrentAuctions` (pas de liste `selling` exploitable dans tous les cas).
- Statuts enchère : `active`, `settled`, `settled_sold` (les deux derniers = terminé).
- POST bid : `/api/marketplace/{id}/bid` `{"amount": N}` ; 409 « Cette enchère est terminée » = enchère déjà finie (cas normal du sniper).
- Notifications : `created_at` UTC (convertir en heure locale pour l'affichage).
- POST `/api/trades` → 201 ; wb déduits à la création de l'échange.
- POST marketplace attend l'**id d'exemplaire** dans `card_id` (confirmé par HAR 201).
- Rareté : API collection → libellés longs possibles ; API marketplace/ventes → codes courts. La base est indexée par codes.

## Journalisation

`wiki_api.log(event, **kw)` → JSONL par robot : `tresorie.log`, `ventes_auto.log`, `sniper.log`, `panneau.log`, `log.jsonl`… Horodatage `[HH:MM:SS]`. C'est le principal canal de diagnostic chez l'utilisateur. `*.log` et `log.jsonl` sont gitignorés.
