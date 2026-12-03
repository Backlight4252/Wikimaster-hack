# MIGRATION DE CONTEXTE — SESSION_01 (fichier unique consolidé)

> Fusion des 14 documents + 5 artefacts de CONTEXT_MIGRATION/SESSION_01/.
> Créé pour import en bibliothèque Mistral (un seul fichier à télécharger).


---

# ═══════ FICHIER SOURCE : 00_INDEX.md ═══════

# 00_INDEX — Migration de contexte, SESSION_01

**Projet :** Wikimaster-hack — suite de robots d'arbitrage pour le jeu WikiMasters
**Dépôt :** GitHub `Backlight4252/Wikimaster-hack`, branche de travail `vibe/import-scripts-f63679`
**Session documentée :** SESSION_01 (couvre l'intégralité de la collaboration connue, phases A → lot prix/estimations inclus ; les dernières actions confirment l'installation du lot prix chez l'utilisateur)
**Date de l'extraction :** fin SESSION_01, après commit `3c60099` et confirmation d'installation par l'utilisateur

## Présentation de l'extraction

Ce dossier reconstitue la mémoire complète de la session : historique, décisions, architecture, bugs, profil utilisateur, connaissances implicites. Il vise à permettre à une IA étrangère au projet de reprendre le travail avec une perte de contexte minimale.

## Liste des fichiers produits

| Fichier | Contenu |
|---|---|
| `00_INDEX.md` | Ce fichier |
| `01_SESSION_OVERVIEW.md` | Vue d'ensemble : projet, objectifs, état actuel |
| `02_USER_WORKING_PROFILE.md` | Profil de collaboration de l'utilisateur |
| `03_TECHNICAL_ARCHITECTURE.md` | Architecture technique réelle et vérifiée |
| `04_PROJECT_HISTORY.md` | Historique chronologique complet |
| `05_DECISION_HISTORY.md` | Registre des décisions (D-01 à D-16) |
| `06_BUGS_AND_SOLUTIONS.md` | Registre des bugs et résolutions |
| `07_CURRENT_STATE.md` | État réel actuel, fonctionnalités, problèmes ouverts |
| `08_ROADMAP.md` | Restant à faire, envisagé, abandonné |
| `09_IMPLICIT_KNOWLEDGE.md` | Règles tacites, pièges, dépendances cachées |
| `10_UPDATE_PROMPT_AUDIT.md` | Audit des documents de mise à jour retrouvés |
| `11_SOURCE_REGISTER.md` | Sources consultées, limites d'accès |
| `12_HANDOVER_PROMPT.md` | Prompt de reprise autonome |
| `13_EXTRACTION_AUDIT.md` | Contrôle qualité de l'extraction |
| `14_ARTIFACTS/` | Artefacts historiques préservés : script de test 8/8 + sortie réelle, journal des commits, messages de commit, blocs d'installation PowerShell livrés et confirmés |

## Ordre de lecture conseillé

1. `01_SESSION_OVERVIEW.md` — comprendre quoi et pour qui.
2. `03_TECHNICAL_ARCHITECTURE.md` — comprendre comment c'est construit.
3. `07_CURRENT_STATE.md` — où on en est exactement.
4. `08_ROADMAP.md` — ce qu'il reste à faire.
5. `12_HANDOVER_PROMPT.md` — pour démarrer.
6. Le reste en référence ponctuelle (décisions : `05` ; avant de toucher à un module : `06` et `09`).

## Périmètre des sources

- L'historique de conversation disponible : **partiellement reconstitué** — le tout début de la collaboration (phases antérieures aux messages visibles) provient de résumés de session structurés inclus dans le contexte, pas de messages verbatim. Voir `11_SOURCE_REGISTER.md` § limites.
- Le dépôt sandbox `/workspace/github__Backlight4252__Wikimaster-hack` (clone complet, branche `vibe/import-scripts-f63679` à `3c60099`).
- Les branches distantes (`origin/main`, `origin/vibe/ui-harmonisation-caf032`).
- Les bacs de test sandbox `/tmp/pt7`…`/tmp/pt10` (dont `/tmp/pt10/test_prix.py`, 8/8 PASS).
- Aucun accès : machine Windows de l'utilisateur (`C:\Users\utilisateur\wikimasters-bot`), site WikiMasters en direct, `bot.db` réel de l'utilisateur, contenu réel du `.env` utilisateur.

## Limites de l'analyse

- Les dates : le système de l'utilisateur affiche des horodatages `2026-12-03` ; c'est la référence temporelle utilisée.
- Certaines décisions très anciennes (avant les résumés disponibles) sont documentées par leurs effets (commits) plutôt que par leur délibération.
- Le contenu du `.env` utilisateur n'est pas connu valeur par valeur (secrets protégés) ; les drapeaux actifs sont connus par les logs (`tresorie_start auto=True writes=ON`).

---

# ═══════ FICHIER SOURCE : 01_SESSION_OVERVIEW.md ═══════

# 01_SESSION_OVERVIEW — Vue d'ensemble

## Le projet

**Wikimaster-hack** : suite de robots personnels d'arbitrage pour le jeu
[Wiki Masters](https://www.wiki-masters.com) (backend Supabase `cyrxjeppjqsxxjayfrur.supabase.co`). Le joueur collectionne des cartes Wikipédia, les vend aux enchères sur un marketplace, et gagne des « wikibidous » (wb, la monnaie).

La suite automatise :
- **analyse_marche.py** — scan continu du marketplace, détection des ventes réelles, alimentation de `sales_cache`/`market_state`/analytics.
- **wiki_api.py** — bibliothèque commune : API site, base SQLite, cascade d'estimation des cartes, verrous de sécurité, journalisation JSONL.
- **ventes_auto.py** — scoring de la collection, file de propositions, mise en vente (auto ou après validation), re-vérification blacklist.
- **sniper.py** — snipe les enchères sous-évaluées finissantes ; V2 = mise planifiée T-15 s.
- **packs_auto.py** — ouverture de boosters.
- **tresorie.py** — plafond de trésorerie : excédent au-dessus de 100 wb drainé vers le compte secondaire `Wikimaster727272`.
- **panneau.py** — dashboard web local (127.0.0.1:8765, stdlib uniquement, JS embarqué dans une chaîne Python `PAGE`), portefeuille, graphique, notifications, santé des robots, actions système.
- Lanceurs/utilitaires : `demarre_tout.py/.bat`, `redemarre_tout.bat`, `arrete_tout.bat`, `refresh_cookie.py`, `transferts.py`, `dashboard.py`, outils de modélisation (`modele_prix2.py`, `entrainer_modele.py`, `historique_prix.py`, `flip_scan.py`, `analyse_horaire.py`, `backtest_prix.py`).

**Langue du projet : tout est en français** (code comments, logs, messages de commit).

## L'utilisateur et son environnement

- Francophone, poste **Windows**, répertoire `C:\Users\utilisateur\wikimasters-bot`, Python 3.13.
- Installe les mises à jour via un **bloc PowerShell** fourni par l'IA : zip de branche via `codeload.github.com` (raw.githubusercontent est en cache chez lui), copie des fichiers, `python -m py_compile`, puis `redemarre_tout.bat`.
- Vérifie l'installation avec `Select-String -SimpleMatch -Pattern "<marqueur>"` et compare aux compteurs exacts fournis.
- Comptes du jeu : principal (inconnu publiquement) + `Wikimaster727272` (id `9bb6f392`) qui reçoit l'excédent.

## Objectifs portés par la session

1. Dashboard fonctionnel et fiable (graphe, notifications, heures réelles du site, santé robots). ✅ livré + confirmé
2. Détection des enchères placées manuellement sur le site. ✅ livré + confirmé
3. Stabilité (database locked, timeout /api/state). ✅ livré + confirmé
4. Plafond de trésorerie strict 100 wb, drain automatique de l'excédent, sans verrou anti-doublon (tout l'excédent part, même si des échanges attendent acceptation). ✅ livré + confirmé (drain 174→100, POST 201, échange accepté)
5. Sniper V2 : mise planifiée 15 s avant la fin, 409 « terminée » = cas normal. ✅ livré
6. Blacklist fiable (ID **et** titre) au moment de la mise en vente. ✅ livré + confirmé
7. Prix/estimations justes (Porsche 959 Super Rare vendue 6 wb alors que le marché SR est ~55 wb). ✅ livré (commits `f93bea8` + `3c60099`), installé et vérifié par compteurs

## État actuel (fin SESSION_01)

- Branche `vibe/import-scripts-f63679` à `3c60099`, poussée. Tout ce qui a été promis est commité, poussé, et installé chez l'utilisateur (compteurs tous conformes).
- `origin/main` a déjà fusionné la PR #1 (`9c74107`) contenant le programme d'audit P0→P3 d'une session parallèle.
- Session parallèle active sur `vibe/ui-harmonisation-caf032` (lanceur amélioré : panneau lancé avant la chaîne, refresh cookie toutes les 90 min, watchdog). L'utilisateur utilise le `demarre_tout.py` de cette branche (vérifié compatible).
- Aucune tâche en cours côté IA ; en attente des observations de l'utilisateur sur les nouveaux prix.

## Contraintes structurelles à retenir

- **Sécurité à opt-ins multiples** : `WIKI_DRY_RUN=0` + `WIKI_ALLOW_WRITES=1` requis pour toute écriture ; `SNIPER_BID_OK=1` et `TREASURY_AUTO=1` sont des opt-ins **dédiés** (défaut 0) que le verrou global ne couvre jamais. Les 4 sont posés dans le `.env` utilisateur.
- **Livraison = zip de branche**, jamais de merge sur main sans validation utilisateur ; messages de commit en français, détaillés, autoporteurs.
- Le sandbox de l'IA peut être réinitialisé (perte de `/tmp` et du clone) : toujours revérifier l'état git avant de reprendre.

---

# ═══════ FICHIER SOURCE : 02_USER_WORKING_PROFILE.md ═══════

# 02_USER_WORKING_PROFILE — Profil de collaboration

Langue : **français** exclusivement (communication, code, commits, logs).

## Communication

- Messages courts, parfois truffés de fautes de frappe (« prb de prix !! estimations !!! ») — le sens doit être déduit du contexte des logs qu'il colle systématiquement.
- **Fournit presque toujours des logs bruts** (PowerShell : `Get-Content xxx.log -Tail N`, `Select-String`, sorties de compteurs) comme preuve de l'état réel. C'est la matière première du diagnostic — les lire attentivement, ils contiennent souvent la cause.
- Niveau technique : utilisateur capable d'exécuter des blocs PowerShell complexes fidèlement, mais ne lit pas le code. Les explications doivent être **en langage jeu/utilisateur** (« plancher 30 wb », « jamais plus de 100 wb réels »), pas en jargon interne.
- Attend des réponses : diagnostic clair (avant/après), bloc d'installation prêt à coller, puis vérifications numériques à recopier. Statut du style « confirmé fonctionnel par l'utilisateur » après chaque livraison.

## Développement

- **Corrections ciblées** : jamais de réécriture. Chaque bug = cause racine identifiée → correctif minimal → test sandbox → commit → livraison.
- **Compatibilité maximale** : il mélange des fichiers de plusieurs branches (il a pris `demarre_tout.py` de `vibe/ui-harmonisation-caf032` avec le reste de `vibe/import-scripts-f63679`) — tout changement doit rester compatible avec les fichiers qu'il n'a pas mis à jour.
- **Sécurité par opt-ins** : respecter strictement le modèle (DRY_RUN, ALLOW_WRITES, opt-ins dédiés SNIPER_BID_OK / TREASURY_AUTO). Ne jamais rendre une écriture active par défaut. [EXPLICITE, doc interne docs/configuration_securite.md]
- Messages de commit : **français, longs, autoporteurs** — décrivent le symptôme vécu chez l'utilisateur, la cause, le fix, et les tests sandbox. Convention établie de fait par toutes les sessions.
- Tests : chaque correctif est validé en **sandbox IA** (bacs `/tmp/ptN`, monkeypatch, assertions PASS/FAIL avec score `n/n`) avant livraison. Ne jamais livrer sans test sandbox.

## Collaboration avec l'IA

- **Autonomie large accordée** : lecture du dépôt, tests, commits, push sur la branche de travail. Aucune validation intermédiaire demandée.
- **Livraison = bloc PowerShell unique** : sauvegardes `.bak_<tag>`, zip codeload de la branche, copie des fichiers modifiés uniquement, `py_compile`, `redemarre_tout.bat` avec restauration automatique en cas d'échec, puis les `Select-String -SimpleMatch` de vérification.
- **Compteurs de marqueurs EXACTS obligatoires** : chaque marqueur doit être compté par grep dans le dépôt AVANT l'envoi. (Erreur déjà commise : des compteurs annoncés faux — ex. « 4 attendus » pour 2 réels — perturbent l'utilisateur ; toujours vérifier.)
- Changer un comportement **sans demande explicite est mal perçu** s'il touche à ses règles : il a refusé un bouton de saisie manuelle d'enchères (« je voulais que le scripte détecte lorqsque je met une carte aux encheres manuelement... c tout »).
- À l'inverse, il peut demander des assouplissements forts (« tous les wb au-dessus de 100 doivent être envoyés, pas grave les doublons » → suppression du verrou anti-doublon). Exécuter sa demande, mais documenter la preuve de sécurité dans le commit.
- Il oublie parfois les opt-ins : quand un robot ne fait rien, **vérifier d'abord les drapeaux `.env`** (cause réelle du drain mort : `TREASURY_AUTO=0`).
- Rappels à lui laisser : accepter les échanges sur `Wikimaster727272` (l'excédent n'arrive réellement que s'il accepte le trade).

## Préférences implicites (qualifiées)

| Préférence | Statut |
|---|---|
| Tout en français, y compris commits et logs | [EXPLICITE, constant] |
| Diagnostic avant/après pédagogique (pourquoi ça cassait, ce qui change) | [CONFIRMÉ, chaque livraison] |
| Vérification numérique post-installation systématique | [CONFIRMÉ, chaque livraison] |
| Plafond 100 wb = règle absolue de son économie de jeu | [EXPLICITE : « il ne faut plus que ca arrive »] |
| Aucune mise en vente d'une carte blacklistée, même acceptée avant | [EXPLICITE, bug signalé] |
| Les prix ne doivent pas dépendre d'enchères trollées | [EXPLICITE, Porsche 959] |
| Pas de fonctionnalité non demandée « en bonus » | [DÉDUIT, refus du bouton manuel] |
| Il accepte les compromis techniques documentés (ex. doublons d'échanges possibles) | [EXPLICITE] |

## Comportements à éviter

- Annoncer des compteurs de marqueurs sans les avoir comptés soi-même.
- Lui faire installer un fichier sans sauvegarde `.bak` ni restauration automatique.
- Laisser un robot en échec silencieux : il colle les logs, s'attend à ce que l'IA repère les anomalies (ex. coupure réseau 13h13, 401 en boucle).
- Répondre en anglais ou livrer un patch à appliquer à la main.

---

# ═══════ FICHIER SOURCE : 03_TECHNICAL_ARCHITECTURE.md ═══════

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

---

# ═══════ FICHIER SOURCE : 04_PROJECT_HISTORY.md ═══════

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

---

# ═══════ FICHIER SOURCE : 05_DECISION_HISTORY.md ═══════

# 05_DECISION_HISTORY — Registre des décisions

Format : Identifiant | Sujet | Décision | Raison | Alternatives rejetées | Conséquences | Statut | Source.
Les décisions remplacées restent listées avec leur relation.

---

**D-01 | Détection des enchères manuelles**
- Décision : détection automatique par écart `sellingCount` > actives bot, puis scan marketplace (import `seller_id == USER_ID`).
- Raison : l'API `/mine` n'expose pas de liste ; l'utilisateur veut une détection passive, pas de saisie.
- Alternative rejetée : bouton de saisie manuelle dans le dashboard — **refusé explicitement par l'utilisateur**.
- Conséquences : dépend d'un scan pages 1-3 (`ending_soon`) ; enchères anciennes non vues par le scan restent invisibles.
- Statut : **ACTIVE**. Source : Phase A, commit `a206517`, message utilisateur verbatim.

**D-02 | Snapshot dashboard à verrou non bloquant**
- Décision : `_STATE` cache, rebuild ≤ 20 s dans un thread, requêtes concurrentes servies avec l'ancien snapshot, snapshot conservé si erreur de build.
- Raison : chaque requête HTTP refaisait ~8 appels site → timeout.
- Alternative rejetée : cache simple TTL sans thread (bloquerait les requêtes pendant le rebuild).
- Statut : **ACTIVE**. Source : Phase C, commit `654ba48`.

**D-03 | Plafond de trésorerie strict à 100 wb (réserve)**
- Décision : `RESERVE=100` configurable (`TRANSFERT_RESERVE`) ; excédent drainé vers `Wikimaster727272` (`9bb6f392`) par POST `/api/trades`.
- Raison : règle économique de l'utilisateur (« je suis sensé en avoir 100 max... il ne faut plus que ca arrive »).
- Statut : **ACTIVE**. Source : Phase D + section trésorerie.

**D-04 | Drain auto = opt-in dédié `TREASURY_AUTO`**
- Décision (session parallèle, héritée) : `TREASURY_AUTO=0` par défaut, même avec écritures autorisées.
- Raison : sécurité — un drain d'argent ne doit jamais être actif par défaut.
- Conséquence vécue : drain mort pendant des heures chez l'utilisateur (log `tresorie_drain_auto_desactive`) jusqu'à l'ajout du drapeau au `.env`. **Leçon : quand un robot « ne fait rien », vérifier les opt-ins d'abord.**
- Statut : **ACTIVE**. Source : `docs/configuration_securite.md`, logs utilisateur 14:03→18:19.

**D-05 | Suppression du verrou anti-doublon de la trésorerie**
- Décision : tout l'excédent au-dessus de 100 est envoyé, même si des échanges précédents attendent l'acceptation ; les `trades_en_attente` ne sont plus qu'un log.
- Raison : demande explicite (« tous les wb au-dessus de 100 doivent être envoyés, pas grave les doublons »).
- Preuve de sécurité documentée : le site déduit les wb à la CRÉATION de l'échange (174 → trade 74 → 100), donc l'excédent courant est réellement disponible ; pas de risque de sur-envoi de l'excédent courant.
- Alternative rejetée : conserver le verrou (contrariait la demande explicite).
- Inconvénient accepté : plusieurs échanges simultanés en attente possible sur `Wikimaster727272` (visuellement des « doublons »).
- Fail-closed conservé : trades illisibles = aucun envoi.
- Statut : **ACTIVE**. Source : commit `cee917b`.

**D-06 | Sonde trésorerie 90 s ± 20 s**
- Décision : remplacer le cycle 4-6 min par 90 s pour que l'excédent parte ~90 s après chaque vente.
- Raison : réactivité du plafond exigée par l'esprit de la règle « jamais plus de 100 ».
- Statut : **ACTIVE**. Source : commit `f8cfb24`.

**D-07 | Auto-récupération 401 sans redémarrage**
- Décision : `auth_ko_recent()` + `recharge_env()` (relit le token du .env ; drapeaux de sécurité figés au démarrage — choix volontaire de sécurité) ; `make_session()` recharge si 401 récent ; chaque robot recrée sa session dans sa boucle (cooldown 2 min).
- Raison : les robots mouraient à vie après expiration du cookie.
- Alternative rejetée : relire aussi les drapeaux à chaud (refusé : un drapeau de sécurité doit être stable sur la vie du process).
- Statut : **ACTIVE**. Source : commit `b35f4a2`.

**D-08 | Sniper : 409 « enchère terminée » = cas normal**
- Décision : traiter le 409 « Cette enchère est terminée » comme `cible_perimee` (info), pas comme une erreur.
- Raison : demande explicite ; c'est un état inévitable (enchère finie entre planification et exécution).
- Statut : **ACTIVE**. Source : Lot 6 / `5444f38`.

**D-09 | Sniper V2 : mise planifiée T-15 s**
- Décision : `tick()` planifie (table `sniper_plan`, aucun POST), `tick_bids()` (boucle 3 s) exécute avec re-vérification complète ; fenêtre de scan min 45 s ; `sniper_seen` écrit après résultat ; garde `mise_max(solde)` (règle : ne pas passer sous le plancher 100).
- Raison : fiabilité du timing + anti double-dépense (sémantique de la session de sécurisation : « une mise bloquée ne consomme pas la cible »).
- Statut : **ACTIVE**. Source : `5444f38` + retouches intégrées.

**D-10 | Double opt-in du sniper (`SNIPER_BID_OK`)**
- Décision (session parallèle, conservée) : `SNIPER_BID_OK=0` par défaut ; le verrou global ne suffit jamais à autoriser les mises.
- Conséquence vécue : le sniper reste en veille log-only tant que l'utilisateur n'a pas `SNIPER_BID_OK=1` (posé depuis).
- Statut : **ACTIVE**. Source : sniper.py lignes 35-37, docs/configuration_securite.md.

**D-11 | Blacklist re-vérifiée au moment de la mise en vente (ID + titre)**
- Décision : deux couches — filtre à la génération des propositions (`candidates`) ET re-vérification dans la boucle des acceptées avant chaque POST ; la re-vérification couvre les **IDs et les titres** (mots ≥ 3 caractères, insensible à la casse, `utf-8-sig`).
- Raison : bug réel (carte « Stéphane Bern » vendue après blacklisage) ; la blacklist de l'utilisateur mélange IDs et titres.
- Inconvénient accepté : un titre générique de ≥ 3 caractères peut sur-filtrer (comportement voulu par l'utilisateur).
- Statut : **ACTIVE**. Source : commits `00baf59` + `f93bea8`.

**D-12 | Planchers de prix absolus par rareté**
- Décision : `RARITY_FLOOR = {"C":5,"PC":10,"R":20,"SR":30,"UR":50,"L":200}` appliqué comme plancher absolu dans `compute_base_price` (même sans donnée marché) ; l'auto-correcteur `rarity_fails ≥ 2` → floor ×0.9 reste le seul mécanisme descendant.
- Raison : Porsche 959 SR vendue 6 wb — inacceptable pour l'utilisateur.
- Alternative rejetée : ne corriger que la cascade d'estimation (insuffisant : l'estimation elle-même pouvait être biaisée par des ventes bon marché auto-alimentées — voir 06 Bugs, « spirale de prix »).
- Inconvénient accepté : une carte sans données peut être sur-prixée → invendue → le ×0.9 la ramène progressivement.
- Statut : **ACTIVE**. Source : commit `f93bea8`.

**D-13 | `ASK_DISCOUNT = 0.85` (ex 0.5)**
- Décision : le niveau « état du marché » de la cascade estime à median × 0.85.
- Raison : 0.5 divisait systématiquement par deux (SR 55 → 27,5).
- Conséquence acceptée : estimation un peu plus haute ⇒ risque invendu ⇒ géré par `rarity_fails`.
- Statut : **ACTIVE**. Source : commit `f93bea8`.

**D-14 | `best_ask` = p25 des enchères solides**
- Décision : cap de concurrence = percentile 25 des `base_amount` actifs après retrait des trolls (< 0.4 × médiane ignorés ; fallback toutes les valeurs).
- Alternative rejetée : MIN simple (suit l'enchère la plus basse du moment — cause directe du bug) ; médiane seule (moins prudent face aux trolls hauts).
- Statut : **ACTIVE**. Source : commit `f93bea8`.

**D-15 | Normalisation de la rareté par codes courts partout**
- Décision : `rarity_code()` appliqué à l'entrée d'`estimate_card`, dans `candidates()` (normalise `card["rarity"]`), aux INSERT `auctions_seen`/`sales_cache` d'`analyse_marche`, et dans tous les `RARITY_FLOOR`/`RARITY_PTS`/`market_state` lookups.
- Raison : preuve utilisateur — `sales_cache` indexé par codes (C/PC/R/SR/UR/L) alors que l'API collection renvoie des libellés (« Super Rare ») ; les lookups rateaient le niveau marché.
- Alternative rejetée : indexer la base par libellés (casserait les données existantes).
- Statut : **ACTIVE** (dernière décision en date). Source : commit `3c60099`.

**D-16 | Livraison par zip de branche + compteurs de marqueurs**
- Décision : bloc PowerShell standard (sauvegardes `.bak_<tag>`, zip codeload, copie des fichiers modifiés uniquement, `py_compile`, `redemarre_tout.bat`, restauration auto) + `Select-String -SimpleMatch` avec compteurs exacts vérifiés par grep avant envoi.
- Raison : raw.githubusercontent en cache chez l'utilisateur ; le zip garantit l'état exact de la branche ; les compteurs prouvent l'installation.
- Erreur corrélée à ne pas répéter : compteurs annoncés faux (3 occurrences documentées dans les sessions précédentes ; « 4 attendus » au lieu de 2 réels pour `recharge_env`/`auth_ko_recent`).
- Statut : **ACTIVE**. Source : pattern constant des livraisons.

**D-17 (remplacée) | Verrou anti-doublon trésorerie**
- Décision initiale (session parallèle) : ne pas ré-envoyer tant qu'un trade est en attente.
- Relation : **remplacée par D-05** à la demande de l'utilisateur, après preuve que la déduction se fait à la création. Conservée ici car sa logique fail-closed (lecture trades) reste en place.
- Statut : **REMPLACÉE**. Source : commits `f8cfb24` → `cee917b`.

**D-18 (envisagée puis abandonnée) | Saisie manuelle des enchères**
- Décision envisagée : bouton dashboard pour déclarer une enchère manuelle.
- Abandonnée : l'utilisateur a refusé (« je voulais que le scripte détecte... c tout ») → remplacée par D-01.
- Statut : **ABANDONNÉE**. Source : Phase A.

---

# ═══════ FICHIER SOURCE : 06_BUGS_AND_SOLUTIONS.md ═══════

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

---

# ═══════ FICHIER SOURCE : 07_CURRENT_STATE.md ═══════

# 07_CURRENT_STATE — État réel actuel (fin SESSION_01)

## Ce qui est terminé, livré ET confirmé par l'utilisateur

| Fonctionnalité | Commit(s) | Confirmation |
|---|---|---|
| Détection enchères manuelles | `a206517` | oui |
| Fix database locked | `1aff227` | oui |
| Snapshot /api/state (dashboard fiable) | `654ba48` | oui (HTTP 200, 189 908 o) |
| Trésorerie auto-réparante | `4f44c47` | oui (drain 252→100) |
| Graphe portefeuille + fil notifications + heures réelles + gains cartes gratuites | `5444f38`/`ecf3ae2`/`9eb75dd` | oui (compteurs conformes) |
| Sniper V2 T-15 s + 409 normal | `5444f38` | installé (compteurs `sniper_plan`=7, `cible_perimee`=4) ; mises réelles : pas encore d'événement observé |
| Auto-récupération 401 | `b35f4a2` | installé (compteurs 2/2/2/2) |
| Sonde trésorerie 90 s + drain sans verrou anti-doublon | `f8cfb24`/`cee917b` | **oui, en production** : drain 174→trade 74→accepté→`tresorie_ok solde=100` en boucle |
| Blacklist re-vérifiée (ID) | `00baf59` | installé (compteur 1) |
| Prix/estimations (3 fixes + planchers + best_ask anti-troll + blacklist par titre) | `f93bea8` | installé, compteurs conformes |
| Normalisation rareté à l'entrée (market_state retrouvé pour les libellés) | `3c60099` | installé, compteurs conformes (rarity_code=3, Normalisation d'entree=1, rarete normalisee=1, rarity_code(a.get=2) |

## État de la branche et des environnements

- `vibe/import-scripts-f63679` = `origin/vibe/import-scripts-f63679` = `3c60099`. Working tree propre.
- Sandbox : clone à jour ; bacs de test `/tmp/pt7` (sniper/panneau), `/tmp/pt10` (`test_prix.py`, **8/8 PASS**).
- `.env` utilisateur : `WIKI_DRY_RUN=0`, `WIKI_ALLOW_WRITES=1`, `TREASURY_AUTO=1`, `SNIPER_BID_OK=1` (tous posés, valeurs secrètes non exportées).
- Lanceur utilisateur : `demarre_tout.py` de `vibe/ui-harmonisation-caf032` (compatible).
- `blacklist.txt` utilisateur : `Stéphane Bern` (UTF-8 valide ; l'affichage CP850 en console est un faux problème).

## Ce qui fonctionne mais n'a pas encore été observé en conditions réelles

- **Nouvelles mises en vente SR à prix correct** (est ~46,8 pour un marché à 55 ; ≥ 30 quoi qu'il arrive) — c'est LA vérification en attente. Les propositions acceptées AVANT l'installation gardent leur ancien prix (à refuser à la main si absurdes).
- Sniper : mise réelle exécutée à T-15 s (`snipe_planifie`), `cible_perimee` en conditions réelles.
- `analyse_marche` : clés auctions_seen/sales_cache désormais toutes en codes courts (les anciennes lignes en libellés éventuels restent telles quelles — pas de migration de données).

## Problèmes ouverts (connus, non urgents)

1. **Appariement des coûts par titre** : `st["couts"]` apparie par `proposals.title` vs titres des notifications — imparfait si homonymes. (Réserve connue de l'utilisateur)
2. **Sniper « get_shape »** : affiner la détection de forme d'enchère — idée en attente, non commencée.
3. **Spirale de prix** (cf. 06 BUG-10 bis) : mitigée par les planchers, cause racine potentielle intacte au niveau card_sales.
4. **Anciennes lignes de rareté** éventuelles en libellés dans auctions_seen (avant `3c60099`) : inoffensif, mais un `SELECT DISTINCT rarity FROM auctions_seen` pourrait le confirmer si un jour `best_ask` semble vide.
5. **Rappel utilisateur récurrent** : accepter les échanges sur `Wikimaster727272`.

## Rien de commitable en suspens

Tous les correctifs de la session sont commités, poussés et installés. Prochaine action = réagir aux observations de l'utilisateur (logs de ventes post-fix).

---

# ═══════ FICHIER SOURCE : 08_ROADMAP.md ═══════

# 08_ROADMAP — Restant, envisagé, abandonné

## En attente immédiate (aucun code à écrire avant retour utilisateur)

1. **Observer les nouveaux prix** dans `ventes_auto.log` : propositions SR avec `est ≈ médiane × 0,85` (source `market(SR,...)`) et mise en vente ≥ 30 wb. Si un prix aberrant réapparaît → demander la ligne de log + titre de carte et remonter la cascade pour CE cas.
2. **Optionnel** : confirmer `SELECT DISTINCT rarity FROM auctions_seen` (homogénéité des clés après `3c60099`) — déjà confirmé pour `sales_cache`.
3. Rappel à l'utilisateur : accepter les échanges sur `Wikimaster727272`.

## Prévus / réservés (exprimés, non urgents)

| Sujet | État | Détail |
|---|---|---|
| Sniper « get_shape » | réservé, non commencé | affiner la détection de forme d'enchère pour améliorer le ciblage. L'utilisateur est au courant, pas de priorité fixée. |
| Appariement des coûts par ID plutôt que par titre | identifié, non planifié | `st["couts"]` apparie `proposals.title` aux titres des notifications (flux_wb) — imparfait en cas d'homonymes. |
| Migration/nettoyage des anciennes raretés en libellés | envisagé, probablement inutile | uniquement si `best_ask` semble ne rien trouver. |

## Idées évoquées mais jamais validées (ne pas implémenter sans demande)

- Migration de la branche vers main (PR) — le flux actuel est l'installation par zip de branche ; aucune demande de merge.
- Dashboard/panneau : tout ce qui était demandé est livré ; ne pas ajouter de fonctionnalités non sollicitées (précédent : bouton de saisie manuelle refusé).

## Abandonné

- Bouton de saisie manuelle d'enchères (D-18) — refus explicite.
- Verrou anti-doublon trésorerie (D-17) — remplacé par la règle « tout l'excédent part ».

## Règle de priorisation

Les demandes de l'utilisateur arrivent par incidents (il colle des logs). La boucle attendue est : diagnostic sur logs → fix minimal → test sandbox → commit+push → bloc PowerShell + compteurs → confirmation. Ne pas entamer les items « réservés » sans qu'il les rappelle.

---

# ═══════ FICHIER SOURCE : 09_IMPLICIT_KNOWLEDGE.md ═══════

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

---

# ═══════ FICHIER SOURCE : 10_UPDATE_PROMPT_AUDIT.md ═══════

# 10_UPDATE_PROMPT_AUDIT — Audit des documents de mise à jour / continuité retrouvés

## Ce qui a été retrouvé

Aucun « prompt de mise à jour » au sens strict (document destiné à une IA) n'existe **dans le dépôt**. En revanche, trois catégories de documents de continuité ont été trouvées et auditées :

### 1. Les résumés de session structurés (dans le contexte de conversation)
- **Rôle** : ce sont les anciens « prompts de mise à jour » de fait — chaque session a ouvert avec un résumé structuré (objectifs, chronologie, contexte technique, fichiers, travail actif, prochaine étape). C'est le format de continuité réellement utilisé par cette collaboration.
- **Apport** : ils ont servi de source primaire pour 04/05/06.
- **Pertinence** : toujours pertinents ; le présent dossier les remplace et les prolonge.
- **Éléments obsolètes à l'intérieur** : les « prochaine étape immédiate » des résumés anciens sont dépassés (ex. « finir le rebase Lot 6 », « faire passer le test 5 points » — faits depuis). Les prévisions de compteurs erronées qu'ils contiennent (4 attendus pour recharge_env/auth_ko_recent ; « 2 attendus » pour Notifications du site alors que la réalité était 3 puis corrigée à 2) ne doivent PAS être recopiées comme vérité.
- **Copie documentaire** : intégrés et sourcés dans 04_PROJECT_HISTORY.md et 11_SOURCE_REGISTER.md.

### 2. docs/rapport_final.md (dans le dépôt, session parallèle de sécurisation)
- **Rôle** : rapport final de l'audit P0→P3 (14 anomalies, corrections, tests, installation, retour arrière).
- **Pertinence** : VALIDÉ et à jour pour la sécurité ; décrit l'état après `77edb15`. Toutes ses règles (verrou central, opt-ins dédiés, anti-rejeu, stop.txt, liste blanche) sont toujours actives.
- **Obsolète partiellement** : ne connaît ni le Lot 6 (sniper V2, notifications), ni la trésorerie sans verrou anti-doublon (cee917b contredit la ligne « trades en attente vérifiés fail-closed » — la lecture reste fail-closed mais l'envoi n'est plus bloqué), ni les fixs prix (`f93bea8`/`3c60099`). Sa table AUD-12 décrit l'ancien comportement de la trésorerie.

### 3. docs/configuration_securite.md (dans le dépôt)
- **Rôle** : référence des verrous et opt-ins.
- **Pertinence** : VALIDÉ, à jour sur les drapeaux (SNIPER_BID_OK=0, TREASURY_AUTO=0, AUTO_LISTE=0, stop.txt, PIN, liste blanche).
- **Nuance** : le tableau des opt-ins reste exact ; seule la sémantique de `TREASURY_AUTO` a évolué (envoi même si trades en attente — cf. D-05).

## Recommandations

1. Conserver les deux docs du dépôt tels quels (ne pas les réécrire dans cette migration) ; toute future modification de la sémantique trésorerie/sniper devrait y être répercutée par un commit dédié.
2. Continuer le format « résumé structuré en tête de session » — il a fait ses preuves ; ce dossier en est la version consolidée.
3. Si un prompt de mise à jour formel est un jour créé, l'ajouter à cet audit.

---

# ═══════ FICHIER SOURCE : 11_SOURCE_REGISTER.md ═══════

# 11_SOURCE_REGISTER — Sources consultées, limites

## Sources effectivement consultées pendant cette extraction

| Source | Accès | Ce qui en a été tiré |
|---|---|---|
| Historique de conversation (messages utilisateur récents + réponses IA) | direct | Phases 401/trésorerie/blacklist/prix verbatim ; blocs PowerShell ; logs utilisateur |
| Résumés de session structurés inclus au début du contexte | direct | Phases A-D, Lot 6, contexte technique, décisions anciennes (pas de verbatim) |
| Dépôt `/workspace/github__Backlight4252__Wikimaster-hack` (branche `vibe/import-scripts-f63679` @ `3c60099`) | direct, VÉRIFIÉ | Architecture, constantes, fonctions, schéma DB, git log complet, diff des commits de session |
| `git log` des branches `origin/main`, `origin/vibe/ui-harmonisation-caf032` | direct | Historique des sessions parallèles |
| `docs/rapport_final.md`, `docs/configuration_securite.md`, `README.md`, `blacklist.txt` | direct | Programme d'audit, règles de sécurité, présentation officielle |
| `tests/test_securite.py`, `docs/schema_bot_db.sql` | listés (non lus intégralement dans cette extraction) | Existence et rôle |
| Bacs de test `/tmp/pt7`…`/tmp/pt10` | direct | Tests réalisés, état `/tmp/pt10/test_prix.py` 8/8 |

## Sources NON accessibles (limites explicites)

- **La machine Windows de l'utilisateur** (`C:\Users\utilisateur\wikimasters-bot`) : `bot.db` réel, `.env` (valeurs), logs actuels, `redemarre_tout.bat` réel. Tout ce qui les concerne vient de logs collés par l'utilisateur.
- **Le site WikiMasters en direct** : aucun appel API n'a été fait pendant l'extraction ; les « faits API » sont ceux établis expérimentalement au fil des sessions (voir 03).
- **Les messages les plus anciens de la collaboration** : disponibles uniquement sous forme de résumés structurés, pas en verbatim. Les citations entre guillemets de la Phase A et du Lot 6 proviennent de ces résumés (fiables mais non vérifiables caractère par caractère).
- **Le contenu intégral du `.env` utilisateur** : protégé volontairement (`[SECRET_NON_EXPORTÉ]`) ; les drapeaux actifs sont déduits des logs (`auto=True writes=ON`, `SNIPER_BID_OK=1` ajouté par commande observée).
- **L'identifiant du compte principal** de l'utilisateur : jamais partagé ; seule la destination du drain (`Wikimaster727272`, id `9bb6f392`) est connue.

## Qualification globale des affirmations

- Architecture, constantes, fonctions, schéma, commits : **VÉRIFIÉ** (dépôt).
- Faits API site, chronologie récente, logs : **EXPLICITE** (messages utilisateur / commits).
- Phases anciennes (A-D, Lot 6) : **EXPLICITE via résumés** (non verbatim).
- « Ce qui marche mais pas encore observé » (nouvelles mises en vente, mises sniper réelles) : **INCERTAIN/EN ATTENTE**.
- Spirale de prix (cause racine card_sales) : **HYPOTHÈSE (DÉDUIT)**.
- Dates/horodatages : ceux de la machine utilisateur (2026-12-03) — **EXPLICITE**.

---

# ═══════ FICHIER SOURCE : 12_HANDOVER_PROMPT.md ═══════

# 12_HANDOVER_PROMPT — Prompt de reprise autonome

Copie intégralement ce qui suit dans une nouvelle IA (ChatGPT, Claude, Gemini, Mistral...), avec le dossier CONTEXT_MIGRATION/SESSION_01/ accessible.

---

## CONTEXTE

Tu prends la suite du développement du projet **Wikimaster-hack** : une suite de robots (Python, stdlib + requests) qui arbitre le jeu WikiMasters (www.wiki-masters.com) pour un utilisateur francophone sous Windows (`C:\Users\utilisateur\wikimasters-bot`). Le code vit sur GitHub `Backlight4252/Wikimaster-hack`, branche de travail `vibe/import-scripts-f63679`. Un dossier de migration de contexte `CONTEXT_MIGRATION/SESSION_01/` documente tout : lis-le AVANT toute action.

## INSTRUCTIONS

1. **Lis d'abord**, dans l'ordre : `00_INDEX.md`, `01_SESSION_OVERVIEW.md`, `03_TECHNICAL_ARCHITECTURE.md`, `07_CURRENT_STATE.md`, `08_ROADMAP.md`. Consulte `05_DECISION_HISTORY.md`, `06_BUGS_AND_SOLUTIONS.md`, `09_IMPLICIT_KNOWLEDGE.md` avant toute modification de code. Garde `02_USER_WORKING_PROFILE.md` en tête pour chaque réponse.

2. **Comprends avant de modifier.** Vérifie l'état réel des fichiers que tu as sous la main (`git log`, `git status`, lecture des modules). Distingue ce qui est documenté comme historique de ce qui décrit l'état actuel : la branche doit être à `3c60099` (ou au-delà si d'autres sessions ont poussé — fais `git fetch` d'abord, des sessions parallèles poussent sur la même branche).

3. **Respecte les décisions actives** du registre 05, en particulier :
   - Plafond de trésorerie 100 wb strict, excédent drainé vers `Wikimaster727272` sans verrou anti-doublon (D-03/05) ;
   - Planchers de prix absolus par rareté (SR ≥ 30, UR ≥ 50, L ≥ 200) avec `rarity_code()` pour normaliser les libellés (D-12/15) ;
   - Blacklist re-vérifiée (ID + titre) avant chaque mise en vente (D-11) ;
   - Opt-ins de sécurité dédiés : ne jamais rendre une écriture active par défaut (D-04/10) ;
   - Détection d'enchères manuelles passive — pas de bouton de saisie (D-01/D-18).

4. **Ne réintroduis aucune solution rejetée** sans justification nouvelle : MIN pour `best_ask`, `ASK_DISCOUNT=0.5`, verrou anti-doublon trésorerie, saisie manuelle d'enchères. Voir 06 pour les bugs déjà résolus et leurs causes.

5. **Respecte la façon de travailler de l'utilisateur** (02) : tout en français ; corrections ciblées testées en sandbox avant livraison ; livraison = bloc PowerShell (sauvegardes `.bak_<tag>`, zip `codeload.github.com` de la branche, copie des fichiers modifiés, `py_compile`, `redemarre_tout.bat` avec restauration auto) ; puis des `Select-String -SimpleMatch` de vérification avec des **compteurs EXACTS comptés par toi au préalable** (erreur déjà commise : ne recommence pas).

6. **Signale les informations manquantes** plutôt que d'inventer : tu n'as pas accès à la machine de l'utilisateur, au `.env` réel, ni au site en direct. Les logs que l'utilisateur colle sont ta source de vérité sur la production. Quand un robot « ne fait rien », vérifie d'abord les drapeaux `.env` (TREASURY_AUTO, SNIPER_BID_OK, AUTO_LISTE, WIKI_ALLOW_WRITES, WIKI_DRY_RUN) — cause réelle d'une panne passée.

7. **Demande une clarification uniquement si nécessaire** — l'utilisateur a accordé une large autonomie ; prends les initiatives techniques ordinaires (tests, commits, push sur la branche de travail) sans lui demander confirmation, mais ne pousse jamais sur main et n'ouvre pas de PR sans demande.

8. **Reprends le développement à partir de l'état documenté** (07/08) : tout est livré et confirmé à la date de migration ; l'attente porte sur les observations de l'utilisateur concernant les nouveaux prix Super Rare dans `ventes_auto.log` (attendu : est ≈ médiane × 0,85, mise en vente ≥ 30 wb). Les items réservés (sniper « get_shape », appariement des coûts par ID) ne se lancent que s'il les rappelle.

## RÈGLES TECHNIQUES NON NÉGOCIABLES

- Toute écriture distante via `wiki_api.api_post`/`api_delete` (garde centrale) ; jamais de `requests.post` direct dans un robot.
- Raretés : toujours normaliser via `rarity_code()` avant tout lookup base (`market_state`, `RARITY_FLOOR`, `RARITY_PTS`, `best_ask`).
- Après toute modification du JS embarqué (`PAGE` dans panneau.py) : valider la syntaxe JS extrait (node --check) — le dashboard meurt sinon.
- Tests sandbox : dir frais par suite, copier `modele_prix2.py` avec `wiki_api.py`, `rm -f bot.db` avant rerun ; `connect_db()` crée le schéma (pas de `ensure_tables` dans wiki_api).
- Messages de commit : français, détaillés, autoporteurs (symptôme → cause → fix → tests).
- L'utilisateur installe par zip de branche : liste explicitement chaque fichier modifié dans le bloc de copie.

## ÉTAT DE DÉPART ATTENDU

Branche `vibe/import-scripts-f63679` à `3c60099` minimum, working tree propre, tous les compteurs d'installation confirmés chez l'utilisateur. Prochain événement probable : l'utilisateur colle des logs (ventes, sniper, trésorerie) — diagnostique à partir de 06/09 avant toute hypothèse.

---

# ═══════ FICHIER SOURCE : 13_EXTRACTION_AUDIT.md ═══════

# 13_EXTRACTION_AUDIT — Contrôle qualité

## Vérifications effectuées

| Contrôle | Résultat |
|---|---|
| Sources accessibles examinées (conversation, dépôt, branches, docs, bacs de test) | ✅ (limites documentées en 11) |
| Historique non réduit à un résumé superficiel | ✅ 04 couvre les 9 phases + sous-événements (incrustation PAGE, coupure réseau, erreurs de compteurs) |
| Décisions conservées, y compris remplacées/abandonnées | ✅ 17 décisions (D-17 remplacée, D-18 abandonnée conservées) |
| Alternatives rejetées documentées avec raisons | ✅ 05 (chaque entrée) |
| Bugs résolus ET non résolus présents | ✅ 06 (BUG-10 bis = non résolu, mitigé) |
| Erreurs de l'IA documentées | ✅ 06 (7 erreurs types) |
| Préférences utilisateur qualifiées (explicite/confirmé/déduit/incertain) | ✅ 02 (tableau) |
| Cohérence technique avec les fichiers | ✅ constantes et fonctions recopiées depuis le dépôt au commit `3c60099` (SNIPER_*, LOOP_EVERY, RARITY_FLOOR, ASK_DISCOUNT, best_ask, compute_base_price, connect_db, ensure_sales_tables) |
| Projets futurs ≠ réalisations actuelles | ✅ 07 (livré/confirmé) vs 08 (réservé/envisagé/abandonné) |
| Contradictions signalées | ✅ (rapport_final.md AUD-12 vs D-05 ; prévisions de compteurs des résumés vs réalité — documentés en 10) |
| Informations sensibles protégées | ✅ aucun token/cookie/mot de passe ; `.env` = noms de variables + rôle seulement ; id de compte secondaire uniquement (public dans les logs partagés par l'utilisateur) |
| Projet original non modifié | ✅ aucun fichier du dépôt touché pendant l'extraction (les commits 3c60099/f93bea8 antérieurs relèvent du travail de session, pas de la migration) |
| Prompt de reprise autonome | ✅ 12 (aucune dépendance Mistral ; instructions numérotées ; état de départ attendu spécifié) |
| Liens internes | ✅ chaque document référence les autres par nom de fichier + identifiants (D-xx, BUG-xx) |

## Test de reprise à froid (réalisé)

Une IA ne découvrant que ce dossier peut :
- Comprendre le projet et son utilisateur : ✅ (01, 02)
- Expliquer les décisions importantes et pourquoi certaines ont été remplacées : ✅ (05, dont D-05/D-17/D-18)
- Retrouver les fichiers à modifier et leurs pièges : ✅ (03, 09 — chemins, fonctions, constantes, dépendances)
- Identifier les prochaines tâches et leur priorité : ✅ (08 — rien d'actif, attente d'observations)
- Éviter les erreurs déjà rencontrées : ✅ (06 — bugs produit + erreurs d'IA + pièges d'environnement)
- Respecter la façon de travailler de l'utilisateur : ✅ (02, 12 §5)

## Informations manquantes / incertaines (déclarées, pas comblées)

1. Contenu verbatim des premiers échanges (résumés seulement) — 11.
2. Valeurs du `.env` utilisateur (volontairement non exportées) — 11.
3. Question ouverte : existence éventuelle de lignes de rareté en libellés dans `auctions_seen` (avant 3c60099) — inoffensif supposé, vérification optionnelle notée en 07 §4.
4. Cause racine possible de la spirale de prix au niveau card_sales — hypothèse non confirmée, 06 BUG-10 bis.
5. Date absolue des phases antérieures (seul le 2026-12-03 machine est attesté).

## Couverture des sources

- Conversation : phases A→fin couvertes ; les segments non verbatim sont sourcés « résumés de session ».
- Dépôt : modules principaux lus (wiki_api, ventes_auto, sniper, tresorie, panneau partiellement, analyse_marche, docs, README, gitignore, blacklist) ; modules secondaires listés non lus (dashboard.py, backtest_prix.py, flip_scan.py, etc. — leur rôle est documenté via README, jugé suffisant car non touchés par la session).

## Contrôle de contenu réel (passé après rédaction, sur demande utilisateur)

| Contrôle exécuté | Résultat |
|---|---|
| D-01…D-18 tous présents dans 05 | ✅ (grep -o, 18 identifiants uniques) |
| BUG-01…BUG-10 + BUG-10 bis présents dans 06 | ✅ (grep -oE) |
| Citations utilisateur verbatim présentes (refus bouton manuel, « pas grave les doublons », « il ne faut plus que ca arrive », « prb de prix ») | ✅ (grep -c ≥ 1 dans 02/04/05) |
| 21 SHA de commits cités vérifiés dans git | ✅ 20/21 après unshallow (76 commits) — **`4324635` inexistant** : SHA pré-rebase du Lot 6, réécrit ; 04 corrigé avec note de vérification |
| Constantes/modules annoncés dans 03 vs dépôt | ✅ (tailles en lignes et valeurs recopiées de `wc -l`/lecture directe au moment de la rédaction ; branche inchangée depuis, `3c60099`) |
| Dépôt original non modifié par la migration | ✅ (`git status` propre ; le seul changement = `git fetch --unshallow` qui enrichit l'historique local sans toucher aux fichiers) |

**Artefacts historiques préservés** : voir `14_ARTIFACTS/` (script de test 8/8 + sa sortie, journal complet des commits de la branche, blocs d'installation PowerShell de la session).

## Réponse explicite à la question de source

**L'extraction a été réalisée à partir du contexte conversationnel encore accessible, PAS d'un historique verbatim complet.** Précisément :
- les messages récents de l'utilisateur (installations, logs trésorerie/blacklist/prix) : **verbatim** ;
- les phases anciennes (A-D, Lot 6, réponses IA associées) : **résumés de session structurés** inclus au début du contexte — fiables mais non vérifiables caractère par caractère ; les citations entre guillemets de ces phases proviennent des résumés ;
- le dépôt git : source **VÉRIFIÉE** (et désormais non-shallow, ce qui a permis de valider les SHA cités).

## Bilan honnête de complétude

- **Complet** pour : tout ce qui a été fait, décidé, testé, livré et confirmé dans la session ; l'architecture vérifiable dans le dépôt.
- **Partiel** pour : la micro-chronologie antérieure aux résumés (reconstituée par effets/commits).
- **Volontairement exclu** : secrets, valeurs de tokens, contenu complet du `.env`.

Qualité estimée : suffisante pour une reprise technique réelle sans accès à la conversation d'origine, à condition de respecter l'ordre de lecture de 00_INDEX et les règles de 12.

---

# ═══════ FICHIER SOURCE : 14_ARTIFACTS/blocs_installation_session01.md ═══════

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

---

# ═══════ ARTEFACTS (contenu intégral) ═══════

## test_prix_sortie_8sur8.log (sortie réelle du test sandbox)
```
PASS  1 best_ask anti-troll (50 attendu, avant : 6) obtenu=50.0
PASS  2 estimate market_state libelle->code SR (46.8 attendu) obtenu=46.8 source=market(SR,shiny=0,n=8)
[20:28:39] collection_scan cartes=1 pages=1
PASS  2bis candidates normalise 'Super Rare'->'SR' obtenu=SR
PASS  3 floor Super Rare=30 (avant : 5) obtenu=30/floor
PASS  4 base_price est=7 -> >=30 obtenu=30
PASS  5 base_price est=46.75 -> 30..50 obtenu=47
[20:28:39] listing_skip card=berncard note=carte blacklistee depuis son acceptation : retiree de la file, pas de mise en vente
[20:28:39] collection_scan cartes=0 pages=1
PASS  6 blacklist par titre -> refusee, aucun POST status=refusee posts_list=0
[20:28:39] collection_scan cartes=0 pages=1
PASS  6bis carte normale -> listee status=listed posts_list=1
RESULTAT : 8/8
```

## journal_commits_branche.txt (40 derniers commits de la branche)
```
3c60099 2026-12-03 Rareté : normalisation a l ENTREE des fonctions (complement du fix precedent, revele par la base de l utilisateur : SELECT DISTINCT rarity FROM sales_cache rend C/PC/R/SR/UR/L = codes courts, donc sales_cache et market_state sont indexes par codes, alors que l API collection renvoie des libelles "Super Rare"). Consequence : l estimation d une carte de la collection ratait le niveau 2 (etat du marche, cles SR) et tombait directement au plancher. Desormais rarity_code() est applique : a l entree de estimate_card (les 5 niveaux de la cascade cherchent tous avec le code), dans candidates() de ventes_auto (rarete des cartes collection normalisee avant best_ask/market_floor/rarity_liq/proposals) et aux INSERT auctions_seen/sales_cache d analyse_marche (cles homogenes codes courts). Teste sandbox 8/8 : estimate_card("Super Rare") trouve market_state cle "SR" -> 46.8, candidates normalise Super Rare -> SR, planchers et blacklist intacts
f93bea8 2026-12-03 Prix/estimations : la Porsche 959 Super Rare etait partie 6 wb avec un marche a ~55, trois causes combinees, toutes corrigees. 1) RARITY_FLOOR est indexe par code court (C/PC/R/SR/UR/L) mais la base stocke les libelles du site ("Super Rare") : le plancher de secours tombait sur le defaut 5 wb au lieu de 30 pour une Super Rare. Ajout de RARITY_ALIAS + rarity_code() qui normalise tout libelle ("Super Rare", "super-rare", "Super Rare "...) vers le code court ; utilise dans le plancher de estimate_card, dans compute_base_price (plancher absolu par rarete applique meme sans donnee marche : aucune SR ne peut plus partir sous 30 wb, UR sous 50, L sous 200) et dans potential_score d analyse_marche (RARITY_PTS). 2) ASK_DISCOUNT 0.5 -> 0.85 : le niveau "etat du marche" de la cascade divisait la mediane par deux, une SR a 55 etait estimee 27.5. 3) best_ask ne prenait plus le MIN des encheres actives (une seule enchere troll a 6 wb tirait tous les prix vers le bas) : desormais p25 des prix de depart apres retrait des trolls (< 0.4 x mediane ignores). File de vente : la re-verification blacklist couvre maintenant les TITRES et plus seulement les IDs (blacklist.txt utilisateur contient "Stephane Bern", un titre) : le SELECT des acceptees ramene title, mots de 3+ caracteres de la blacklist sont cherches dans le titre, carte refusee + listing_skip avant tout POST. Teste sandbox 7/7 : best_ask [6,50,60,70] -> 50, estimate market_state 55 -> 46.8, plancher "Super Rare" -> 30, base_price est=7 -> 30, base_price est=46.75 -> 47, proposition titre "Stephane Bern" blacklistee -> refusee sans POST, carte normale -> listee
00baf59 2026-12-03 Blacklist : elle n'etait verifiee qu'a la GENERATION des propositions, pas au moment de la mise en vente. Une carte acceptee dans la file AVANT d'etre blacklistee etait quand meme listee et vendue (vue chez l'utilisateur : une carte blacklistee vendue). Desormais la file des acceptees re-verifie la blacklist juste avant chaque POST : carte blacklistee -> proposition passee en refusee, listing_skip 'carte blacklistee depuis son acceptation', aucune mise en vente. Les autres cartes continuent normalement. Teste sandbox : blacklistee -> refusee + aucun POST, carte normale -> listee
cee917b 2026-12-03 Tresorie : suppression du verrou anti-doublon (demande utilisateur : tout l excedent au-dessus de 100 doit partir, meme si des echanges precedents attendent l acceptation). Preuve de securite : le site deduit les wb a la CREATION de l echange (solde 174 -> trade 74 -> solde relu 100, aucun drain_sans_effet), donc l excedent courant est toujours reellement disponible et plusieurs echanges en attente ne peuvent pas sur-envoyer. La lecture des trades reste fail-closed (illisible = aucun envoi) ; le log trades_en_attente trace juste les echanges pendants. Teste sandbox : trade en attente + excedent -> envoi quand meme, doublons acceptes, fail-closed conserve, solde a la reserve -> rien
f8cfb24 2026-12-03 Tresorie : sonde toutes les 90 s (+/-20 s) au lieu de 4-6 min, pour que l excedent parte ~90 s apres chaque vente reussie au lieu de rester jusqu a 6 min ; trade_en_cours logge desormais solde+excedent et explique que l envoi attend l ACCEPTATION de l echange par le compte cible (cause n1 de drain bloque : trades non acceptes sur Wikimaster727272). Rappel comportement : 3 opt-ins requis (WIKI_DRY_RUN=0, WIKI_ALLOW_WRITES=1, TREASURY_AUTO=1). Teste sandbox : excedent 5 envoye payload wb=5, solde=reserve aucun envoi, trade en attente bloqué, fail-closed si illisible, observation seule sans TREASURY_AUTO
b35f4a2 2026-12-03 Session expiree (401) : les robots ne recuperaient JAMAIS tout seuls. Le token etait lu une seule fois au demarrage du process : apres refresh_cookie.py, tous les robots continuaient de boucler sur session_ko/session_expired jusqu a un redemarrage manuel (vu chez l utilisateur sur le sniper : session_failed 401 toutes les 2 min). Desormais : wiki_api auth_ko_recent() memorise le dernier 401 et recharge_env() relit le WIKI_AUTH_TOKEN du .env (drapeaux de securite DRY_RUN/ALLOW_WRITES/SNIPER_BID_OK figes au demarrage) ; make_session() recharge le token si un 401 est recent ; sniper, ventes_auto et packs_auto recreeent leur session dans leur boucle (cooldown 2 min) au lieu de tourner a vide ; analyse_marche recree sa session au lieu de s arreter. Teste sandbox : fenetre 401, recharge_env token change/inchange avec drapeaux intacts, make_session au nouveau token, regression sniper 6/6
9eb75dd 2026-12-03 Repli age de reconcile_listings : il archivait une enchere 'expire' des la PREMIERE verification de detail non concluante (None = indistinguables panne reseau / 429 / 401 / 404). Or lors d une coupure reseau (vue chez l utilisateur 13h13-13h14 : Max retries exceeded sur my-collection, mine, wikibidous) une enchere active et deja vieille pouvait etre archivee a tort. Desormais le repli age n archive qu apres 3 verifications detail consecutives sans statut fiable (compteur _absent_compt remis a zero des qu un statut revient) ; les statuts serveur (settled, settled_sold, autre) restent archives immediatement. Teste sandbox : reseau HS -> 3 passes avant archivage, settled -> expire, settled_sold -> vendu final=15, active intact, compteur remis a zero
ecf3ae2 2026-12-03 Retrait d un fragment du message de commit incruste par erreur dans la chaine PAGE (branche acc de l onglet a valider) : le JavaScript servi etait casse (erreur de syntaxe -> dashboard mort). La syntaxe JS de la page est desormais validee apres extraction (node --check) ; appel spark() en fin de branche portefeuille verifie present
5444f38 2026-12-03 Lot 6 correctifs dashboard + sniper. 1) Graphique invisible : spark() n etait jamais appelee apres le rendu de l onglet portefeuille (seulement sur resize) -> canvas vide ; appelee au rendu. 2) Fil Notifications du site dans la page d accueil (st.notifs existait mais n etait jamais affiche) + heure du site (quand=created_at, convertie en heure locale) au lieu de l heure de traitement. 3) Gain prevu file acceptee : estimation - prix d achat (flux_wb achat non consomme) ; cartes gratuites (paquets) = estimation entiere. 4) Sniper V2 : mise PLANIFIEE 15 s avant la fin (sniper_plan, boucle 3 s), re-verifiee a T (statut, temps restant > 8 s, surenchere recalculee, marge, plafond) ; 409 'enchere terminee' traite en cible_perimee au lieu d une erreur ; scan min 45 s pour laisser la place au plan. Teste sandbox : sniper 6/6, panneau gain_realise + couts + page servie, conversion horaire verifiee en TZ Paris
50694b3 2026-12-03 Lanceur : log explicite apres la chaine initiale (nombre de processus pythonw attendu) ; ligne env dupliquee supprimee
889237a 2026-12-03 Test verrou : independant du .env local (coherence double verrou verifiee au lieu de DRY_RUN force True) ; valide sur machine avec WIKI_DRY_RUN=0
a3b89fb 2026-12-03 Seconde passe P2/P3 de l'audit : AUD-15/16/19/21/23/24/25/26/27/28/29/32
4a4372c 2026-12-02 Rapport final : bilan par phase, tests, risques residuels, installation et retour arriere
77edb15 2026-12-02 Securisation P0-P4 : verrou d'ecriture central, anti-rejeu, opt-in sniper/tresorie, donnees fiables
4f44c47 2026-12-02 Fix tresorerie : le plafond 100 wb pouvait rester inenforce. 1) tresorie.py ne recreeait JAMAIS sa session : cookie expire -> solde indisponible a chaque tick et plus aucun drain tant que le lanceur ne redemarre pas le process (ce qu il ne fait pas car le process ne meurt pas). Desormais le main recree la session des que le solde est indisponible, et un drain_sans_effet est logge si le solde reste au-dessus de la reserve apres envoi (echange en attente d acceptance sur le compte cible). 2) demarre_tout.py abandonnait definitivement un robot apres 3 crashes : passage en relance lente toutes les 10 min au lieu de l abandon, pour que le plafond se reenforce toujours. Teste sandbox : drain 152->100, aucun envoi sous la reserve, session recreee apres solde indisponible
654ba48 2026-12-02 Fix dashboard vide : /api/state reconstruisait TOUT (reconcile + balance + sync_ventes = ~8 appels site x human_sleep 1.5-4 s) a CHAQUE requete navigateur -> des que le site ralentissait (ou 429 avec sleep 60 s) compute_state dépassait 15-40 s et le dashboard restait vide. Desormais snapshot en cache servi instantanement, rebuild en arriere-plan au max toutes les 20 s (verrou non bloquant : les requetes concurrentes servent l ancien snapshot), thread de rafraichissement demarre avec le panneau, ancien snapshot conserve si le build echoue. Teste sandbox : cache instantane, rebuild unique sous 4 requetes concurrentes, snapshot conserve si site HS, build reel complet
a206517 2026-12-02 Correction x4 : le panneau archivait des encheres actives du serveur (faux sale_settled expire) et n importait pas les manuelles deja vues. Desormais : statut serveur autre que active (settled, settled_sold) -> archive (vendu si final_price, sinon expire) ; active -> touche ; pas de statut -> repli age. Import manu : INSERT OR REPLACE + filtre sur status actif seulement. Teste sandbox : import manu (prix+duree, pas de doublon), settled->expire, settled_sold->vendu, active intact, absence serveur->repli age
1aff227 2026-12-02 Fix 'database is locked' : connect_db executait UPDATE sales_cache SET source='live' a CHAQUE connexion ; en periode de contention (5 robots + panneau sur bot.db) l ecriture echouait (SQLITE_BUSY) et remontait jusqu'a compute_state -> /api/state 500 -> dashboard vide. commit() apres la lecture + try/except autour de l UPDATE de maintenance (idempotent, rattrape a la connexion suivante). Teste sandbox : connect_db ne leve plus avec un verrou concurrent tenu
162c276 2026-12-02 Diagnostic : /api/state et reconcile_listings ne meurent plus en silence - traceback logge (state_erreur / reconcile_erreur dans panneau.log) et JSON d erreur 500 renvoye. La zone principale vide du dashboard avait une cause invisible jusqu'ici
4e69b8e 2026-12-02 Fix detection encheres manuelles : /api/marketplace/mine ne renvoie PLUS la liste 'selling' (seulement sellingCount) -> l import via mine['selling'] ne voyait rien. Nouvelle logique : si sellingCount > enchere bot actives, scan du flux /api/marketplace (pages 1-3, sort=ending_soon, comme le sniper) et import des encheres status=active avec seller_id=USER_ID absentes de listings (prix base_amount/starting_price/price, duree restante depuis end_at). Zero requete supplementaire quand aucune enchere manuelle. Teste sandbox : import multi-pages, prix+duree, pas de doublon, bot intact
787bb71 2026-12-02 Detection des encheres creees manuellement sur le site : reconcile_listings importe toute enchere presente dans /api/marketplace/mine 'selling' mais absente de la table listings (GET detail : card_id direct ou imbrique, prix de depart, dates -> duree), l'insere en status='active' -> apparait dans l onglet Ventes en cours, suivie/soldee/archivee comme les autres (listing_importe logge et traduit). Revert du formulaire de vente manuelle (mauvaise comprehension). Teste sandbox : 2 formats importes, pas de doublon au 2e passage
444b11e 2026-12-02 Revert "Vente manuelle depuis le panneau : formulaire dans le hero du Portefeuille (titre + prix) -> POST /api/vente_manuelle, insere dans ventes_site + flux_wb (type vente) -> comptee dans le Gain realise (prix entier si aucun achat FIFO apparie), visible dans Ventes terminees, proposals passe a sold si le titre correspond, loggee (event vente_manuelle traduit). Auto-refresh suspendu pendant la frappe dans un champ du dashboard (busy etendu aux INPUT) pour ne pas perdre le formulaire. Teste sandbox : ok, erreurs titre/prix gerees, gain_realise et vendues a jour"
bde9bd7 2026-12-02 Vente manuelle depuis le panneau : formulaire dans le hero du Portefeuille (titre + prix) -> POST /api/vente_manuelle, insere dans ventes_site + flux_wb (type vente) -> comptee dans le Gain realise (prix entier si aucun achat FIFO apparie), visible dans Ventes terminees, proposals passe a sold si le titre correspond, loggee (event vente_manuelle traduit). Auto-refresh suspendu pendant la frappe dans un champ du dashboard (busy etendu aux INPUT) pour ne pas perdre le formulaire. Teste sandbox : ok, erreurs titre/prix gerees, gain_realise et vendues a jour
1e68ad6 2026-12-02 Fix critique : le patch v13 hero contenait un \n litteral (backslash+n) entre deux chaines JS -> SyntaxError -> PLUS AUCUN JS ne tournait (PIN inoperant, dashboard mort). Vrai saut de ligne retabli + quotes JS propres. Robustesse : _ensure ajoute les colonnes source/category a collection_analytics si absentes (crash 'no such column: source' si le panneau cree la table avant analyse_marche). Bandeau v13. Verifie sandbox : login 200, /api/state 200, node --check OK
9d55061 2026-12-02 Captcha : episode memorise 15 min via captcha_vu.flag -> un redemarrage ne re-POSTe plus pendant un captcha actif (avant : chaque restart resetait la pause et provoquait un 403 immediat). Au demarrage, si captcha_vu.flag < 15 min, la pause est restauree et loggee captcha_persiste. Tests 14/14
c1387ea 2026-12-02 Tresorie : cycle 10 min -> 4 min (l excedent part au plus 5-6 min apres avoir depasse la reserve, au lieu de 10-12)
5fbc91b 2026-12-02 Compteur 'Gain réalisé' sur le Portefeuille : somme des reventes moins le prix d'achat des cartes revendues (notifications marketplace_auction_won appariées FIFO par titre, pertes incluses) ; cartes issues de paquets/échanges comptent au prix de vente entier (coût nul). Table flux_wb alimentée par les notifications achat+vente
cf11816 2026-12-02 Slots : le tick liste jusqu'a 5 cartes (avant LIMIT 3 -> 3/5 visibles). Relance captcha : pause ramenee a 5 min (retry auto, 1 POST/episode) et sommeil interruptible — un clic sur 'C est resolu' reveille le robot en moins de 5 s au lieu d'attendre le prochain tick. Tests 12/12
48ee4cc 2026-12-02 Bandeau de demarrage : version reelle du panneau (v12) au lieu de 'Panneau v4/v7' Herite
185a842 2026-12-02 Ventes : table ventes_site alimentee par les notifications marketplace_auction_sold (titre+prix parses, reprise incrementale log.jsonl) -> l onglet Ventes affiche TOUTES les ventes, y compris hors bot ; auto-reparation des propositions archivees a tort en expiree quand la notification de vente arrive ; ventes_auto logue le prix de la vente (champ prix). Fix reconcile : ne plus archiver une enchere ACTIVE quand le GET echoue (erreur reseau/captcha) - archivage seulement si le GET est concluant (vendu/expire) ou si la duree est depassee de plus de 10 min
e080d27 2026-12-02 Banderole captcha : detection precise (human_verification_required/captcha/anti-bot via event+detail, plus le mot 'human' seul) et effacement automatique des qu'un succes plus recent apparait (pack_opened, post_done 2xx, sniper_bid, captcha_resolu). Bouton Resolu -> event captcha_resolu dedie (l'ancien panneau_action n'etait pas reconnu). Lien configurable via CAPTCHA_URL dans .env (defaut marketplace). packs_auto : evenement pack_human_check dedie au 403 captcha, 'Plus de paquets disponibles' ne declenche plus rien. Tests 9/9
490f446 2026-12-02 Banderole captcha cliquable : banniere pulsante sur tous les onglets, clic = ouvre wiki-masters.com/marketplace, bouton Resoudre maintenant + bouton Confirme la resolution -> flag captcha_resolu.flag que ventes_auto consomme pour reprendre les ventes au prochain tick (sans attendre la fin de la pause 45 min). Tests 11/11
5e69ce5 2026-12-02 WikiPanneau v11 : (1) graphe evolution - fix division par zero dans drawSpark quand un seul point horaire (NaN -> canvas vide), message zero-point a jour ; (2) reconcile_listings du panneau distingue maintenant vendu/expire via GET /api/marketplace/{id} (avant il archivait tout en 'expire' avec prix NULL, ce qui effacait les ventes reelles du bilan) ; (3) hint Top valeurs mis a jour (filtre v10 par source de ventes reelles, plus par liquidite) + slice(0,5) retire. Dedoublonne le re-GET du sniper fusionne depuis bf2f310
4e0c435 2026-12-02 403 human_verification_required (captcha site) : pause des mises en vente 45 min au lieu de bruler la file — propositions gardees en 'accepted', un seul POST par episode, event human_check_requis pour la banderole du panneau. Tests 10/10
bf2f310 2026-12-02 Sniper : verification GET de l'enchere juste avant la mise (skip_fini) — evite les 409 'enchere terminee' quand elle finit entre le scan et le POST
da2a8e0 2026-12-02 Sniper : 2 garde-fous anti-409 apres le rejet 'Cette enchere est terminee' - (1) ne vise que les encheres avec >= 20 s restantes, (2) re-GET de l'enchere juste avant le POST, mise annulee si absente ou pas active (sniper_stale) + log get_shape une fois (shape du GET pour affiner)
a7c60fd 2026-12-02 Fix slots bloques : monitor_listings archive les encheres terminees quel que soit le statut serveur (expired/cancelled/active-perimee-absente) ; sinon la ligne DB restait active a vie, free_slots=0 et plus rien n etait liste malgre la file acceptee. Aussi : proposition gardee en file si pas de reponse POST, et erreur ancienne (>6 h) re-proposee en mode auto. Tests 8/8
d9956e8 2026-12-02 WikiPanneau v10 : top valeurs filtre cartes fiables (communes + estimations sans ventes reelles exclues, fallback si vide), croissance sans communes (category), tableaux : titres tronques proprement + entetes stables (CSS ellipsis/nowrap), file acceptees : compte a rebours avant la prochaine mise en vente (fin de l'enchere la plus proche, ticker 1 s)
b89500b 2026-12-02 Message de demarrage ventes_auto conforme au mode reel (AUTO vs propositions)
dbaf6b5 2026-12-02 WikiPanneau v9 : Top valeurs/croissance complets a nouveau (avertissement liquidity <3 ventes 14 j, plus de filtrage agressif), graphe evolution alimente (1 point horaire + backfill log.jsonl, labels date+heure), logs en heure locale (plus de decalage UTC), log robot garde ouvert malgre le refresh 5 s, onglet Actions supprime -> boutons globaux dans Sante (tout allumer/arreter/redemarrer + paquet), Annuler les encheres deplace dans Ventes, file acceptees 60 au lieu de 30, 'rendement' renomme 'gain prevu' avec explication cartes de paquets ; lanceur : stop.txt epargne le panneau
```
