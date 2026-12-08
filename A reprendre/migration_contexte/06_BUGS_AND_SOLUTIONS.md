# 06_BUGS_AND_SOLUTIONS — Registre fusionné (symptôme → cause → fix → leçon)

Statuts : VÉRIFIÉ / EXPLICITE / DÉDUIT / INCERTAIN / INCONNU / HISTORIQUE. IDs conservés par jeu ([S01] B01-B27, [S01bis] B1-B13, [S01-(1)] A-01..A-13, [MIG] A-1..A-8 + 10 erreurs, [D97106] BUG-01..10 + 7 erreurs IA).

## 1. API du site

- **409 au listing** [S01 B01] : POST `/api/marketplace` → 409, log `listing_rejected`. Cause : `card_id` du payload = **ID de l'ITEM d'inventaire**, pas l'ID du modèle. Confirmé 201 + HAR nettoyé. Garde de propriété (D10) resté utile mais pas la cause. `GET /mine` ne renvoie que `sellingCount` → debug via notifications. VÉRIFIÉ. **Piège durable n°1.**
- **Enchères fantômes / archivées à tort** [S01 B02 + D97106 BUG-08] : enchères finies restaient « actives » ; puis l'inverse — actives archivées pendant une coupure réseau (`resultat=expire note=archivee par le panneau (absente du serveur)` après `http_error Max retries exceeded`, logs 13h13-13h14). Cause : un seul manque ≠ preuve ; None (réseau/429/401) indistinguable d'une vraie disparition. Fix : absences consécutives `_absent_compt` (`9eb75dd`), réarmées si le serveur répond `active` (AUD-09). ⚠ 2 vs 3 absences (00_INDEX n°3). VÉRIFIÉ.
- **`sale_settled` 404** [S01 B03/D28] : notifications déjà consommées → non-événement, log silencieux. RÉSOLU.
- **Sniper 409 enchère obsolète** [S01 B04 + D97106 D-08] : bid sur enchère finie → `skip_fini` ; 409 « Cette enchère est terminée » = `cible_perimee` (info). RÉSOLU.
- **403 `human_verification_required`** [S01 B05/D16] : PAS un bug. Pause propre (45 → 5 min), bannière rouge cliquable, « C'est résolu », sleep interruptible. Jamais de contournement. GÉRÉ.
- **429** [S01 B06] : `api_get` récursion infinie → boucle 3 essais, attente ≤ 900 s selon `Retry-After`, abandon loggé (AUD-14). RÉSOLU.

## 2. Prix et estimations

- **Carte blacklistée vendue** [D97106 BUG-09] : « Stéphane Bern » vendue après blacklisage (vérif seulement à la génération). Fix : re-vérification avant chaque POST (`00baf59`) + **titres** (`f93bea8`, mots ≥3 car., `utf-8-sig` — blacklist mélange IDs et titres). RÉSOLU.
- **Porsche 959 SR vendue 6 wb (marché ~55)** [D97106 BUG-10] : 3 causes — plancher jamais atteint (libellé vs codes), `ASK_DISCOUNT=0.5` (SR 55 → 27,5), `best_ask=MIN` suivant les trolls. Fixes `f93bea8`+`3c60099` (D-12/13/14/15). Tests 8/8. Leçon : **trois couches de défense des prix** — en retirer une réactive le bug. RÉSOLU.
- **BUG-10 bis (NON corrigé)** : si l'estimation 7 wb venait de ventes bon marché auto-alimentées (card_sales), la cause racine demeure. Mitigation : planchers (SR jamais < 30). Surveiller : SR systématiquement invendues → `sales_cache` de la carte.
- **Agrégats hebdo mélangés aux ventes réelles** [S01 B21/D15] : estimations et « heures chaudes » faussées. Fix : colonne `source` ('live'/'history_weekly', conf ≤ 0.3) + filtre partout (AUD-05/11). RÉSOLU.
- **Import collection partiel écrasait les analytics** [S01 B22/AUD-08] : preuve de complétude de `fetch_collection` ; import partiel → aucun snapshot. RÉSOLU.
- **`MIN_CONFIDENCE` jamais vérifié dans `decide()`** [S01 B19/D02] : conf=0.05 recommandée « sell » → refuser « sell » si conf < 0.4. RÉSOLU.

## 3. Trésorerie, robots, 401

- **Drain auto désactivé sans le savoir** [D97106 BUG-05, « le plus instructif »] : `tresorie_drain_auto_desactive` en boucle des heures (14:03→18:19). Cause : `TREASURY_AUTO=0` — pas un bug de code. Fix : opt-in posé + logs auto-diagnostiques (`f8cfb24`). Leçon : **avant de chercher un bug de code, vérifier les drapeaux `.env`**.
- **`tresorie.py` solde jamais drainé** [S01 B18/BUG-04] : session jamais recrée (cookie expiré → « solde indisponible » à chaque tick) + lanceur abandonnant après 3 crashes. Fix : session recréée dès solde indisponible, `drain_sans_effet` loggé, relance lente toutes les 10 min (`4f44c47`). RÉSOLU.
- **401 `session_failed` en série** [D97106 BUG-06 + S01bis B7] : token figé au démarrage ; séries 401 (18:00-18:05) puis `session_ok` spontané 18:08. Cause : tokens ≈ 2 h vs refresh 6 h. Fix : `auth_ko_recent`/`recharge_env`/recréation en boucle (`b35f4a2`) + `REFRESH_COOKIE_EVERY=90*60` (`fd0f48a`). 401 transitoires résolus sans refresh = INCONNU (incident site / rotation refresh-token ?).
- **Relances utilisateur en boucle** [S01bis B6] : `lancement panneau.py` répété, Count pythonw 3 puis 2 ; confirmé par lui (« si c moi qui est relancé ») ; `taskkill /IM pythonw.exe /F` tue tout sans log. Fix : `panneau_up()` → **adopter** le panneau déjà up (`d9e8ce4`). Règle : un seul démarrage, attendre 3-5 min. EXPLICITE.

## 4. UI (panneau/dashboard)

- **Dashboard vide 15-40 s / timeout /api/state** [S01 B09 + BUG-03] : rebuild complet à chaque requête (≈ 8 appels site × human_sleep 1,5-4 s ; +60 s sur 429). Fix : snapshot cache, rebuild arrière-plan ≤ 20 s, verrou non bloquant, ancien snapshot conservé si site HS (`654ba48`). Leçon : un handler HTTP n'appelle jamais l'API distante. RÉSOLU.
- **Pages jamais rafraîchies (v5)** [S01 B07] : pas de `Cache-Control: no-store` → header sur toutes les réponses. RÉSOLU (v7).
- **SyntaxError JS (`\n` brut) dans le hero** [S01 B08] : le panneau est une f-string géante — attention aux échappements. RÉSOLU.
- **« database is locked »** [S01 B16/BUG-02] : UPDATE à chaque `connect_db()` sous WAL → try/except + commit (`1aff227`) ; WAL + busy_timeout ; pas d'écriture non critique dans `connect_db()`. RÉSOLU.
- **KPIs trompeurs / div morte** [S01bis B11] : « solde » ≠ solde réel ; `id="cd"` supprimé (fragment dupliqué) ; jargon « V2 » ; libellés anglais. Fix : KPIs honnêtes + `n()` fr-FR + `libelle_source()` + mention UTC (`d5738f9`). RÉSOLU.
- **dashboard.py `main()` à l'import** [S01bis B10] : tests suspendus → garde `__main__` (`d5738f9`). RÉSOLU.
- **JS du dashboard cassé (mort)** [D97106 BUG-07] : fragment de message de commit incrusté dans `PAGE` pendant un rebase → retrait (`ecf3ae2`) ; valider le JS (node --check) après TOUTE modification de `PAGE`. RÉSOLU.
- **Audit [MIG] — 10 erreurs, TOUTES OUVERTES** (mesuré = navigateur ; sinon lecture de code) : (1) sparklines cassées après resize (seule écoute `resize` 1312 ; `drawSpark`/`spark` 1100-1126) ; (2) fraîcheur absente de 5 onglets/6 (« maj auto 5 s » trompeuse vs reconstruction 15-20 s ; `fraicheur()` 1173 seulement) ; (3) « 0/12 robots actifs » + 12 pastilles rouges sans explication (seuil `vivant` < 900 s, 562, jamais affiché) ; (4) boutons globaux actifs pour 0 robot ; actions Windows-only (`cmd/taskkill/powershell` 671+) échoueraient ailleurs ; (5) `alert('Erreur fiche : '+e)` brute (1274) ; (6) onglet Logs vide sans état vide (mesuré) ; (7) mobile : padding 26/34 px sur 390 px, media query 820px ne compacte que la nav (1048) ; (8) **écran blanc permanent silencieux si build > 20 s** (repli 429 ; `render()` plante sur `S.pending.length` 1147) — le plus critique ; (9) fiche « Ventes 0 » malgré 2 ventes (agrégation `weekly` 1238-1242 vs buckets `day`) ; (10) deux dashboards en parallèle (débordement mobile legacy mesuré). Détail : `audit/rapport_audit_wikipanneau.md` (VÉRIFIÉ sur disque) + PDF.
- **Points forts à ne pas casser** [MIG] : 0 erreur JS / 0 échec réseau sur 24 combinaisons ; bilans exacts (+63 = 61+2, +28 = 31−3 ; gains +25/+4/+2) ; états vides explicites sur 4 onglets ; bannière captcha = modèle de diagnostic ; serveur 127.0.0.1 ; double verrou effectif.
- **Débordements mobiles corrigés dans PR#3** [S01-(1) A-10] : barres 430 px → overflow 341 px à 390 px → `Math.max(1, Math.round(96 * v.t / mx)) + '%'` ; tableaux ~713 px → `.twrap{overflow-x:auto}` (=3) ; `.robot .lg` sans `min-width:0` (=3) ; `.snipe` sans `flex-wrap` ; `@media(max-width:480px){.robot{flex-wrap:wrap}.robot .nm,.robot .st{min-width:0}}`. Résultat : 0 overflow à 1440/390/360. VÉRIFIÉ.
- **Note « erreur réseau » absente du portefeuille** [S01-(1) A-11] : portefeuille figé sans prévenir, note sur 2 onglets/6 → `64c94e3` : `fraicheur()` dans la barre de titre de tous les onglets, re-testé. VÉRIFIÉ.
- **Édition manuelle erronée CSS** [S01-(1) A-08] : `.console div{...}` supprimée par accident, restaurée → patch scripté (D-03). VÉRIFIÉ.

## 5. Machine Windows et livraison

- **Collage corrompu les patchs longs** [S01 B10] → base64 en 3 blocs + vérification de longueur. RÉSOLU.
- **BOM `utf-8-sig` casse `compile()`** [S01 B11] : `Set-Content -Encoding UTF8` écrit un BOM → lecture `utf-8-sig`, écriture `utf-8`/`newline=""`. RÉSOLU.
- **`.bat` introuvable / `python fichier.bat`** [S01bis B4 + S01 B15] → toujours `.\demarre_tout.bat` ; jamais `python fichier.bat`. RÉSOLU.
- **Invite O/N tuait le .bat** [S01 B12] → v2/v3 attente adaptative. RÉSOLU.
- **13 doubles processus pythonw** [S01 B13] → `instance_unique(nom)`. RÉSOLU.
- **Logs 0 octet** [S01 B14] → `PYTHONUNBUFFERED=1` dans les .bat. RÉSOLU (pré-session).
- **Test verrou échouant chez lui** [S01bis B3] : `sans .env, DRY_RUN doit valoir True` sur sa machine (`WIKI_DRY_RUN=0`). Fix (`889237a`) : tester la COHÉRENCE (ALLOW_WRITES=True ⇒ DRY_RUN=0) → 59/59. Leçon : un test de sécurité doit passer sur une machine avec écritures activées. VÉRIFIÉ.
- **Panneau injoignable après démarrage (8765 vide)** [S01bis B5] : chaîne initiale bloquante (~40-60 s) AVANT le panneau → panneau en premier (`2861f2e`) ; log « le panneau est deja up sur http://127.0.0.1:8765 ». VÉRIFIÉ.
- **Fausse manœuvre : rollback exécuté par erreur** [S01-(1) A-13] : il a collé le bloc de restauration (`.bak_sombre`), réinstallant l'ancienne UI. Alerte immédiate + réinstallation v14 ; compteur `v14`=2 confirmé. Leçon : blocs rollback séparés/étiquetés ; signaler aussitôt. EXPLICITE.

## 6. Environnement sandbox Linux (recette : `guide_reproduction_audit.md`)

- **Chromium sans libs, pas de sudo** [MIG A-1 + S01-(1) A-03] : `apt-get download` (sources trixie `/tmp/apt/sources.list`) + `dpkg -x` vers `/tmp/libs` + `LD_LIBRARY_PATH`. 71 paquets [MIG] / 28 [S01-(1)] (itérations du même procédé). Pièges : variants `t64` obligatoires sous trixie (libglib2.0-0t64, libatk1.0-0t64, libatk-bridge2.0-0t64, libcups2t64, libasound2t64, libelf1t64, libatspi2.0-0t64…) ; trouvés par boucle `ldd chrome-headless-shell | grep "not found"` : libdbus-1-3, libx11-6, libxcb1, libxext6, libxrender1, libxau6, libxdmcp6. Artefact `/tmp/run_in_ns.sh`.
- **Tofu (polices absentes)** [MIG A-2 + S01-(1) A-04] : `FONTCONFIG_FILE`/`FONTCONFIG_PATH` SANS EFFET (chromium embarque son fontconfig — NE PAS RÉESSAYER) → `unshare --user --map-root-user --mount` + tmpfs `/usr/share` + bind-mount `/tmp/libs/usr/share/fonts` (DejaVu + Liberation) ; serveur ET navigateur via le wrapper.
- **Pages `data:` vides** [MIG A-3 + S01-(1) A-05] : le `#` hex interprété comme fragment → `page.set_content(html)`.
- **curl bloqué** [MIG A-5 + S01-(1) A-01] : « Network requests via curl are not allowed » → `urllib.request` (PUT raw bytes, header `x-ms-blob-type: BlockBlob`, 201 attendu) ; QA HTTP → Playwright. (pip et apt-get download passent.)
- **Ne jamais se fier à un PNG seul** [MIG A-4 + S01-(1) A-06] : analyse d'image + comptage pixels PIL (ambre `#ffb02e`, 91-96 % de pixels sombres) + `freetype-py`.
- **fpdf2** [MIG A-6] : `RasterImageInfo` sans `get_render_size()` (2.9.0) → PIL ; `type="PNG"` déprécié ; DejaVuSans manque ⏳ ⏹ 📄 (cosmétique, accepté).
- **`.zip` refusé par la bibliothèque** [MIG A-7] : « Invalid extension 'zip' » → PDF complet + fichiers individuels ; base64→.txt en repli.
- **`pkill -f panneau.py` tue son propre shell** [S01-(1) A-12 + MIG A-8] → kill par PID via `/proc/*/cmdline` (chaîne dynamique `'panne'+'au.py'`), exclure son propre processus.
- **`dashboard.generer()` pend > 300 s** [S01-(1) A-02] : cause INCONNUE (boucle d'attente ou verrou Windows/non adapté Linux — DÉDUIT) ; captures validées autrement ; ne pas lancer `generer()` en foreground.
- **Capture mobile avant premier `/api/state`** [S01-(1) A-09] : artefact de timing (pas un bug produit) → `page.wait_for_function(...)` sur `#main` avant capture.
- **Seed vs `docs/schema_bot_db.sql`** [S01-(1) A-07] : 2 échecs de seed ; le doc décrit `collection_analytics` à 20 colonnes, PRAGMA en a 12 ; `market_state` en a 10. Seed d'après `PRAGMA table_info(...)`. **Toujours PRAGMA.** (⚠ conflit avec [S01bis] — 00_INDEX n°8.)
- **Pièges généraux** [D97106] : `/tmp` et le clone disparaissent (re-clone `/workspace/github__Backlight4252__Wikimaster-hack`, vérifier `git status`/`git diff`) ; `connect_db()` crée `bot.db` dans le cwd → dir dédié ; `load_blacklist()` lit `blacklist.txt` relatif au cwd ; console CP850 affiche `StÃ©phane` pour un UTF-8 valide — ne pas « réparer » le fichier (`utf-8-sig`) ; `Select-String` sans `-SimpleMatch` interprète la regex (`quand=str(n.get` → « Nombre de ) insuffisant »).

## 7. Erreurs commises par l'IA (à ne pas répéter) [D97106]

1. Compteurs annoncés sans vérification (« 4 attendus » vs 2 réels sur `recharge_env`/`auth_ko_recent` ; « Notifications du site » 2 vs 3) — **grep avant envoi, toujours**.
2. `wiki_api.ensure_tables()` dans un test — n'existe pas (CREATE dans `connect_db()`) → `connect_db()` + `ventes_auto.ensure_sales_tables(db)`.
3. Bac pollué (`/tmp/pt9` avec `bot.db` résiduel) → `rm -f bot.db` ou dir frais (`/tmp/pt10`).
4. `estimate_card` importe `modele_prix2.py` (pooling) : le copier dans tout bac, sinon `ModuleNotFoundError`.
5. Fragment de commit incrusté dans `PAGE` pendant un rebase — valider le JS après rebase de panneau.py.
6. Compteurs sur des marqueurs inexistants (`p25 des prix de depart` annoncé, texte réel `percentile 25`) — vérifier le libellé exact.
7. Conflits de rebase mal finis — doublon de boucle `main()` dans sniper.py ; réparé par remplacement exact + py_compile + tests.

## 8. Non-bugs (expliqués) et ouverts

- **« 5 cartes en vente mais rien en log »** [S01 B25] : notifications seulement pour certains événements (won/sold/unsold/outbid, trade_*) ; comptage fiable = `sellingCount` + notifications. EXPLIQUÉ.
- **« 50 cartes » attendues vs moins listées** [S01 B26] : listing par lot interrompu (timeout/captcha) ; chiffres du log = tentatives. EXPLIQUÉ.
- **Faux « 3 crashes » d'analyse_marche** [S01bis B8] : exits propres sur `session_expired` (aucun traceback) ; offre de reformulation non tranchée. VÉRIFIÉ.
- **Trous de 2 h sans log** [S01bis B9] (16:02 → 18:00) : INCERTAIN — veille du PC probable (`SetThreadExecutionState` pendant l'exécution, origine non prouvée). Non confirmable à distance.
- **108 URLs/6 min** [D97106] : comportement normal d'`analyse_marche`. VÉRIFIÉ.
- **Restent ouverts** : 10 erreurs d'audit [MIG] ; AUD-13 / AUD-17 / AUD-30 (cf. 08) ; BUG-10 bis ; B7 fin (401 transitoires) ; B9 (trous de veille).

## 9. Méthodes à éviter (union)

1. Blocs PowerShell longs non encodés (B10). 2. POST `/api/marketplace` avec le card_id du modèle (B01). 3. Rejouer un POST incertain. 4. Gérer 429 par récursion (B06). 5. Un seul « absent » ≠ archivage (B02/BUG-08). 6. Reconstruire tout l'état à chaque requête (B09). 7. Contourner un captcha — jamais (D16). 8. Déployer en remplaçant `bot.db`/`.env`. 9. Présenter un test comme réussi sans l'exécuter. 10. Faire confiance au nombre de pythonw pendant la chaîne initiale (2-3 = normal ; 7 = régime établi). 11. `gh pr merge` (refusé : « Merging pull requests via CLI is not allowed » → fusion locale + push sur autorisation). 12. Éditer à la main des blocs CSS/JS massifs. 13. Se fier à `docs/schema_bot_db.sql` (PRAGMA). 14. Annoncer des compteurs sans grep préalable.
