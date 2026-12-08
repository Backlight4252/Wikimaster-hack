# 08_ROADMAP — Feuille de route fusionnée (statuts : TERMINÉ / EN COURS / PRÉVU / ENVISAGÉ / ABANDONNÉ / INTANGIBLE)

⚠ Une nouvelle session doit partir de l'état [D97106] (dernier) et des priorités de décision encore ouvertes (arbitrage PR#2/#3 jamais tranché). Ne jamais confondre prévu et réalisé — croiser avec 07.

## En attente immédiate (par session, dans l'ordre)

- **[S01bis]** Décision sur **PR#2** (`vibe/ui-harmonisation-caf032`, draft) : fusion dans `main` (fusion locale `--no-ff` + push, la CLI refusant les merges) et/ou passage ready-for-review. Confirmation du déploiement après `fd0f48a` : Count → 7, robots actifs dans Santé, absence de nouveaux 401, nouveaux KPIs (« Solde réel » se remplit après le premier passage du panneau). Demande EXPLICITE, réponse non reçue.
- **[S01-(1)] — PRIORITÉ n° 1 : arbitrage PR#2 vs PR#3.** Les deux draft PR touchent `dashboard.py` + `panneau.py` (conflit probable : blocs CSS/JS réécrits deux fois). PR#2 = KPIs honnêtes (Solde réel / Valeur collection / Gain réalisé FIFO `wiki_api.gain_realise`), badge UR, nombres fr-FR (dashboard.py, demarre_tout.py, docs/rapport_final.md, panneau.py, tests, wiki_api.py) ; PR#3 = refonte trading sombre + correctifs mobiles (dashboard.py, panneau.py). Options : (a) merger PR#2 puis rebaser/adapter PR#3 ; (b) l'inverse ; (c) fusionner le contenu utile de PR#2 dans PR#3 puis fermer PR#2. **Décision = utilisateur. Ne rien merger sans son accord.**
- **[S01-(1)] Passage de PR#3 en ready-for-review** : condition = validation par l'utilisateur du rendu réel **Bahnschrift/Cascadia Mono** sur sa machine (polices absentes du sandbox). S'il valide : retirer le draft ; s'il signale un défaut : ajuster les piles de polices (fallback).
- **[MIG] Transmission du rapport à un auditeur indépendant** pour seconde analyse critique (annoncée par l'utilisateur ; résultat inconnu de la session). Correction éventuelle des 10 erreurs par une session future : plausible (« pour le moment » du message 1 + historique audit→correction), non demandée à ce jour.
- **[D97106] Observer les nouveaux prix** dans `ventes_auto.log` : propositions SR avec `est ≈ médiane × 0,85` (source `market(SR,...)`) et mise en vente ≥ 30 wb. Si un prix aberrant réapparaît → demander la ligne de log + titre de carte et remonter la cascade pour CE cas. Optionnel : `SELECT DISTINCT rarity FROM auctions_seen` (homogénéité des clés après `3c60099` ; déjà confirmé pour `sales_cache`). Rappel : accepter les échanges sur `Wikimaster727272`. Aucun code à écrire avant retour utilisateur.

## Prévu / en attente de données (EXPLICITE)

1. **`analyse_horaire.py` exploitable** : attendre ≥ 30 ventes `source='live'` pour déterminer les heures chaudes ; ensuite caler durées/départs de listing dessus.
2. **Surveillance du sniper** : vraies enchères récentes ; observer mises, gains, rate-limit ; ajuster `SNIPER_MAX_BID`/`SNIPER_MARGE` avec IL ; mise réelle à T-15 s (`snipe_planifie`) et `cible_perimee` pas encore observées [D97106].
3. **Acceptation des trades sur le 2ᵉ compte** : manuelle sur `Wikimaster727272` (`PATCH /api/trades/{id} {"action":"accept"}` existe côté API mais le compte 2 n'est pas automatisé — reste ainsi sauf nouvelle consigne).
4. **Recalibrage du pricing** : après ~10 ventes réelles supplémentaires, re-mesurer MdAPE / planchers avec IL (premières ventes ≈ 142 wb sur 5 cartes).
5. **Revalider « pas de frais »** : chaque vente est une confirmation ; si des frais apparaissent, refaire l'analyse de marge (le test D abandonné redeviendrait pertinent).
6. **Rotation de vente continue / drain trésorerie / collecte `source='live'`** : en cours sur la machine, non vérifiable à distance.

## Travaux d'audit volontairement non faits (PROPOSÉ, décision utilisateur attendue)

| Anomalie | Contenu | État actuel | Coût estimé | Pourquoi pas fait |
|---|---|---|---|---|
| AUD-13 | Matching des ventes par titre (au lieu de l'id) | Mitigé (matching par id + garde-fous) | Moyen | Mitigation jugée suffisante ; proposition sans réponse |
| AUD-17 | Registre de santé complet des robots | Partiel (onglet Santé) | Moyen-élevé | Phase 5 de la mission ; pas de validation |
| AUD-30 | Refus de démarrer le panneau sans `PANEL_PIN` | Avertissement log | Faible | Comportement actuel accepté ; risque domestique faible |

Si l'utilisateur valide l'un d'eux : traiter **après** l'arbitrage PR#2/#3, nouvelle branche, tests, ordre P1 → P2 → P3. ⚠ Ce sont des choix assumés (`docs/rapport_final.md` §4) — relire avant toute intervention.

## Priorités recommandées par l'audit [MIG] (ordre décroissant, non arbitré)

1. Rendre `render()` tolérant à l'état de repli (Erreur 8) — `?? []` sur `S.pending`/`S.robots` + écran « préparation… » (`panneau.py` ~429, ~1145-1150). Seul bug de blanc permanent silencieux (démarrages 15-40 s).
2. Fraîcheur sur tous les onglets (Erreur 2) — généraliser `fraicheur()` (déjà 1173), libeller « reconstruction ~20 s ».
3. Agrégation Marché de la fiche (Erreur 9) — aligner `weekly` (1238-1242) sur `day`, afficher la période couverte.
4. Mise en page mobile (Erreur 7) — padding < 16 px sous 820 px, tableaux scrollables (1048).
5. Alerte JS brute de la fiche (Erreur 5) — bannière non bloquante cause/action, modèle bannière captcha (1274).
6. État « 0/12 robots » au premier lancement (Erreur 3) — distinguer jamais lancé / en retard / mort, tooltip seuil 15 min (`vivant`, 562).
7. Boutons d'action conditionnés à l'état réel (Erreur 4) — griser l'inapplicable, signaler les échecs, cas non-Windows (`do_action` 671+).
8. Sparklines au resize (Erreur 1) — redraw debouncé (1312).
9. État vide Logs + filtres (Erreur 6) + lien croisé bannière → Logs.
10. Fusionner ou retirer le dashboard legacy (Erreur 10) — sinon chaque correction sera faite deux fois (conditionne le coût des 1-9 ; 1-3 affectent des décisions utilisateur, 4-9 ergonomiques).

## Envisagé (mentionné, jamais engagé — ne pas implémenter sans demande)

- **Flip / revente** : seul achat toléré à terme, **marge ×1.5 minimum** (EXPLICITE IL). Rien d'implémenté ; `flip_scan.py` reste un détecteur d'opportunités. Dépend : frais confirmés (5) + marge.
- **Sniper « get_shape »** [D97106] : affiner la détection de forme d'enchère ; réservé, non commencé, pas de priorité fixée.
- **Appariement des coûts par ID** plutôt que par titre [D97106] : `st["couts"]` apparie `proposals.title` aux titres des notifications (flux_wb) — imparfait en cas d'homonymes ; identifié, non planifié.
- **Migration/nettoyage des anciennes raretés en libellés** [D97106] : uniquement si `best_ask` semble vide.
- **Corriger `docs/schema_bot_db.sql`** [S01-(1)] : le schéma réel est documenté en 03.
- **CI minimale** [S01-(1)] : les 59 tests ne tournent que localement ; jamais demandée (D-12 « pas ajoutée »).
- **Re-tester « serveur coupé » après réouverture du navigateur** (07 §2) ; **réinvestir le pend >300 s de `dashboard.generer()`** (06/A-02).
- **Registre PID/heartbeat** (AUD-17 report) ; **journal de rotation des cookies** si les 401 transitoires réapparaissent ; **ajustement `SNIPER_MAX_BID`/`SNIPER_SOLDE_MIN`** et activation des opt-ins (décision produit, pas technique) ; **utilisation des heures chaudes** pour programmer les ventes (dépend 3.1) ; **enrichissement notification feed** (v3.0, clés `notification_keys`, jamais fait) ; **revalider la clé « collection » de `candidates()`** à la première proposition (v3.0) ; **option livraison zip base64→.txt** si un fichier unique est exigé ; **reformulation lanceur** « arrete, relance » → « sortie propre, relance » (D-22, cosmétique, à regrouper) ; **migration de la branche f63679 vers main** (le flux actuel = installation par zip de branche ; aucune demande de merge) ; **stratégie non-Windows** pour les actions robot (non demandée).

## En suspens (proposé, jamais exécuté)

- **Purge des lignes `sb-` du `.env`** (`clean_env.py`) — D26. Attention : `refresh_cookie.py` réécrit le token ; ne purger qu'avec IL et backup.

## Abandonné / refusé (ne pas ressusciter ni re-proposer sans justification)

- **Bouton de saisie manuelle d'enchères** (D-18) — refus explicite (« je voulais que le scripte détecte... c tout »).
- **Verrou anti-doublon trésorerie** (D-17) — remplacé par « tout l'excédent part » (D-05).
- **Test D low-end des frais** — remplacé par l'observation directe « pas de frais ».
- **Formulaire de vente manuelle du panneau** — reverté (`444b11e`, D25) ; couvert par l'archivage du panneau.
- **Seuil de prix 100 wb** — remplacé par le scoring v2 (D03).
- **Mode « ok manuel » pour la vente** — remplacé par `AUTO_LISTE=1` (D17) ; la sémantique ✓/⚡/✗ subsiste seulement si IL repasse en mode propositions.
- **Habillage vert v13, gradient bleu/violet dashboard, `--acc2`** — remplacés par v14 ambre.
- **Footer dans le panneau** (D-09, choix assumé) ; **ajout de dépendances pip** (D-13) ; **`git pull` comme mode de déploiement** (D-10) ; **CI** (D-12, sauf demande).

## Terminé (ne pas refaire — référence 07)

Import GitHub + README + .gitignore (PR#1) ; panel v13 puis v14 ; vente continue, scoring v2 ; sniper V2, trésorerie auto, transferts 201 ; durcissement P0-P4 (59 puis 64 tests, AUD-01..32 traités sauf 3 choix assumés) ; fixes majeurs (409 listing, dashboard vide, trésorerie fantôme, doubles pythonw, slots fantômes) ; audit visuel + livrables ; refonte v14 + déploiement ; prix/trésorerie/blacklist/401 (`3c60099`).

## Intouchables (non négociables)

Refus définitif du contournement captcha (D16/D30) ; aucun token/cookie en clair, HAR uniquement via `nettoie_har.py` ; double verrou d'écriture + opt-ins dédiés (écrire sur le compte = opt-in `.env` que SEUL l'utilisateur pose) ; discrétion serveur (human_sleep, 429 respecté).

## Dépendances

1. Arbitrage PR#2/#3 **avant** tout nouveau travail sur `panneau.py`/`dashboard.py` (sinon conflits garantis). 2. Validation polices **avant** ready-for-review PR#3. 3. Heures chaudes ← ventes live → influe listing et sniper. 4. Recalibrage pricing ← ventes → conditionne flip. 5. Flip ← frais confirmés + marge ×1.5. 6. Toute livraison recalcule les compteurs `Select-String` (D-11) et bump la version (v14 → v15 si refonte, D-15). 7. Règle de boucle [D97106] : diagnostic sur logs → fix minimal → test sandbox → commit+push → bloc PowerShell + compteurs → confirmation ; ne pas entamer les items « réservés » sans rappel de l'utilisateur. 8. Règles de correction UI [MIG] : respecter D-02/D-03/D-06, préserver les points forts (06 §4), tester en rendu réel (norme établie D-08/D-14, réutiliser `guide_reproduction_audit.md`).
