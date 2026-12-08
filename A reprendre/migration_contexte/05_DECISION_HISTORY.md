# 05_DECISION_HISTORY — Registre fusionné des décisions (103 décisions, 5 registres)

IDs D-xx en collision entre jeux (00_INDEX, n°13) : lignes préfixées du jeu. Statuts conservés ; remplacées listées avec relation ; raisonnements INCONNUS jamais fabriqués. Détails : 03/04/06.

## [D97106] — Développement continue (f63679 @ `3c60099`) — 18

- **D-01** Détection enchères manuelles : écart `sellingCount` > actives bot + scan marketplace (`seller_id == USER_ID`) ; bouton manuel REFUSÉ (« je voulais que le scripte détecte... c tout ») ; dépend scan pages 1-3 `ending_soon`. ACTIVE (`a206517`).
- **D-02** Snapshot non bloquant : `_STATE` cache rebuild ≤20 s en thread, requêtes servies avec l'ancien, conservé si erreur ; chaque requête refaisait ~8 appels → timeout. ACTIVE (`654ba48` ; ⚠ conflit n°12).
- **D-03** Plafond trésorerie 100 wb : `RESERVE=100` (`TRANSFERT_RESERVE`), excédent drainé vers `Wikimaster727272` (`9bb6f392`) par POST `/api/trades` ; « je suis sensé en avoir 100 max... il ne faut plus que ca arrive ». ACTIVE.
- **D-04** Drain auto = opt-in `TREASURY_AUTO=0` défaut ; leçon : drain mort des heures (`tresorie_drain_auto_desactive` 14:03→18:19) → vérifier les opt-ins d'abord. ACTIVE.
- **D-05** Suppression verrou anti-doublon (remplace D-17) : tout l'excédent envoyé même si trades en attente ; wb déduits à la CRÉATION (174 → 74 → 100) ; « doublons » visuels acceptés ; fail-closed conservé. ACTIVE (`cee917b`).
- **D-06** Sonde trésorerie 90 s ±20 s (ex 4-6 min). ACTIVE (`f8cfb24` ; ⚠ n°5/11).
- **D-07** Auto-récupération 401 : `auth_ko_recent()` + `recharge_env()` ; drapeaux de sécurité figés au démarrage (choix volontaire) ; session recréée en boucle (cooldown 2 min) ; rejeté : relire les drapeaux à chaud. ACTIVE (`b35f4a2`).
- **D-08** Sniper : 409 « Cette enchère est terminée » = `cible_perimee` (info). ACTIVE (Lot 6 / `5444f38`).
- **D-09** Sniper V2 T-15 s : `tick()` planifie (`sniper_plan`, aucun POST), `tick_bids()` boucle 3 s exécute avec re-vérification ; fenêtre scan min 45 s ; `sniper_seen` après résultat ; garde `mise_max(solde)`. ACTIVE (`5444f38`).
- **D-10** Double opt-in `SNIPER_BID_OK=0` ; verrou global jamais suffisant ; veille log-only tant que non posé (posé depuis). ACTIVE (sniper.py:35-37).
- **D-11** Blacklist re-vérifiée au listing (IDs **et** titres, mots ≥3 car., insensible casse, `utf-8-sig`) : 2 couches (génération + boucle acceptées avant POST) ; bug « Stéphane Bern » ; sur-filtrage accepté (voulu). ACTIVE (`00baf59`+`f93bea8`).
- **D-12** `RARITY_FLOOR {C:5,PC:10,R:20,SR:30,UR:50,L:200}` plancher absolu dans `compute_base_price` ; `rarity_fails ≥ 2` → floor ×0.9 seul mécanisme descendant ; cause : Porsche 959 SR vendue 6 wb. ACTIVE (`f93bea8`).
- **D-13** `ASK_DISCOUNT = 0.85` (ex 0.5) : état du marché = median × 0.85 ; 0.5 divisait par deux (SR 55 → 27,5). ACTIVE (`f93bea8` ; ⚠ n°4).
- **D-14** `best_ask` = p25 des enchères solides (trolls < 0.4×médiane ignorés, fallback toutes valeurs) ; rejetés : MIN simple (cause du bug), médiane seule. ACTIVE (`f93bea8`).
- **D-15** Rareté par codes courts partout (`rarity_code()` : estimate_card, `candidates()`, INSERT auctions_seen/sales_cache, lookups RARITY_*) ; cause : `sales_cache` indexé C/PC/R/SR/UR/L vs API « Super Rare ». ACTIVE (`3c60099`, dernière).
- **D-16** Livraison zip + compteurs `Select-String -SimpleMatch` exacts vérifiés par grep avant envoi ; erreur à ne pas répéter : compteurs annoncés faux (« 4 attendus » vs 2 réels). ACTIVE.
- **D-17** (REMPLACÉE par D-05) verrou anti-doublon initial ; logique fail-closed conservée.
- **D-18** (ABANDONNÉE) bouton saisie manuelle des enchères → remplacée par D-01.

## [S01bis] — Sécurisation P0→P3 + passe 3 (ui-harmonisation-caf032) — 28

- **D-01** Travailler sur la branche existante, PR#1 comme vecteur (conserver historique). ACTIVE.
- **D-02** Vérifier les 32 anomalies dans le code courant avant correction (32/32 traitées). ACTIVE.
- **D-03** Ordre : P0 sécurité → fiabilité → archi/perf → UI/UX → améliorations (mission §3). ACTIVE.
- **D-04** Verrou central unique `_write_guard` : POST/DELETE bloqués sauf `WIKI_DRY_RUN=0` ET `WIKI_ALLOW_WRITES=1` ; fail-closed ; rejeté : verrous dispersés, variable unique. ACTIVE (`77edb15`).
- **D-05** Contrat incertains : `__sent__:True` (jamais rejoué) / `__sent__:False` (rejouable) / `__blocked__` vs `__rejected__`. ACTIVE (`77edb15`).
- **D-06** Sniper opt-in `SNIPER_BID_OK` (défaut 0 = veille log-only). ACTIVE (`77edb15`).
- **D-07** Trésorerie double opt-in fail-closed `TREASURY_AUTO` + trades lisibles obligatoires. ACTIVE (`77edb15`).
- **D-08** Cascade estimate_card ; agrégats exclus entraînement/market_state ; shiny/normal séparés ; sources jamais mélangées. ACTIVE (passe 1+2).
- **D-09** AUD-15 confiance hédonique : `clamp(0.5 − MdAPE/100, 0.05, 0.45)` + validation temporelle dans `entrainer_modele`. ACTIVE (`a3b89fb`).
- **D-10** AUD-23 : `BASE_DIR = dirname(abspath(__file__))` + dérivés. ACTIVE (`a3b89fb`).
- **D-11** AUD-24 : API Backup SQLite + réécriture `.env` **atomique**. ACTIVE (`a3b89fb`).
- **D-12** Test verrou = COHÉRENCE du double verrou (ALLOW_WRITES True que si DRY_RUN=0), pas valeur absolue. ACTIVE (`889237a`).
- **D-13** `gh pr merge` refusé par politique du dépôt → fusion locale `--no-ff` + push main avec autorisation explicite (« Oui met tout dans main »). RÉALISÉE (PR#1 fusionnée, `9c74107` ; ⚠ n°2).
- **D-14** KPIs : solde réel persisté panneau (`app_kv`), valeur collection (est.), gain réalisé (FIFO `flux_wb`) ; réponses D1-D8 ; honnêteté > esthétique. ACTIVE (`d5738f9`).
- **D-15** Gain réalisé mutualisé : `wiki_api.gain_realise(db)` FIFO unique ; vente sans achat = gain entier ; OperationalError → 0.0. ACTIVE (`d5738f9`).
- **D-16** Palette v13 : R vert `#1e4632/#7ce8a8`, SR violet `#3b2a63/#c9a6ff`, UR orange `#4a2c14/#ffa76b`, L or, accents `#31c46f`. ACTIVE (`d5738f9` ; supplantée par v14).
- **D-17** UTC : mention « heures en UTC » discrète dans le bandeau, pas de conversion. ACTIVE.
- **D-18** dashboard.py : `if __name__ == "__main__": main()` (tests hangaient). ACTIVE (`d5738f9`).
- **D-19** Panneau lancé en premier. ACTIVE (`2861f2e`).
- **D-20** Double-instance : `panneau_up()` adopte le panneau existant, watchdog saute le panneau adopté ; `taskkill` inverse interdit. ACTIVE (`d9e8ce4`).
- **D-21** Refresh du cookie seul toutes les 90 min (`REFRESH_COOKIE_EVERY`) vs chaîne 6 h plus fréquente (coût + 429). ACTIVE (`fd0f48a`).
- **D-22** « Crashes » = exits propres sur `session_expired` : pas un bug ; offre de reformulation non tranchée. PROVISOIRE.
- **D-23** Libellés lanceur en français sans jargon (« V2 » supprimé). ACTIVE (`d5738f9`).
- **D-24** AUD-13, AUD-17, AUD-30 volontairement non faites, proposées, pas de réponse. PROVISOIRE (cf. 08).
- **D-25** Vente manuelle : ajoutée puis REVERT (`444b11e`) avant la session (raison INCONNUE) ; archivage par le panneau couvre l'usage (`a206517`). REMPLACÉE.
- **D-26** Migration de contexte : dossier indépendant `CONTEXT_MIGRATION/SESSION_01/`, 14 fichiers, aucun fichier projet modifié. EN COURS.
- **D-27** Déploiement zip codeload + `Copy-Item` sélectif + `.bak_*` (méthode fournie par l'utilisateur) ; jamais bot.db/.env. ACTIVE.
- **D-28** Tests réseau 100 % simulés (FakeSession/FakeResp), jamais de POST réel. ACTIVE.

## [S01-(1)] — UI « trading sombre » v14 (trading-sombre-ui-35140e) — 15 + abandonnées

- **D-01** Direction « terminal Bloomberg ambre » : fond charbon, accent `#ffb02e` (ambre = wb/argent), vert/rouge réservés P/L, mono tabular-nums ; choix utilisateur (questionnaire + skill « Frontend Design » anti-slop) ; Bahnschrift/Cascadia Mono (rendu réel non vérifié en sandbox). ACTIVE (`bf4d465`).
- **D-02** Refonte CSS uniquement, zéro logique : mêmes classes/IDs/appels API. ACTIVE.
- **D-03** Patch scripté (`/tmp/patch_ui.py`) plutôt qu'édition manuelle (une édition avait supprimé `.console div{...}`, restaurée — B-08). ACTIVE.
- **D-04** Tokens `--font-d:'Bahnschrift'` / `--font-m:'Cascadia Mono'` + fallbacks ; Inter/Roboto/system-ui bannis. ACTIVE.
- **D-05** `--up`/`--dn` réservés P/L ; `--acc2` devient `var(--up)` (liens wiki → `var(--acc)`). ACTIVE.
- **D-06** QA headless double verrou zéro clic : `/tmp/wm-audit`, `PANEL_PIN=1234`/`WIKI_DRY_RUN=1`/`WIKI_ALLOW_WRITES=0`, interception POST/PUT/PATCH/DELETE sauf `/api/login`, captures par analyse d'image + pixels PIL. ACTIVE.
- **D-07** Correctifs mobiles inclus dans PR#3 (barres 430 px, tableaux 713 px, `min-width:0`, `flex-wrap`) ; PR séparée rejetée. ACTIVE (`bf4d465`/`64c94e3`).
- **D-08** `fraicheur()` dans la barre de titre de TOUS les onglets (3 occurrences mesurées chez l'utilisateur) ; cause : portefeuille figé après coupure réseau. ACTIVE (`64c94e3`).
- **D-09** Pas de footer dans le panneau (app plein écran). ACTIVE.
- **D-10** Livraison zip codeload, jamais de git chez l'utilisateur ; validée 3 fois (prix2, v14 ×2 après fausse manœuvre). ACTIVE.
- **D-11** Compteurs `Select-String` exacts (`v14`=2, `Bahnschrift`=1, `--acc:#ffb02e`=1, `:focus-visible`=1, `prefers-reduced-motion`=1, `fraicheur()`=3, `twrap`=3, `min-width:0`=3) ; à recalculer à chaque livraison. ACTIVE.
- **D-12** Pas de CI ajoutée. ACTIVE.
- **D-13** Projet 100 % stdlib ; Playwright/Pillow en sandbox uniquement. ACTIVE.
- **D-14** Guide de reproduction limité à l'environnement de vérification visuelle (document externe, hors dépôt). ACTIVE.
- **D-15** Bump version panneau à chaque refonte (`APP_VERSION = "v14"`, compteur `v14`=2) ; prochaine = v15. ACTIVE.
- **Abandonnées** : habillage vert `#31c46f/#7ce8a8` v13 → D-01 ; gradient bleu/violet + emojis dashboard → D-01 ; `--acc2` → `var(--up)` ; note réseau sur 2 onglets → D-08 ; barres px fixes → pourcentages ; tableaux sans wrapper → `.twrap{overflow-x:auto}` ; `pkill -f panneau.py` → kill par PID via `/proc` (tue son propre shell, B-11) ; `page.goto("data:...")` → `set_content()` (`#` hex pris pour fragment, B-06).

## [MIG] — Audit visuel (0 code modifié) — 14 + abandonnées

- **D-01** [PRÉ-SESSION] Rien n'est POSTé sans validation manuelle : propositions en base, liste réelle = `ventes_auto.py ok <préfixe>` ; `AUTO_LISTE=0` défaut. ACTIVE.
- **D-02** [PRÉ-SESSION] Double verrou + opt-ins dédiés (`WIKI_DRY_RUN=1`, `WIKI_ALLOW_WRITES=0`, `SNIPER_BID_OK`, `TREASURY_AUTO`). ACTIVE.
- **D-03** [PRÉ-SESSION] Résultats incertains jamais rejoués. ACTIVE.
- **D-04** [PRÉ-SESSION] AUD-30 : ne pas refuser de démarrer sans PANEL_PIN → avertissement visible (« préserver l'installation existante »). ACTIVE (décision de NE PAS faire).
- **D-05** [PRÉ-SESSION] AUD-17 : pas de registre PID/heartbeat dédié (listes de santé + journaux suffisent). ACTIVE (report assumé).
- **D-06** Audit sans aucune modification : copie `/tmp/wm-audit`, zéro correction ; « pour le moment » laisse la porte ouverte. ACTIVE.
- **D-07** Triple barrière anti-écriture : interception navigateur (abort POST/PUT/PATCH/DELETE sauf `/api/login`) + `.env` double verrou sur la copie + zéro clic. ACTIVE.
- **D-08** Vrai navigateur headless (apt-get download + dpkg -x + namespace polices) plutôt que DOM seul ; forme stabilisée `run_in_ns.sh` (recette dans `guide_reproduction_audit.md`). ACTIVE.
- **D-09** Deux phases de données A vide / B réaliste (seed `price_history` buckets jour). ACTIVE.
- **D-10** Curatage captures : inclure A_*, B_*, T_*, BUG_*, OLD_*, zoom_spark (36) ; exclure artefacts de débogage (16). ACTIVE.
- **D-11** PDF 45 pages + bibliothèque au lieu du zip (extensions refusées) ; base64 en .txt proposé en repli, non retenu ; documents séparés en complément. ACTIVE.
- **D-12** Incidents testés par injection (bannière captcha par événement log.jsonl, écran blanc par état de repli client, resize par `set_viewport_size`), jamais par clic. ACTIVE.
- **D-13** Guide de reproduction restreint (« seulement pour la partie reproduction dans ton sandbox de vérification visuel c tout ») ; v1 remplacée (perdue), l'essentiel transcrit dans 06. ACTIVE.
- **D-14** Honnêteté par statuts : « mesuré » vs « lecture de code » + section limites. ACTIVE.
- **Abandonnées** : D-08-bis fontconfig par variables d'env (chromium embarque son fontconfig) ; D-08-ter `page.goto("data:...")` ; D-11-bis upload du zip.

## [S01] — Session de développement initiale v3.0 — 28

D01 Livraison via GitHub/PR : tout au dépôt + README + PR draft `vibe/import-scripts-f63679` (« ok ajoute tout ces fichier dans le repo ») ; `.gitignore` protège .env/bot.db/logs ; IL garde la livraison PowerShell. ACTIVE.
D02 `decide()` respecte MIN_CONFIDENCE : refuser « sell » si conf < 0.4 (anomalie A). ACTIVE.
D03 Suppression seuil de prix / scoring v2 : `SELL_THRESHOLD=100` laissait la file vide (cartes 70-83 wb) ; score = estimation × liquidité × (1 − potentiel), file plafonnée 20, durées courtes 10/30 min. ACTIVE (⚠ n°5).
D04 Panel local 127.0.0.1:8765 + PIN : `PANEL_PIN`, 5 essais → verrou 30 s, sessions 12 h, rate-limit, liste blanche `ROBOTS_AUTORISES`, double confirmation. ACTIVE.
D05 Sémantique ✓/⚡/✗ : ✓ = accepté, l'algo choisit le moment (pas de délai max) ; ⚡ = express 10 min ; ✗ = refus définitif → blacklist ID. ACTIVE (mode propositions).
D06 Compromis HAR : `nettoie_har.py` assainit localement (`clean_*.txt`) ; HAR brut jamais re-demandé. ACTIVE.
D07 Patchs base64 en 3 petits blocs + vérification de longueur. ACTIVE.
D08 `redemarre_tout.bat` v2/v3 attente adaptative, chemin pythonw complet. ACTIVE (v3).
D09 Verrou OS anti-double-lancement : `instance_unique(nom)` (13 doubles processus trouvés). ACTIVE.
D10 Garde de propriété dans `list_card`. REMPLACÉE comme explication de cause par D11, garde actif.
D11 Cause racine 409 : `card_id` du payload = ID d'ITEM (confirmé `listing_rejected` + HAR nettoyé → 201) ; piège durable n°1. ACTIVE (fait établi).
D12 `transferts.py` 3 formats, retenir ceux qui répondent 201 ; `--go` obligatoire ; `TRANSFERT_CIBLE` défaut `Wikimaster727272`. ACTIVE.
D13 Sniper V2 sous opt-in : `POST /api/marketplace/{id}/bid {"amount":N}` → 200 (HAR nettoyé) ; portillon `SNIPER_SOLDE_MIN=100`, `SNIPER_MAX_BID=5`, `SNIPER_MARGE=0.40`, skip enchères finies. ACTIVE.
D14 `tresorie.py` drain auto cycle 10 → 4 min, opt-in `TREASURY_AUTO`, fail-closed trades en attente (fix `4f44c47`). ACTIVE (état final 90 s ±20 s : [D97106] D-06).
D15 Colonne `source` dans `sales_cache` : `'live'` vs `'history_weekly'`, conf ≤ 0.3 agrégats, filtre partout. ACTIVE.
D16 Politique captcha : pause propre (45 → 5 min), bannière rouge cliquable, bouton « C'est résolu », sleep interruptible ; AUCUN contournement, définitif. INTANGIBLE.
D17 `AUTO_LISTE=1` vente continue sur la machine (défaut repo 0) ; remplace D05 partiellement, assouplit « rien sans ok » pour la vente. ACTIVE (⚠ n°6).
D19 Plancher adaptatif ×0.9 pour déstocker (détails INCONNUS). PROVISOIRE/INCERTAIN.
D21 Garder les deux UI (WikiPanneau principale, dashboard JSONP conservé). ACTIVE.
D22 Programme de durcissement P0-P4 (AUD-01..32 : verrou central, anti-rejeu, opt-ins, stop.txt, liste blanche, fail-closed, 59 tests) ; AUD-13/17/30 non corrigés par choix. ACTIVE.
D23 Docker `cloudflared` CONSERVÉ (tunnel actif depuis 3 semaines ; IL s'en sert) — ne plus proposer sa suppression. ACTIVE.
D24 LIDACTION : éléments hors périmètre NON TOUCHÉS (contenu INCONNU — demander à IL si refait surface). ACTIVE, INCONNU.
D25 Revert du formulaire de vente manuelle du panneau (raison INCONNUE). ABANDONNÉE — ne pas réintroduire sans justification.
D26 Purge `.env` des lignes `sb-` (`clean_env.py`) PROPOSÉE, jamais exécutée. EN SUSPENS.
D27 Sniper `LIMIT 3` → `LIMIT 5` candidats/cycle. ACTIVE.
D28 `sale_settled` 404 = non-événement (notifications déjà consommées). ACTIVE.
D29 Throttle « file pleine » : spam log limité à 1/600 s. ACTIVE.
D30 Mur captcha IA : refus répété (4+), formulation figée dans v3.0. ACTIVE et INTANGIBLE.
- Nota : D18/D20 sans entrée (micro-ajustements sans alternative documentée, couverts par 04/06).

## Liens entre registres

`[S01] D22` → exécuté par `[S01bis]` ; `[S01] D14` → `[D97106] D-06` (cycle) ; `[S01] D16/D30` intangibles ; `[S01bis] D-16` → `[S01-(1)] D-01` (palette) ; `[D97106] D-17` → `D-05` ; `[S01] D25` = `[S01bis] D-25` (`444b11e`) ; `[MIG] D-01..D-05` = PRÉ-SESSION (opt-ins).
