# MANIFEST — inventaire des process (source : état réel, régénéré par phase 0)

> Dernière régénération : 2026-12-07 soir (par session orchestratrice, avant
> enrichissement par la session cleanup). **Chaque session qui modifie un
> script met à jour SA ligne ici.** La phase 0 du skill recalcule ROBOTS/CHAINE
> depuis `demarre_tout.py` et le registre depuis `verifie_site.py` — si ce
> tableau diverge, le code gagne.
> Enrichissement 07/12 ~22 h (session cleanup, mesures réelles) : signatures
> « sain » par robot, durées de chaîne mesurées, dashboard = fichier seul,
> locks cartographiés.
> Passe documentation 08/12 soir : compte d'énergie réconcilié (10
> watchdog_kill mesurés le 08/12, pas 11) ; mystère « tueur code=1 sans
> traceback » du sniper RÉSOLU (cf. ligne ROBOTS) ; lignes analyse_marche /
> panneau / verifie_site relues contre le code (durées, signatures, noms de
> tests) — aucune divergence.
> Passe documentation 08/12 nuit (post-correctif userscript v2.7) :
> USERSPEC_Tampermonkey.md réécrite pour la v2.7 ; ligne recoit_cookie
> précisée contre le code (3 s au chargement, fallback httpOnly, throttle
> armé par un vrai envoi) ; fixture _payload_fix_tmp.json inventoriée.

## Repères globaux

- **Énergie (poste bot)** : veille coupée en 4 couches (07-08/12/2026, schéma
  actif « Performances élevées ») — `standby-timeout` 0, `UNATTENDSLEEP`
  (7bc4a2f9, caché) 0 (cause des réveils-redis « Idle Timeout » en veille
  moderne S0 : après un réveil sans input, Windows re-dort en 2 min par
  défaut), `hibernate-timeout` 0, `LIDACTION` 0. Contrôle : 0 événement
  Kernel-Power 506 (`Get-WinEvent System, Kernel-Power, Id 506`). ÉCHEC du
  correctif soft : 19 × 506 le 08/12 (dont sommeils de 58 min et 4 h 31) → 10
  watchdog_kill (mesure veille-site du 08/12 : log.jsonl comme les *.log,
  toute la journée — 07:53×3, 08:04×1, 14:21×5, 19:30×1, tous corrélés aux
  veilles S0, antérieurs au reboot 21:20:35), cookie KO 4×, chaînes 6 h
  livrées au réveil. **Plan B
  APPLIQUÉ le 08/12** : registre `PlatformAoAcOverride=0`
  (HKLM\SYSTEM\CurrentControlSet\Control\Power, vérifié 0x0) — actif au
  PROCHAIN reboot ; après reboot, recontrôler 0 × 506 sur 24 h (annulable :
  supprimer la valeur + reboot). Une veille fige la stack (faux « morts » +
  chaînes 6 h retardées) mais le lanceur rattrape au réveil.
- Lanceur : `demarre_tout.py` (verrou OS `lanceur.lock` msvcrt + `demarre.lock`
  PID). Robustesse : MAX_CRASH=3 puis relance lente toutes les 10 min. Chaîne
  initiale au lancement, puis toutes les 6 h, puis robots. Depuis 07/12 soir :
  la ligne « arrete, relance » logge le CODE DE SORTIE et la durée de vie du
  robot mort (0 = sortie propre/verrou refusé, 3 = watchdog wiki_api,
  1 = exception Python → traceback dans le .log, 3221225477 = crash natif) ;
  `wiki_api` active `faulthandler` → tout crash natif laisse une trace native
  dans le .log du robot (I4 : morts silencieuses du sniper devenues
  diagnostiquables au prochain cas). 08/12 : bug double-lancement corrigé —
  la branche « relance lente » est un `elif` de la relance rapide : au même
  tick, un robot relancé ne peut plus l'être une 2e fois par la branche lente
  (vécu 19:41:13 : 2 pids lancés, `procs[s]` écrasé, 1er orphelin).
- Attendu en process pythonw une fois tout lancé : **9** (lanceur + 8 ROBOTS).
  Pendant la chaîne initiale (6 à 22 min selon volume, cf. durées mesurées
  plus bas) : lanceur + panneau (+ éventuel panneau adopté). Les robots ne
  démarrent QU'APRÈS `chaine terminee`.
- Ports : 8765 = panneau (`PANEL_PORT`), 8766 = recoit_cookie (127.0.0.1).
  **dashboard.py n'ouvre AUCUN port** (fichier seul, cf. ligne ROBOTS).
- Locks (JAMAIS supprimer, JAMAIS forcer) :
  - `locks/<robot>.lock` — `instance_unique()` (wiki_api) : verrou OS msvcrt
    sur l'octet 0 + PID écrit dedans. Présents : analyse_marche, packs_auto,
    recoit_cookie, sniper, tresorie, ventes_auto, verifie_site.
    Piège : `cat locks/x.lock` → "Device or resource busy" = instance VIVANTE
    (c'est le fonctionnement normal, pas une erreur).
  - racine : `lanceur.lock` (msvcrt, verrou_unique du lanceur), `demarre.lock`
    (PID, effacé au finally), `dashboard.lock`.
- Logs tournent à 5 Mo (→ `.old`), purge à chaque chaîne 6 h.

## ROBOTS (process longs, redémarrés par le lanceur si crash)

| Script | Rôle | Preuve de vie | Preuve de santé (log/produit) | Fraîcheur max | Spécifique |
|---|---|---|---|---|---|
| analyse_marche.py | scan marché, propositions | tasklist + lanceur.log `lancement` | **`collection_refresh cards=N total_value=X`** toutes les ~5-6 min (cycle = session_ok → market_scan → ending_scan → refresh, sleep 180-300 s) | 15 min (1 cycle + marge) | watchdog 20 min branché (wiki_api.start_watchdog) ; `watchdog_kill` ≥3/24 h = alerte. 08/12 soir : market_scan/ending_scan commit APRÈS CHAQUE page (avant : transaction d'écriture ouverte pendant l'api_get+sleep de la page suivante → verrou tenu ~2 min sur les scans lents du 08/12 21:04/21:14/21:35, « database is locked » chez ventes_auto (auction_live_erreur ×9) et panneau (post_erreur ×18 + state_erreur) malgré busy_timeout 15 s ; gardé par `TestScanVerrouInterPages`) ; actif au prochain redémarrage |
| packs_auto.py | ouverture packs | tasklist | **`pack_opened cards=N remaining=M`** ; sain aussi : `pack_none_available` avec `next_regen_at` (plus de packs à cet instant) ; au lancement vidage complet (série `card_pulled`) | 15 min (cycle 10 min ± 90 s) | watchdog 30 min (07/12 soir : > REGEN_MAX_WAIT=20 min) ; captcha possible → `pack_human_check`/`drain_stopped_human_check` = pause PROPRE, pas une panne ; session_recree doit apparaître si 401 (fenêtre cycle+marge corrigée 07/12 ; 08/12 : marquage `_AUTH_KO_TS` sur 401 POST ajouté — packs ne fait quasi que des POST et `api_post` ne marque pas le tracker, donc avant le 08/12 il ne se recréait JAMAIS de session lui-même) |
| ventes_auto.py | mise en vente | tasklist | **`post_done`** (mise en ligne acceptée ; drain = remplit tous les slots libres, 3 s entre POSTs, sinon 1/min en entretien — 08/12 : `tick_erreur` = erreur passagère (ex. db locked) gérée SANS mort du robot, 19 crashes/j corrigés) — les lignes `notification ... trade_offer` sont du bruit de notifications, PAS des ventes ; snapshot live `auction_live` (onglet Ventes du panneau) rafraîchi toutes les 20 s entre les ticks (aucune requête si 0 enchère active ; `auction_get_shape` logué 1× au boot ; colonne `start_at` ajoutée 08/12) | 15 min | watchdog 15 min (07/12 soir : ~3× tick 4 min) ; `listing_pause` = captcha vente, pause 5 min auto, file gardée ; `interdits_vente()` = blacklist (fichier ∪ db) ∪ `vente_stop` (pauses panneau, réversibles via « Reprendre ») ; load_blacklist en `with` |
| sniper.py | sniping enchères | tasklist | **`sniper_scan_vide solde=N`** (scan sain sans cible) ou `sniper_bid` (mise réelle) ; `sniper_start mode=...` au boot | 15 min | watchdog 15 min (07/12 soir : > pause anti-spam 600 s des logs dormant/scan_vide) ; DÉFAUT-OFF : vivre sans agir est sain ; `sniper_session_ko` = 401 ; `sniper_crash` = exception fatale loggée AVEC traceback (filet ajouté 08/12) → investigation immédiate ; MYSTÈRE RÉSOLU 08/12 soir : le « tueur code=1 sans traceback » (morts inexpliquées) était la suite de tests, qui tuait le VRAI sniper à chaque run (action_robot → taskkill sur les PIDs Win32 réels) — neutralisé (WIKI_TEST=1 + monkeypatch `_pid_de` + garde-fou panneau robot_stop/robot_restart) ; un code=1 sans `sniper_crash` dans le .log est désormais soit un kill externe volontaire documenté, soit à investiguer (pas un bug Python) |
| tresorie.py | trésorerie D-05 | tasklist | **`tresorie_ok solde=N reserve=M`** (~1/min) | 10 min | watchdog 5 min (07/12 soir : ~3× tick 90 s, log `ok` à chaque tick) ; DÉFAUT-OFF (observation) ; D-05 actif = transferts excédent >100 wb |
| panneau.py | UI contrôle port 8765 | GET / (via verif_panneau) | `/api/state` répond ; UI servie ; `auctions[]` expose `start_at` (08/12, enchères en direct) avec repli sans colonne pendant la fenêtre de migration | 30 s | lock `.panneau_lock` (PID) ; garde anti-double (tuer_precedent) ; JAMAIS supprimer le lock. 08/12 soir : garde-fou tests — `action_robot` refuse robot_stop/robot_restart (`err` clair) si `WIKI_TEST=1` (la suite de tests tuait le VRAI sniper via ce chemin, taskkill sur les PIDs Win32 réels ; gardé par `TestPanneau.test_robot_stop_refuse_en_mode_test` + monkeypatch `_pid_de`) ; production sans `WIKI_TEST` : comportement inchangé |
| recoit_cookie.py | écoute cookie userscript + capture POST | GET /etat port 8766 (via verif_recoit_cookie) | n'écrit RIEN dans son propre log : santé = `/etat` 200 ; traces d'activité dans log.jsonl : `cookie_from_navigateur` / `cookie_refuse` ; succès sans changement de token = `deja_a_jour` SILENCIEUX (aucune trace = normal) ; `xhr_captures n=N` = lot de POST capturés reçu (08/12, un event par lot, `__boot__` = page chargée v2.7) | 1 min | POST /cookie JAMAIS testé ; POST /xhr (v2.5 08/12) = capture POST du userscript → `xhr_captures.jsonl` (plafonné 2 Mo, appends) — fichier ACCESSOIRE : vide/absent = pas un problème, la réception de cookie n'en dépend pas ; validation réelle /api/wikibidous ; .env écriture atomique ; CORS restreint à l'origine du site ; userscript v2.9 (09/12 soir : flux packs/open RETIRÉ — blocage anti-bot 08-09/12, le script ne fait plus qu'alerter (bip+notification) et fournir le cookie ; v2.8 09/12 : capture immédiate packs/open + human-check, flush 20 s — le diagnostic captcha mourait dans le tampon v2.7 ; doc : USERSPEC_Tampermonkey.md) : envoi du cookie 3 s après le CHARGEMENT de chaque page + toutes les 15 min, lu EN DIRECT dans document.cookie (sb-* non-httpOnly vérifié), fallback httpOnly par Set-Cookie d'un GET de page, throttle (10 min) armé seulement par un VRAI envoi — l'ancienne voie « Set-Cookie du ping » ne sortait quasiment jamais de cookie (return silencieux) ; régression : `node outils/test_userscript.js docs/wikimasters_garde_session.user.js` + `python outils/test_chaine_cookie.py` (copie isolée port 8767, .env de test, _valide stub) |
| dashboard.py | dashboard statique FICHIER SEUL | fraîcheur dashboard_data.js (via verif_dashboard) | dashboard_data.js régénéré | ~5 s × marge | **aucun port HTTP** : écrit `dashboard_data.js` + `dashboard.html` (os.chdir DOSSIER) ; géré par lanceur depuis 07/12 soir ; `dashboard.log` volontairement HORS LOGS_CHAINES (n'écrit rien) ; lock maison `dashboard.lock` |

## CHAINE (séquentiels, initiale + toutes les 6 h ; log `<script>_chaine.log`)

| Script | Rôle | Preuve de fin saine | Durée de référence | Spécifique |
|---|---|---|---|---|
| refresh_cookie.py | renouvelle cookie/token | lanceur.log `chaine : refresh_cookie.py termine` ; log bloquant 1,5 h (2 cycles du refresh périodique 45 min manqués ; ancien seuil 7 h levé 09/12, cf. ligne verifie_site OUTILS MANUELS) | < 1 min (souvent < 30 s) | échec = session KO partout ; refresh périodique 45 min séparé (tokens vécus 40-60 min mesurés le 07/12, l ancien 90 min laissait des fenêtres expirées) ; si Firefox est fermé, « cookies trouves : AUCUN » = dégradé jusqu à un cookie frais (userscript) |
| historique_prix.py | sondes prix | lanceur.log `historique_prix.py termine` ; progression `history_probe done=N total=334` (~1 sonde / 4 s) dans historique_prix_chaine.log | **5-25 min selon volume** (21.8 min le 07/12 soir, ~6 min le matin) — le plus long, la chaîne PARAÎT bloquée pendant ce temps : normal | dérive > 2× référence = réseau/SSL ; py-spy pour confirmer qu'il progresse ; nb de sondes VARIABLE selon collection et santé session de la journée (334 au 06/12, 45 au 07/12 — session morte jusqu'à 21 h) ; `history_stopped done=0` = session site KO, pas un bug du script |
| sales_from_history.py | ventes → db | lanceur.log `sales_from_history.py termine` | ~5 s | sort des lignes `est= conf=` par carte (échantillon) |
| entrainer_modele.py | modèle prix (lib modele_prix2) | lanceur.log `entrainer_modele.py termine` | ~0-5 s — SKIP fréquent : « pas assez de ventes pour entrainer (min 25) » = sain | s'activera seul vers ~25 ventes/30 j |
| flip_scan.py | opportunité flip + deal score | lanceur.log `flip_scan.py termine` | ~6 s (deal score chargé en mémoire, 07/12) | « aucun snipe en cours » et/ou `deal score ... : N` = sain ; `deal_score` (niveau FORTE/affaire) = aubaine prix demandé vs dernière semaine vendue (price_history weekly − 13 % frais), enchère encore vivante uniquement |
| analyse_horaire.py | analyse horaire | lanceur.log `analyse_horaire.py termine` | ~0-5 s | fin `=== FIN ===` ; « moins de 30 ventes live → profil non significatif » = sain |
| stats_ever.py | snapshot « depuis toujours » | table `stats_ever` datée du jour | court (< 1 min) | verif_stats() : snapshot jour/hier sinon ⚠ ; dashboard section « Depuis toujours » |

DURÉE TOTALE CHAINE mesurée (07/12) : ~6 min le matin / ~22 min le soir de
fort volume (21:12:59 → 21:34:57), écrasée par historique_prix. Les durées
ci-dessus viennent des timestamps `chaine : X termine` de lanceur.log (les
`*_chaine.log` de plusieurs scripts n'ont PAS d'horodatage fiable).

Ordre CHAINE (source demarre_tout.py, à rejouer en phase 0) : refresh_cookie →
historique_prix → sales_from_history → entrainer_modele → flip_scan →
analyse_horaire → stats_ever. Un script ajouté à CHAINE n'est actif qu'au
PROCHAIN redémarrage du lanceur (jamais à chaud).

## LIBS (jamais lancées seules — vérifiées via leurs appelants)

| Lib | Vérifiée par |
|---|---|
| wiki_api.py | tous les robots + endpoints GET de verifie_site.py ; honore WIKI_DB_FILE/WIKI_LOG_FILE (tests en temp) ; watchdog ; instance_unique ; **backoff 429 coordonné** (table `rate_backoff` bot.db, ligne id=1 : un 429 chez UN robot = pause globale full jitter ≤ 300 s pour TOUS, décrémentée à chaque 2xx ; event `backoff_coordonne` ; repli local silencieux si la table est illisible). 08/12 soir : écriture durcie contre la contention — connect_db busy_timeout 5000→15000 (le 5 s effectifs avaient laissé passer 2 state_erreur + 1 backoff_erreur le 06:54:52), `_backoff_conn` timeout 20 s + 3 retries à 1,5 s sur locked, `ecrire_solde` busy_timeout 15 s + 1 retry. La coordination ne peut plus mourir sur un « database is locked » ; actif au prochain redémarrage des robots |
| modele_prix2.py | entrainer_modele / flip_scan ; estimations `proposals.est` (niveau 2 : ancre ventes, shrinkage, drift, -5 %/relance) |

## OUTILS MANUELS (ni robot ni chaîne — présence + compilation suffisent)

verifie_site.py (le vérou sanitaire lui-même — 08/12 soir : dict `CONSEILS`
complété de la clé "watchdog", le BILAN n'affiche plus « - watchdog : » vide
quand l'alerte sort ; gardé par `TestBilanConseils` : toute alerte littérale
`problemes.append("…")` doit avoir un conseil non vide ; BILAN « tout sain » +
code 0 revérifié après patch ; 09/12 passe M1-M4 : recharge .env en boucle
corrigé — get_simple() pose `_AUTH_KO_TS` sur 401 (sans ça `auth_ko_recent()`
restait faux et le `recharge_env()` de `boucle()` ne s'exécutait jamais :
.env jamais relu, 401 répétés en boucle même après un refresh_cookie ; même
convention qu'api_get wiki_api.py:498) ; sortie UTF-8 forcée `_sortie_utf8()`
(hors console cp1252 levait UnicodeEncodeError sur ✓/✗/⚠ et tuait la vérif) ;
chemins ancrés à RACINE via `_chemin`/`_db_ro` (l'URI sqlite lecture seule
exige des /) — indépendants du CWD ; 429 loggé `rate_limited` + statut
inattendu `http_unexpected` (site, session, endpoints) ; `boucle()` sous
watchdog `start_watchdog(max(30, minutes*3))` (un read SSL peut rester
suspendu des heures ; plancher 30 min, ~3× la période) ; seuil refresh_cookie
7 h → 1,5 h bloquant (`LOGS_CHAINES` : 2 cycles du refresh périodique 45 min
manqués ; l'ancien 7 h datait de l'époque « chaîne toutes les 6 h », alerte
~9 cycles trop tard) ; suite de tests 84 → 91), backtest_prix.py, nettoie_har.py
(canonique = RACINE — la copie `outils/nettoie_har.py` est un résidu obsolète
du 02/12, variante sortie .txt : ne pas l'utiliser ; 08/12 nuit : le script
gère AUSSI les exports console Firefox `console-export-*.log` — scrub texte
cookies sb-*/JWT/paramètres d'URL sensibles -> X + CLEAN en LF ; convention
d'archive `_RAW` = brut CRLF scrube (jAMAIS de secret en clair, même en RAW)
+ `_CLEAN` = LF, dans `archive/<date>/captures/` ; aucun test verifie_site
nécessaire — outil manuel),
transferts.py, arrete_tout.py, arrete_dashboard.py,
test_userscript.js + test_chaine_cookie.py (08/12 nuit : régression de
l'userscript ; 09/12 v2.9 : harnais navigateur simulé 15 checks S1-S7,
S7 = plus AUCUN POST /api/packs/open du script lui-même, flux retiré
blocage anti-bot 08-09/12 ; chaîne
userscript→écouteur en isolé, port 8767, .env de test). La fixture
`outils/_payload_fix_tmp.json` (payload réel capturé par le harnais) est
relue par le test Python : artefact de test régénérable, ne pas nettoyer
sans relancer le harnais. Vérif :
`python -m py_compile <outil>` OK, `node --check` pour le .js.

## PILOTAGE .bat (registre BATS_ESSENTIELS de verifie_site.py)

demarre_tout.bat, redemarre_tout.bat, arrete_tout.bat, panneau.bat,
dashboard.bat, dashboard_stop.bat, verifie_site.bat.

## DONNÉES VIVANTES (contrôlés par niveau 2/3)

| Objet | Contrôle |
|---|---|
| bot.db | integrity_check + journal_mode=wal ; tables blacklist (13+ rows), vente_stop (pauses de vente du panneau, réversibles), stats_ever (snapshot jour/hier), proposals (colonnes peu_fiable/relist/est), ventes/tirages (croisés niveau 3) |
| blacklist.txt | appends-ONLY (doublons tolérés, dédoublonnés par la PK db) ; 19 lignes au 07/12 soir (13 ids + 5 titres + 1 doublon) ; fichier ∪ db doit contenir d51ddf9f ET 24e50495 (Nintendo 64 ×2) |
| log.jsonl / flux_wb | cumuls recoupés avec stats_ever (niveau 3) ; ~1 ligne non-JSON tolérée (écriture déchirée après kill) |
| dashboard_data.js | fraîcheur ≤ ~5 min (verif_dashboard) |
| .env | JAMAIS lu (valeurs) ; existence seulement ; un `.env.tmp` traînant = écriture atomique interrompue à investiguer |

## TODO enrichissement (session cleanup)

- ~~Durées de référence des scripts de chaîne~~ ✅ 07/12 soir (mesurées via
  `chaine : X termine` de lanceur.log — les `*_chaine.log` de refresh_cookie/
  entrainer_modele/flip_scan/sales_from_history n'ont pas d'horodatage `[..]`).
- ~~Signatures de log « sain » par robot~~ ✅ 07/12 soir (table ROBOTS).
- ~~dashboard.py port ou fichier~~ ✅ fichier seul, aucun port.
- ~~Ports/locks manquants~~ ✅ section Repères globaux (locks/ + racine).
