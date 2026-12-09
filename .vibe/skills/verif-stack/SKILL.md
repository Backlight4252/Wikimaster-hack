---
name: verif-stack
description: Charge cette compétence AVANT et APRÈS toute modification d'un script de la stack wikimasters-bot (wiki_api.py, panneau.py, dashboard.py, robots *.py, refresh_cookie.py, .bat, bot.db) pour mettre à jour verifie_site.py et garder la vérification complète et cohérente.
---

# verif-stack — la vérification suit toujours la stack

`verifie_site.py` est le vérou sanitaire du projet : il vérifie le site, la
session, les endpoints réellement utilisés par les robots et tous les
composants locaux (panneau, dashboard, bot.db, chaînes). **Tout élément nouveau
ou modifié dans la stack doit être couvert par une vérification.** Une
modification de la stack sans mise à jour de `verifie_site.py` est une
modification inachevée.

## Règle d'or

1. AVANT de modifier un script de la stack : repère ce que la modification
   change pour la vérification (tableau ci-dessous).
2. APRES la modification : mets à jour `verifie_site.py` en conséquence.
3. TESTE : `python -m py_compile verifie_site.py` puis
   `python verifie_site.py rapide` (2 GET) ; si un endpoint du site a changé,
   `python verifie_site.py` complet. Le code retour doit être 0 si tout va bien.
4. Si la stack a UN NOUVEAU fichier (robot, .bat, log) : ajoute-le au tableau
   ci-dessous en éditant CE FICHIER, pour que la règle survive à la session.
5. Mets aussi à jour la ligne du script modifié dans le MANIFEST du skill
   `verif-process` (`.vibe/skills/verif-process/MANIFEST.md` : durée de
   référence, signature de log saine) — c'est l'inventaire que ce skill
   utilise pour prouver que chaque process fonctionne.

## Tableau stack → vérification (mettre à jour à chaque évolution)

| Élément modifié | Ce que verifie_site.py doit couvrir | Où dans verifie_site.py |
|---|---|---|
| `wiki_api.py` — endpoint GET ajouté/changé | 1 ligne dans la liste des endpoints + champ attendu pris chez le robot appelant | `sequence_complete()` → tuple `("nom", "/api/...", params, "champ")` |
| `wiki_api.py` — endpoint POST uniquement | RIEN de nouveau : interdiction absolue de le tester (lecture seule) | — |
| Nouveau robot `*.py` avec son log `x.log` | 1 ligne dans `LOGS_CHAINES` (max_h = 2× sa cadence, bloquant=False) | `LOGS_CHAINES` |
| `refresh_cookie.py` / refresh périodique 45 min | log `refresh_cookie_chaine.log` bloquant à 1,5 h (09/12, était 7 h) + `verif_token()` | `LOGS_CHAINES` + `verif_token()` |
| `panneau.py` — route/locale ou `static/` | `verif_panneau()` (UI servie + `/api/state`) ; port via `PANEL_PORT` | `verif_panneau()` |
| `dashboard.py` — fichier généré ou cadence | `verif_dashboard()` (fraîcheur `dashboard_data.js`) | `verif_dashboard()` |
| `bot.db` — table critique nouvelle | `verif_bdd()` fait un SELECT lecture seule ; l'étendre seulement si la table peut casser les robots | `verif_bdd()` |
| `blacklist.txt` / table `blacklist` (bot.db) | `verif_blacklist()` : nb d'entrées db (source durable) + fichier ; une modif du refus panneau ou du filtrage ventes_auto doit passer `tests/test_securite.py TestBlacklistDurable` | `verif_blacklist()` |
| Table `vente_stop` (bot.db) / bouton « ⏸ Pause » | `verif_bdd()` : table lisible + nb de pauses (⚠ si absente/illisible — les pauses sauteraient en silence) ; le filtrage doit passer `TestVenteStop` | `verif_bdd()` |
| `stats_ever.py` / table `stats_ever` | `verif_stats()` : snapshot du jour ou d'hier sinon ⚠ ; le dashboard lit la table (section « Depuis toujours ») ; les cumuls viennent de log.jsonl + flux_wb (lecture seule) | `verif_stats()` |
| Nouveau `.bat` de pilotage | 1 entrée dans `BATS_ESSENTIELS` | `BATS_ESSENTIELS` |
| Nouvel événement de log traduit | réutiliser les événements déjà traduits (`site_verif`, `site_structure`, `session_*`, `rate_limited`, `http_*`) ; sinon ajouter la traduction dans `panneau.py` aussi | `w.log(...)` |

## Verrous non négociables (rappelés à chaque modification)

- `verifie_site.py` est LECTURE SEULE : GET/HEAD uniquement, jamais de POST,
  jamais de contournement captcha, jamais de création de `stop.txt`.
- Pauses `w.human_sleep` entre chaque GET distants ; ~10 GET max par tour.
- Les événements vont dans `log.jsonl` pour être traduits dans l'onglet Logs
  du panneau.
- Ne jamais bloquer : chaque vérif locale est enveloppée dans try/except dans
  `sequence_complete()`.

## État courant de la stack (à jour au 07/12/2026)

- Endpoints GET vérifiés : `/api/marketplace` (auctions), `/api/marketplace/mine`
  (selling), `/api/notifications`, `/api/my-collection` (collection),
  `/api/trades`, `/api/friends` (friendships) + `/api/wikibidous` (session).
- Locaux : panneau port 8765 (`PANEL_PORT`), dashboard via `dashboard_data.js`
  (~5 s), `bot.db` lecture seule, 12 logs de chaînes, 6 .bat essentiels.
- `verif_bdd()` vérifie aussi les colonnes critiques de `proposals`
  (`peu_fiable`, `relist`, `est`) : ajoutées le 07/12/2026 avec l'estimation
  niveau 2 (ancre ventes réelles, shrinkage, drift, dégressivité -5 %/relance).
  Console : lancer verifie_site.py avec `PYTHONIOENCODING=utf-8` sous Git Bash
  (les ✓ plantaient en cp1252 en sortie capturée ; depuis le 09/12, `_sortie_utf8()` force l'UTF-8).
- Chaîne critique : `refresh_cookie_chaine.log` muet > 1,5 h = problème bloquant
  (refresh périodique 45 min ; ancien seuil 7 h levé le 09/12).
- Blacklist : depuis le 07/12/2026 (vente de Nintendo 64 malgré un refus
  panneau), le refus écrit dans la table `blacklist` de bot.db (durable) ET
  dans blacklist.txt (ID + titre) ; sources fusionnées par
  `blacklist_complet()` dans ventes_auto ; vérifiées par `verif_blacklist()`
  et les tests `TestBlacklistDurable`.
- Stats « depuis toujours » : `stats_ever.py` (chaîne 6 h) écrit un snapshot
  quotidien dans la table `stats_ever` (tirées, vendues, wb ventes/achats,
  gain net, solde, patrimoine) ; le dashboard l'affiche dans « Depuis
  toujours » ; `verif_stats()` surveille la fraîcheur du snapshot.
- `stats_ever.py` ACTIF dans la chaîne du lanceur depuis le 07/12/2026 soir
  (activé par le redémarrage officiel `redemarre_tout.bat` : le lanceur neuf
  charge la liste CHAINE à jour). Avant, le lanceur en mémoire datait d'avant
  la modif — un script ajouté à CHAINE ne devient actif qu'au prochain
  redémarrage du lanceur, jamais à chaud.
- `dashboard.py` est géré par le lanceur depuis le 07/12/2026 soir (ajouté à
  ROBOTS dans `demarre_tout.py`) : `redemarre_tout.bat` tue tout python mais
  ne relançait pas le dashboard, il fallait le relancer à la main
  (`dashboard.bat`). Sa garde maison (`dashboard.lock`, tuer_precedent dans
  main() uniquement) rend le branchement sûr. Son log `dashboard.log` est
  volontairement ABSENT de `LOGS_CHAINES` (dashboard.py n'écrit rien sur
  stdout : un log vide vieillissant ferait un faux ⚠) — sa santé est couverte
  par `verif_dashboard()` via la fraîcheur de `dashboard_data.js`.
- Tests : `wiki_api` honore `WIKI_DB_FILE` / `WIKI_LOG_FILE` (posés par la
  suite de tests) — toute la suite écrit désormais dans un bot.db temporaire,
  plus jamais dans la production.
- Watchdog anti-blocage (07/12 soir) : `wiki_api.start_watchdog(minutes=20)`
  tue le robot si aucun log pendant N minutes (cause réelle constatée : lecture
  SSL « au compte-gouttes » qui contourne le timeout=20 de requests → 4 h 40 de
  silence). Branché sur analyse_marche ; `verif_chaines()` compte les
  `watchdog_kill` des dernières 24 h (>= 3 = alerte). Depuis le 07/12 soir
  : BRANCHÉ SUR TOUS LES ROBOTS API avec seuils par robot (~3× période de
  boucle ou ~1,5× la plus longue pause légitime) — analyse_marche 20,
  ventes_auto 15, sniper 15, packs_auto 30 (> REGEN_MAX_WAIT 20 min),
  tresorie 5 min.
- Backoff 429 coordonné (07/12 soir) : table `rate_backoff` de bot.db (ligne
  unique id=1). Un 429 chez UN robot étend une pause GLOBALE (full jitter AWS
  ≤ 300 s, Retry-After serveur respecté dans la borne) que TOUS les robots
  respectent avant leur prochaine requête (`_backoff_attendre` par tranches de
  15 s en rafraîchissant l'activité watchdog) ; décrément d'un cran à chaque
  2xx (`backoff_succes`). Événements : `backoff_coordonne`, `backoff_erreur`
  (repli local). 08/12 soir : écriture durcie — connect_db busy_timeout 15 s
  (5 s effectifs avant, la PRAGMA écrasait le timeout=30), `_backoff_conn`
  timeout 20 s + 3 retries à 1,5 s sur locked, `ecrire_solde` busy_timeout
  15 s + 1 retry (2 nouveaux tests, suite à 79). `verif_bdd()` vérifie la
  lisibilité de la table. Table nouvelle
  → ligne dédiée dans le tableau ci-dessus si elle casse un jour.
- Deal score flip (07/12 soir) : `flip_scan.py` compare le prix demandé de
  chaque enchère ENCORE VIVANTE à la dernière semaine vendue de la carte
  (`price_history` weekly, source site via historique_prix ; sales_cache ne
  contient quasi pas de ventes individuelles) : gap = (moyenne vendue × 0,87 −
  prix)/prix, seuils 30 % (FORTE) / 20 % (affaire), ×1,3 si prix plat
  (variation semaine précédente ≤ 10 %), ≥ 3 ventes/semaine. Lecture seule,
  event `deal_score`. PIÈGE : sales_cache['live'] est quasi vide (2 lignes) —
  ne PAS baser un score de ventes réalisées dessus.
- Écouteur cookie (07/12 soir) : `recoit_cookie.py` (127.0.0.1:8766, lancé par
  demarre_tout) — GET /etat (captcha packs/vente + session KO, mêmes règles que
  panneau._human_state, fenêtre 120 événements) et POST /cookie (userscript v2
  → validation réelle /api/wikibidous → écriture .env atomique ; cookie refusé
  jamais écrit). POST /xhr ajouté le 08/12 (userscript v2.5) : réception des
  POST capturés sur le site (fetch/XHR wrappés) → `xhr_captures.jsonl`
  (plafonné 2 Mo) — endpoint POST : RIEN à tester dans verifie_site.py
  (lecture seule) ; fichier accessoire, la réception de cookie n'en dépend pas.
  Userscript `docs/wikimasters_garde_session.user.js` v2.6 (08/12 soir) : capture
  POST + sur captcha packs clique le VRAI bouton du site (le widget Turnstile
  n'apparaît que si le site initie son flow — un POST aveugle 403 ne le fait
  jamais apparaître, cause du raté du 08/12 20:01) puis détecte le succès par
  DOUBLE signal (capture du POST 200 OU modale paquet ouverte dans le DOM).
  Reload « session expirée » durci : signal dur = 401 confirmé au ping (2
  vérifications à 4 s) OU « expirée » dans une modale ; anti-boucle 90 s /
  4 par 15 min conservé ; un « __boot__ » est poussé 10 s après chaque
  chargement de page (chaîne userscript→écouteur vérifiable dans
  xhr_captures.jsonl + event `xhr_captures` dans log.jsonl).
  **Userscript v2.7 (08/12 nuit) — fix renouvellement auto du token** : le
  cookie part désormais au CHARGEMENT de la page ET toutes les 15 min, lu EN
  DIRECT dans document.cookie (cookies `sb-*` NON-httpOnly, vérifié
  moz_cookies le 08/12 — refresh_cookie.py les lit aussi) ; l'ancienne voie
  « Set-Cookie des réponses du ping » ne sortait quasiment jamais de cookie
  (0 event cookie du 07/12 20:27 au 08/12 22:31, un seul cookie_refuse de 214
  caractères le 07/12) ; fallback Set-Cookie par GET de page via GM si le
  cookie devient httpOnly un jour. Tests : `node
  outils/test_userscript.js docs/wikimasters_garde_session.user.js` (9 checks,
  navigateur simulé, code 0 attendu) + `python outils/test_chaine_cookie.py`
  (COPIE de recoit_cookie.py sur 8767 + .env de TEST + `_valide` stub —
  jamais la prod, jamais de POST test vers 8766).
  `verif_recoit_cookie()` vérifie le port 8766. N'automatise
  JAMAIS la vérification humaine elle-même.
- blacklist.txt : donnée applicative VIVANTE — appends only (jamais réécrit
  entier, jamais archivé) ; la table `blacklist` ne reçoit que les refus
  postérieurs à sa création, le fichier reste la source de lecture des robots.
- Garde anti-double-lancement panneau (07/12/2026) : `panneau.py` (bloc
  `__main__` UNIQUEMENT, jamais à l'import) écrit `.panneau_lock` (PID) dans le
  projet, tue l'instance précédente via `tuer_precedent()` (motif `dashboard.py`
  : taskkill + CREATE_NO_WINDOW) et supprime le lock en `finally` — deux
  ThreadingHTTPServer pouvaient écouter 8765 en même temps (SO_REUSEADDR sous
  Windows). Si verifie_site.py veut l'état du panneau un jour : lire ce lock
  (PID + tasklist), ne JAMAIS le supprimer ni le modifier.
- Bouton « 🚫 Jamais » (07/12/2026) : route POST `/api/action` `type=jamais`
  dans panneau.py (annule l'enchère active via api_delete + refuse les
  propositions + blacklist durable table `blacklist` + blacklist.txt) ;
  boutons ajoutés dans static/app.js sur les lignes Ventes en cours /
  enchères (`data-sys="jamais"`). Route POST : RIEN à tester dans
  verifie_site.py (lecture seule).
- Boucle vérifier-corriger du 07/12 soir (3 auditeurs + 2 correcteurs, 77/77
  tests) : veille moderne Windows (Kernel-Power 506 Idle Timeout) tuait la
  stack en boucle DESPITE SetThreadExecutionState → `powercfg -change
  standby-timeout-ac 0` (et -dc 0) appliqué — à re-vérifier après toute
  mise à jour Windows/énergie ; `PRAGMA busy_timeout=5000` sur toutes les
  connexions (wiki_api.connect_db + wrapper panneau) + throttle 60 s des
  écritures `solde_reel` du panneau (1272 « database is locked »/24 h) ;
  `drain_accepted` refuse les interdits (blacklist ∪ vente_stop) AVANT le
  test de slots — une carte interdite acceptée était vendue quand la file
  était pleine (N64 421 wb) ; les ids de `vente_stop` ne filtrent jamais par
  sous-chaîne de titre (réservé à la blacklist) ; `REFRESH_COOKIE_EVERY`
  90→45 min (tokens vécus 40-60 min) ; do_POST du panneau enveloppe les
  dispatchs (500 + « erreur interne ») et répond « id de carte manquant ».
- Bouton « ⏸ Pause » (07/12/2026 soir) : route POST `/api/action`
  `type=pas_vente` (même geste que Jamais — annule l'enchère, refuse les
  propositions — MAIS sans blacklist) + `type=reprendre_vente`. La carte va
  dans la table `vente_stop` de bot.db (réversible) et sort de la liste de
  vente : `ventes_auto.interdits_vente(db)` = `blacklist_complet() ∪
  vente_stop_db()` est le filtre unique utilisé par `candidates()` et
  `drain_accepted()`. Section « ⏸ Vente suspendue » dans le panneau (onglet
  Ventes) avec bouton « ▶ Reprendre » (`data-sys="reprendre_vente"`). Tests :
  `TestVenteStop` (4) + `TestPanneauPause` (3). Route POST : RIEN à tester
  dans verifie_site.py.
