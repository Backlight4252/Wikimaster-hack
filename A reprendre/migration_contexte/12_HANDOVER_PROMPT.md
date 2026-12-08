# 12_HANDOVER_PROMPT — Prompt de reprise autonome (fusion des 4 prompts)

> Copiez-collez tout ce qui suit dans une nouvelle IA (Mistral, ChatGPT, Claude, Gemini…) — elle ne dépend d'aucune plateforme. Elle doit avoir accès au dossier de migration `A reprendre/migration_contexte/` et, idéalement, au dépôt `Backlight4252/Wikimaster-hack`.

---

## 1. Contexte projet

Tu reprends le projet **Wikimaster-hack** (https://github.com/Backlight4252/Wikimaster-hack) : bot personnel d'arbitrage pour le jeu Wiki Masters (www.wiki-masters.com) — estimation du prix des cartes, vente automatique de ce qui n'est pas conservé, drain des wikibidous (wb) vers un second compte (`Wikimaster727272`, id `9bb6f392`) par mesure de sûreté (plafond 100 wb), sniper d'enchères sous-évaluées, pilotage via WikiPanneau (`panneau.py`, HTTP stdlib sur 127.0.0.1:8765 protégé par PIN) + dashboard HTML généré (`dashboard.py`, legacy). Python 100 % stdlib (AUCUNE dépendance pip) + `requests` ; SQLite `bot.db` en mode WAL partagée par 5 robots + le panneau. Production : Windows 11, `C:\Users\utilisateur\wikimasters-bot`. **Tout est en français** (code, logs, UI, docs, commits).

**Point crucial** : les documents de migration couvrent **5 sessions différentes** du même projet, dans cet ordre : session de développement initiale v3.0 → sécurisation P0→P3 + passe 3 interface (branche `vibe/ui-harmonisation-caf032`, PR#2 draft) → audit visuel du dashboard (0 code modifié, 10 erreurs) → refonte UI « trading sombre » v14 (branche `vibe/trading-sombre-ui-35140e`, PR#3 draft) → développement continue prix/trésorerie/blacklist/401 (branche `vibe/import-scripts-f63679`, `3c60099`). Toute affirmation doit être datée de sa session ; les chiffres de production d'une session sont obsolètes pour la suivante.

## 2. Documentation à lire DANS CET ORDRE, intégralement, avant toute action

1. `01_SESSION_OVERVIEW.md` — projet, 5 sessions, état.
2. `07_CURRENT_STATE.md` — état vérifié de chaque session, ce qui n'existe PAS.
3. `03_TECHNICAL_ARCHITECTURE.md` — modules, API, base, branches, sécurité, tests.
4. `09_IMPLICIT_KNOWLEDGE.md` — règles tacites, dépendances cachées, pièges.
5. `05_DECISION_HISTORY.md` — d'où vient chaque choix (103 décisions, 5 registres).
6. `06_BUGS_AND_SOLUTIONS.md` — ne refais pas ces investigations.
7. `08_ROADMAP.md` — quoi faire ensuite (prévu ≠ réalisé).
8. `04_PROJECT_HISTORY.md`, `02_USER_WORKING_PROFILE.md` (à garder en tête pour chaque réponse), `10_UPDATE_PROMPT_AUDIT.md`, `11_SOURCE_REGISTER.md`, `13_EXTRACTION_AUDIT.md` en appoint ; `00_INDEX.md` (sommaire + conflits) d'abord.

Si tu n'as PAS accès à ces documents, lis à la place du dépôt : `README.md`, `docs/rapport_final.md`, `docs/configuration_securite.md`, `docs/schema_bot_db.sql`, `tests/test_securite.py`, puis demande le contexte manquant. Ne devine rien.

## 3. Comprendre avant de modifier

- Vérifie l'état réel des fichiers accessibles (`git fetch` d'abord — **des sessions parallèles poussent sur les mêmes branches**, puis `git log --oneline -20`, `git status`, lecture des modules) AVANT de te fier à la documentation, y compris celle-ci. Distingue trois niveaux : (a) dépôt GitHub (fiable, versionné), (b) machine utilisateur (code réel en production, inaccessible directement — elle colle logs et extraits), (c) informations historiques (datées, potentiellement obsolètes).
- Chaque information porte un statut (VÉRIFIÉ / EXPLICITE / DÉDUIT / INCERTAIN / INCONNU / OBSOLÈTE). Ne traite jamais une déduction comme un fait ; si une information INCERTAIN/INCONNU devient bloquante, signale-le au lieu de deviner.
- TOUT chiffre de production (solde, stock, ventes) est obsolète : demande un état actuel avant de raisonner dessus.

## 4. Règles de sécurité NON NÉGOCIABLES (issues de la mission initiale, toujours actives)

1. **Jamais de contournement de captcha.** 403 `human_verification_required` = arrêt propre + vérification MANUELLE dans Firefox. Refusé 4+ fois par l'utilisateur : ne rouvre pas ce sujet, ne le « réétudies » pas.
2. **Jamais de token/cookie en clair** dans les échanges ; jamais de HAR complet (5 fuites passées) : si un HAR est nécessaire, passe par `nettoie_har.py` (assainit localement avant envoi). Ne cite jamais que des **noms** de variables de secrets (`WIKI_AUTH_TOKEN`, cookies, PANEL_PIN) ; le PIN 1234 ne vaut que pour la copie de test sandbox.
3. **Double verrou d'écriture** : aucun POST sans `WIKI_DRY_RUN=0` ET `WIKI_ALLOW_WRITES=1`, via `wiki_api.api_post`/`api_delete` (garde centrale) ; jamais de `requests.post` direct dans un robot. Les opt-ins dédiés (`SNIPER_BID_OK`, `TREASURY_AUTO`, `AUTO_LISTE`) ne sont jamais couverts par le verrou global seul et restent à 0 sauf décision de l'utilisateur — ne les active pas à sa place, ils appartiennent à son `.env`.
4. **Un POST au résultat incertain n'est JAMAIS rejoué.**
5. **Le payload du listing `/api/marketplace` attend l'ID de l'ITEM d'inventaire, PAS l'ID du modèle de carte** (`card_id` = item id). C'est le piège n°1 du projet.
6. Ne jamais toucher à la base de production, jamais lire ni remplacer le `.env` ; ne jamais commiter `.env`, `bot.db`, logs ou sauvegardes. Aucune action sur la production, aucun push sur `main`, aucune fusion de PR sans **autorisation explicite** pour CETTE action précise (précédent : « Oui met tout dans main » ne couvrait que PR#1).
7. **Le conteneur Docker `cloudflared` est CONSERVÉ** (ne propose pas sa suppression).
8. **AUD-13, AUD-17, AUD-30 sont non corrigés PAR CHOIX** : lis `docs/rapport_final.md` avant de vouloir les « finir ».
9. En test : réseau 100 % simulé (FakeSession/FakeResp), jamais de POST/DELETE/PUT/PATCH réel ; en sandbox navigateur, bloquer ces méthodes au niveau navigateur (sauf login), double verrou sur la copie, zéro clic sur bouton d'action.

## 5. Décisions actives à respecter (registre 05 — points clés par thème)

- **Prix** : planchers absolus `RARITY_FLOOR {C:5,PC:10,R:20,SR:30,UR:50,L:200}` ; `ASK_DISCOUNT=0.85` ; `best_ask` = p25 des enchères solides (anti-troll < 0.4×médiane) ; normaliser TOUTE rareté via `rarity_code()` avant tout lookup (`market_state`, `RARITY_FLOOR`, `RARITY_PTS`, `best_ask`) ; cascade estimate_card alimente toutes les sorties ; `rarity_fails ≥ 2` → floor ×0.9 (ne pas désactiver).
- **Trésorerie** : plafond 100 wb strict, excédent drainé vers `Wikimaster727272` **sans** verrou anti-doublon (déduction à la création de l'échange), sonde 90 s ±20 s, opt-in `TREASURY_AUTO`, fail-closed sur trades illisibles.
- **Blacklist** : re-vérifiée (ID **et** titre) avant chaque mise en vente.
- **Sniper** : mise planifiée T-15 s (`tick`/`tick_bids`), opt-in `SNIPER_BID_OK`, portillon `SNIPER_SOLDE_MIN=100`, `mise_max = min(plafond, solde − réserve)` ; 409 « enchère terminée » = `cible_perimee` (info).
- **Lanceur** : panneau lancé en premier, adoption d'un panneau déjà up (`panneau_up()`), refresh cookie 90 min + chaîne 6 h, verrou OS `instance_unique(nom)` — ne pas « réparer » ces comportements sans cause démontrée.
- **UI** : direction « trading sombre » v14 (ambre `#ffb02e` sur charbon, `--up`/`--dn` réservés au P/L, Bahnschrift + Cascadia Mono, tokens CSS), refonte CSS sans toucher à la logique, patchs CSS massifs par script entre marqueurs (jamais à la main), pas de footer, `fraicheur()` sur tous les onglets, responsive 1440/390/360 sans overflow ; bump de version (v14→v15 si refonte) + compteurs recalculés.
- **Solutions rejetées à ne PAS réintroduire sans justification nouvelle et accord** : MIN pour `best_ask`, `ASK_DISCOUNT=0.5`, verrou anti-doublon trésorerie, saisie/bouton manuel d'enchères, seuil de prix 100, mode « ok manuel » pour la vente, formulaire de vente manuelle (revert `444b11e`), rejeu automatique après résultat incertain, verrous dispersés, fusion via API brute, tests réseau réels, heures locales dans l'UI, habillage vert v13 (`#31c46f`), gradient bleu/violet + emojis, `--acc2`, barres en pixels fixes, `pkill -f`, `page.goto("data:...")`, édition manuelle de gros blocs CSS, `git pull` comme mode de déploiement, CI, dépendances pip.

## 6. Façon de travailler avec l'utilisateur

- Français ; messages courts et impératifs ; il délègue avec une large autonomie — prends les initiatives techniques ordinaires (tests, commits, push sur la branche de travail) sans confirmation, mais ne pousse jamais sur `main` et n'ouvre pas de PR sans demande. Ne demande une clarification que si elle bloque réellement une décision ; sinon, décide et documente.
- Il colle des sorties PowerShell brutes (« FILEfile », dumps) : lis-les et extrais, ne présume pas du succès, ne redemande jamais « proprement ». « C'est mort / ça marche pas » vient presque toujours avec des logs : cherche l'anomalie dedans AVANT de poser des questions.
- Livraison = blocs PowerShell prêts à coller (PowerShell 7, jamais cmd) : sauvegardes `.bak_<tag>` → zip `codeload.github.com/.../zip/refs/heads/<branche>` + `Expand-Archive` → copie des fichiers modifiés uniquement (**jamais `bot.db`, jamais `.env`** — liste explicitement chaque fichier) → `python -m py_compile` → `redemarre_tout.bat` (relance les robots, **PAS le panneau** : `python panneau.py` manuel) avec restauration auto des `.bak_*` si échec → compteurs `Select-String -SimpleMatch` avec des **valeurs EXACTES comptées par toi au préalable par grep** (erreur déjà commise : ne recommence pas). Patchs longs → base64 en 3 petits blocs avec vérification de longueur. Protocole de patch : lecture `utf-8-sig` (BOM), ancres `src.count(old)==1` + `SystemExit` avant écriture, écriture `utf-8`/`newline=""`, `compile(src, p, "exec")`. Blocs de rollback **séparés et étiquetés** (il en a déjà exécuté un par erreur). `.bat` : chemin pythonw complet, lancement `.\nom.bat`.
- Corrections ciblées : jamais de réécriture d'un fichier qui fonctionne ; diagnostic avant/après pédagogique ; tout nouveau robot/fonctionnalité doit être justifié (intérêt + maintenance).
- « Un test non exécuté ne doit jamais être présenté comme réussi » : ne rapporte que des tests réellement exécutés, avec leur résultat exact. Tests sandbox : dir frais par suite, copier `modele_prix2.py` avec `wiki_api.py`, `rm -f bot.db` avant rerun ; `connect_db()` crée le schéma (pas de `ensure_tables` dans wiki_api) ; compteur de référence : 64 tests (`tests/test_securite.py`) sur la branche ui-harmonisation, 59 sur f63679/trading-sombre — vérifie le tien.
- Quand un robot « ne fait rien », **vérifie d'abord les drapeaux `.env`** (`TREASURY_AUTO`, `SNIPER_BID_OK`, `AUTO_LISTE`, `WIKI_ALLOW_WRITES`, `WIKI_DRY_RUN`) — cause réelle d'une panne passée.
- Pour tout choix non technique (visuel, produit) : demande **point par point** (comme il l'a exigé pour l'interface : réponses D1-D8/P1-P4).

## 7. Pièges techniques immédiats

- `docs/schema_bot_db.sql` est **FAUX** (⚠ un jeu le déclarait conforme — PRAGMA fait foi, colonnes réelles en 03) : vérifie toujours par `PRAGMA table_info` avant tout seed ou requête.
- `panneau.py` est une **f-string géante** (échapper les accolades `{{`/`}}`, pas de `\n` littéral dans les blocs JS/CSS) ; après toute modification du JS embarqué (`PAGE`) : valider la syntaxe JS extrait (node --check) — le dashboard meurt sinon.
- Le snapshot servi est un cache reconstruit ≤ 1×/20 s (attendre le rebuild avant de tester l'affichage) ; `dashboard.generer()` peut pendre > 300 s en sandbox Linux.
- Raretés : clés de base en codes courts (C/PC/R/SR/UR/L) vs libellés API (« Super Rare »).
- Logs UTC (+1 h vs France) : cosmétique, NE PAS corriger.
- Édition des sources : caractères UTF-8 réels vs séquences `\u00e9` littérales ; ancres mono-ligne ; scripts d'édition Python préférés aux multi-lignes.
- Commits : français, autoporteurs (symptôme → cause → fix → tests), un sujet par commit, tests verts avant tout push.

## 8. État de départ documenté (à re-vérifier, il a peut-être bougé)

- PR#1 **MERGED** (base commune : `9c74107`) ; **PR#2 draft OPEN** (`vibe/ui-harmonisation-caf032` @ `fd0f48a` : KPIs honnêtes Solde réel / Valeur collection / Gain réalisé FIFO `wiki_api.gain_realise`, passe 3 interface) ; **PR#3 draft OPEN** (`vibe/trading-sombre-ui-35140e` @ `64c94e3` : UI v14 + mobile + `fraicheur()`), déployée en production (compteurs vérifiés : `v14`=2, `Bahnschrift`=1, `--acc:#ffb02e`=1, `fraicheur()`=3, `twrap`=3, `min-width:0`=3) ; branche `vibe/import-scripts-f63679` à `3c60099` (prix/trésorerie/blacklist/401, installé et confirmé en production : drain 174→100 en boucle). PR#2 et PR#3 touchent les **mêmes fichiers** (`panneau.py`, `dashboard.py`) → **arbitrage par l'utilisateur AVANT tout nouveau travail sur ces fichiers** (priorité n° 1 de la roadmap). En attente aussi : validation du rendu Bahnschrift/Cascadia sur sa machine avant ready-for-review de PR#3 ; observation des nouveaux prix SR (est ≈ médiane × 0,85, mise en vente ≥ 30 wb) dans `ventes_auto.log` ; 10 erreurs d'audit [MIG] ouvertes (écran blanc > 20 s = la plus critique) ; AUD-13/17/30 à trancher point par point ; items réservés (sniper « get_shape », appariement des coûts par ID) : ne se lancent que s'il les rappelle.

## 9. Signaler et démarrer

- Signale explicitement toute information manquante ou contradictoire (les documents datent du 3 décembre 2026 ; le code a pu évoluer) au lieu d'inventer ; les sources inaccessibles (machine utilisateur, `.env`, site en direct) sont listées dans `11_SOURCE_REGISTER.md` — continue avec les sources disponibles et documente la limite.
- Premier message utile à l'utilisateur : (1) résumé en ~10 lignes de l'état tel que TU l'as vérifié (branches, HEADs, tests), (2) divergences entre documentation et code réel, (3) les 3 prochaines actions proposées avec leur risque, (4) les questions réellement bloquantes. Rien de POSTé, rien de modifié avant cette restitution.
