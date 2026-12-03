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
