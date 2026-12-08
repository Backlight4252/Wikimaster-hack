---
name: verif-process
description: Charge cette compétence pour VÉRIFIER LE FONCTIONNEMENT de chaque process de la stack wikimasters-bot (lanceur, 8 robots, 7 scripts de chaîne, panneau, dashboard, db, ports, locks) — 3 niveaux (rapide/standard/ultra), contrôles croisés complexes, inventaire auto-régénéré qui suit les nouvelles versions des scripts.
user-invocable: true
---

# verif-process — vérification du fonctionnement de chaque process

Complément de `verif-stack` (qui maintient `verifie_site.py` quand la stack
change). Ici, l'objectif est différent : **prouver que chaque process marche,
maintenant**, avec des contrôles adaptés à la gravité du doute. L'inventaire
des process est dans `MANIFEST.md` (même dossier) — il est RECONSTRUIT depuis
l'état réel du projet à chaque chargement (phase 0), le skill évolue donc
automatiquement avec les nouvelles versions des scripts.

## Phase 0 — Inventaire auto-régénéré (toujours, avant toute vérif)

Le MANIFEST peut être en retard sur la réalité ; le projet ne l'est jamais.
Recalcule l'inventaire depuis les sources vivantes :

1. `demarre_tout.py` → tuples `ROBOTS` (process longs) et `CHAINE` (séquentiels
   toutes les 6 h + chaîne initiale). C'est LA source de vérité.
2. `verifie_site.py` → `grep -n "^def verif_"` (registre des vérifs) et
   `LOGS_CHAINES` (logs surveillés avec leur fraîcheur max).
3. `ls *.py *.bat` → tout fichier non couvert = nouveau process/lib/outil à
   classer dans le MANIFEST (robot, chaîne, lib, outil manuel, pilotage).
4. Diff vs `MANIFEST.md` :
   - **Drift détecté** → mets à jour le MANIFEST d'abord (nouvelles lignes,
     durées de référence, signatures de log), puis applique `verif-stack`
     si `verifie_site.py` ne couvre pas le nouvel élément.
   - Un script dans le MANIFEST mais plus dans le projet → ligne à retirer
     (jamais silencieusement : note-le dans le rapport).

Règle d'évolution : **toute session qui modifie un script de la stack doit, en
fin de travail, mettre à jour la ligne correspondante du MANIFEST** (durée de
référence, signature de log saine, précondition) — et `verifie_site.py` via
`verif-stack`. Une modification sans mise à jour du MANIFEST est inachevée,
comme pour `verifie_site.py`.

## Les 3 niveaux de vérification

| Niveau | Durée | Quand | Contenu |
|---|---|---|---|
| 1 — rapide | ~2 min | après tout changement, en routine | niveau 1 de `verifie_site.py` + process vivants + ports |
| 2 — standard | ~10 min | doute sur un composant, avant/après redémarrage | + fraîcheur logs, scan erreurs, santé db, locks, doublons |
| 3 — ultra | ~20-30 min | « vérifie que TOUT marche », incident, audit | + contrôles croisés de données, timing de chaîne, suite de tests |

### Niveau 1 — rapide

1. `PYTHONIOENCODING=utf-8 python verifie_site.py rapide` (code retour 0 attendu).
2. `tasklist | grep -ci pythonw` → attendu **9** (lanceur + 8 ROBOTS ; pendant
   la chaîne initiale : lanceur + panneau seulement — cf. MANIFEST).
3. Ports : `netstat -ano | grep -E "8765|8766"` → 8765 panneau, 8766
   recoit_cookie, chacun UN seul LISTENING.

### Niveau 2 — standard (ajoute au niveau 1)

4. `PYTHONIOENCODING=utf-8 python verifie_site.py` (complet, ~10 GET).
5. Fraîcheur logs : chaque log du MANIFEST a une fraîcheur max ; `ls -la *.log`
   + dernière ligne de chaque. Un log muet au-delà de sa limite = ❌ si
   bloquant (LOGS_CHAINES bloquant=True), ⚠ sinon. Exception connue :
   `dashboard.log` n'est PAS dans LOGS_CHAINES (dashboard.py n'écrit rien sur
   stdout) — sa santé = fraîcheur de `dashboard_data.js` via `verif_dashboard()`.
6. Scan erreurs : `grep -c "Traceback\|ERROR\|CRITICAL" <log>` sur les 24 h
   (les `.old` tournent à 5 Mo — vérifie le courant puis l'ancien si vide).
7. Doublons : un seul processus par robot (`tasklist` + locks du MANIFEST :
   `lanceur.lock` verrou OS msvcrt, `demarre.lock` PID, `.panneau_lock` PID,
   `dashboard.lock`, locks `instance_unique` par robot). Vérifier qu'un PID de
   lock est vivant : `tasklist /FI "PID eq <pid>"`. JAMAIS supprimer un lock.
8. Santé db : `PRAGMA integrity_check` + `PRAGMA journal_mode` (wal attendu)
   sur `bot.db` en lecture seule, une connexion, fermeture propre.

### Niveau 3 — ultra (ajoute au niveau 2)

Contrôles croisés — chaque donnée est recoupée avec une source indépendante :

9. **Cohérence ventes** : ventes dans `ventes_auto.log` (24 h) ↔ table des
   ventes bot.db ↔ delta de solde wb connu. Un écart inexpliqué = ❌.
10. **Cohérence stats_ever** : dernier snapshot table `stats_ever` (aujourd'hui
    ou hier) ↔ cumuls `log.jsonl` + `flux_wb` ; tirées/vendues/gain net
    plausibles vs l'activité des logs.
11. **Blacklist unifiée** : nb lignes `blacklist.txt` + nb rows table
    `blacklist` ; l'union (règle `blacklist_complet()` : fichier ∪ db) doit
    couvrir les IDs connus (Nintendo 64 = d51ddf9f ET 24e50495). Rappel :
    appends-only, le fichier n'est jamais réécrit.
12. **Watchdog** : nb de `watchdog_kill` dans les logs 24 h ; ≥ 3 = alerte
    (cf. `verif_chaines()`). Seuils PAR ROBOT (07/12 soir, wiki_api
    start_watchdog) : analyse_marche 20 min, ventes_auto 15 min,
    sniper 15 min (> pause anti-spam 600 s), packs_auto 30 min
    (> REGEN_MAX_WAIT 20 min), tresorie 5 min. Un kill ISOLÉ du bon robot
    = auto-réparation ; des kills répétés du MÊME robot = seuil mal calibré
    ou blocage réseau à investiguer.
12 bis. **Backoff 429 coordonné** : table `rate_backoff` de bot.db (ligne
    id=1). Un 429 chez UN robot étend une pause GLOBALE (full jitter ≤ 300 s,
    event `backoff_coordonne`) respectée par TOUS avant chaque requête ;
    décrément d'un cran à chaque 2xx. Ultra : si `rate_limited` se répète
    SANS `backoff_coordonne`, la coordination est morte (table illisible ?)
    — les robots tournent en repli local, à réparer.
13. **Timing de chaîne** : durée de la dernière chaîne (lignes
    `chaine : X termine` de `lanceur.log` — les `*_chaine.log` de plusieurs
    scripts n'ont pas d'horodatage) vs durées de référence du MANIFEST
    (échelle réelle mesurée : ~6 min matin / ~22 min soir de volume, écrasée
    par historique_prix et ses 334 sondes). Dérive > 2× = investigation
    (souvent réseau/SSL ; py-spy pour confirmer la progression).
14. **Session & token** : `verif_token()` (âge < 60 min) + solde plausible vs
    dernière valeur stats_ever.
15. **Suite de sécurité** : `PYTHONIOENCODING=utf-8 python tests/test_securite.py`
    → 84 tests verts (79 + 5 ajoutés le 08/12 : 2 `TestScanVerrouInterPages`, 2
    `TestBilanConseils`, 1 `test_robot_stop_refuse_en_mode_test` ; 3 gardes
    nouveaux : WIKI_TEST=1 posé par le module de tests (le panneau refuse
    robot_stop/robot_restart), monkeypatch `_pid_de` (aucun process vivant
    touché), `CONSEILS` complet — ~2-8 s, écrit dans un bot.db temporaire via
    WIKI_DB_FILE ; ligne à tenir à jour à chaque ajout de tests).
16. **récupération** : le lanceur relance bien (grep `relance` dans
    `lanceur.log`) ; MAX_CRASH=3 puis relance lente 10 min — un robot en
    relance lente répétée = ❌ fonctionnel même si process vivant.

Pièges vécus (contrôles ultra ajoutés le 07/12, chacun issus d'un incident
réel de la journée) :

17. **Fenêtre de chaîne = faux « morts »** : pendant `chaine initiale/
    periodique`, les robots sont VOLONTAIREMENT absents (6 à 25 min,
    historique_prix variable) ET un redémarrage du lanceur les termine
    silencieusement (`p.terminate()` dans le finally, aucune trace dans les
    logs robots). AVANT de déclarer un robot mort : vérifier lanceur.log
    (alignement horaire des marqueurs `chaine`), et py-spy sur
    historique_prix (progression `history_probe done=N/334`).
18. **db↔logs portefeuille** : `SELECT SUM(est_now*copies) FROM
    collection_analytics` (lecture seule) vs `total_value` du dernier
    `collection_refresh` dans analyse_marche.log — écart > 2 % = investiguer.
    Une carte vendue encore en « top valeurs » = purge en retard (la purge
    retire les non-possédées à chaque cycle ; réapparaître après purge =
    re-acquise ou bug).
19. **Robot qui encaisse des 401 sans JAMAIS logguer `session_recree`** =
    bug de fenêtre (auth_ko_recent plus courte que le cycle → session jamais
    reconstruite, 401 en boucle des heures — vécu sur packs_auto le 07/12,
    corrigé : fenêtre = cycle + marge). Contrôle : par robot, `grep -c
    session_failed` vs `grep -c session_recree` sur 24 h ; des 401 sans
    rebuild = ❌.
20. **403 human_verification ≠ 401** : un 403 `human_verification_required`
    = captcha (pause PROPRE, banderole, pas une panne) ; un 401 = session
    morte (rebuild). Et Turnstile peut lever le flag anti-bot depuis le
    navigateur de l'utilisateur SANS action visible (POST /api/human-check,
    widget auto-passé) : les robots se débloquent à leur PROCHAIN cycle
    (jusqu'à ~10 min pour packs_auto) — ne pas conclure « déblocage raté »
    trop vite.
21. **État du process vs traces** : `cat locks/x.lock` en "Device or
    resource busy" = instance vivante (normal) ; un `.env.tmp` traînant =
    écriture atomique interrompue (refresh_cookie / recoit_cookie) à
    investiguer ; plus de ~10 lignes non-JSON dans log.jsonl = écritures
    déchirées anormales (1 tolérée après kill) ; les flags DRY_RUN/
    ALLOW_WRITES/SNIPER_BID_OK sont FIGÉS au démarrage du process
    (recharge_env ne recharge QUE le token — changer un flag exige un
    restart du robot).

## Garde-fous (non négociables, valables pour toute vérif)

- Tout est LECTURE SEULE : GET/HEAD seulement, jamais de POST vers le panneau
  (8765) ou recoit_cookie (8766) — les routes POST ne sont JAMAIS testées.
- Jamais de `stop.txt`, jamais de suppression/modification de lock, jamais
  d'écriture dans `blacklist.txt`, jamais lire les VALEURS de `.env`.
- GET distants : espacés (`w.human_sleep`), ~10 max par tour.
- Timeout bash 300 s max ; `PYTHONIOENCODING=utf-8` sous Git Bash.
- Ne jamais tuer un process pour « tester » la reprise : la reprise se vérifie
  par les traces (`relance` dans lanceur.log), pas en provoquant une panne.

## Rapport (format fixe)

Un tableau : `process | état (✅/⚠/❌) | preuve (ligne de log, valeur, code)`.
En tête : le niveau exécuté et la date. En pied : les ❌/⚠ classés par
priorité avec l'action corrective précise (sans l'exécuter sans accord si elle
modifie des données). Terminer par le code retour global : tout ✅ = 0.
