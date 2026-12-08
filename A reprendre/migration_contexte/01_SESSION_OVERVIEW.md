# 01_SESSION_OVERVIEW — Vue d'ensemble (fusion des 4 jeux)

## Le projet

**Wikimaster-hack** : suite de robots personnels d'arbitrage pour le jeu
[Wiki Masters](https://www.wiki-masters.com) (backend Supabase `cyrxjeppjqsxxjayfrur.supabase.co`). Le joueur collectionne des cartes Wikipédia, les vend aux enchères sur un marketplace, et gagne des « wikibidous » (wb, la monnaie). Le bot scanne le marché, estime le prix des cartes par une cascade statistique, ouvre les boosters, met en vente (mode propositions puis listing continu), snipe les enchères sous-évaluées, gère la trésorerie vers un compte secondaire, et se pilote par un panneau web local (WikiPanneau, 127.0.0.1:8765) + un dashboard HTML généré.

La suite automatise ([D97106] 01, formulation de référence) :
- **analyse_marche.py** — scan continu du marketplace, détection des ventes réelles, alimentation de `sales_cache`/`market_state`/analytics.
- **wiki_api.py** — bibliothèque commune : API site, base SQLite, cascade d'estimation des cartes, verrous de sécurité, journalisation JSONL.
- **ventes_auto.py** — scoring de la collection, file de propositions, mise en vente (auto ou après validation), re-vérification blacklist.
- **sniper.py** — snipe les enchères sous-évaluées finissantes ; V2 = mise planifiée T-15 s.
- **packs_auto.py** — ouverture de boosters.
- **tresorie.py** — plafond de trésorerie : excédent au-dessus de 100 wb drainé vers le compte secondaire `Wikimaster727272`.
- **panneau.py** — dashboard web local (127.0.0.1:8765, stdlib uniquement, JS embarqué dans une chaîne Python `PAGE`), portefeuille, graphique, notifications, santé des robots, actions système.
- Lanceurs/utilitaires : `demarre_tout.py/.bat`, `redemarre_tout.bat`, `arrete_tout.bat`, `refresh_cookie.py`, `transferts.py`, `dashboard.py`, outils de modélisation (`modele_prix2.py`, `entrainer_modele.py`, `historique_prix.py`, `flip_scan.py`, `analyse_horaire.py`, `backtest_prix.py`).

**Langue du projet : tout est en français** (code, logs, messages de commit, UI).

## L'utilisateur et son environnement

- Francophone, poste **Windows 11**, répertoire `C:\Users\utilisateur\wikimasters-bot`, Python 3.13, PowerShell 7 (jamais cmd), Firefox (cookies). Détail complet en 02.
- Installe les mises à jour via un **bloc PowerShell** fourni par l'IA : zip de branche via `codeload.github.com` (raw.githubusercontent est en cache chez lui), copie des fichiers, `python -m py_compile`, puis `redemarre_tout.bat` ; vérification par `Select-String -SimpleMatch` et compteurs exacts.
- Comptes du jeu : principal (identifiant jamais partagé) + `Wikimaster727272` (id `9bb6f392`) qui reçoit l'excédent.

## Les 5 sessions documentées par les jeux fusionnés

| Session (tag) | Quoi | État à la fin (résumé) |
|---|---|---|
| **[S01]** Développement initiale | Création/import du code (dump de 13 fichiers), PR #1 draft, 409 listing, WikiPanneau v5→v13, sniper V2, transferts, trésorerie, captcha, `AUTO_LISTE=1` | En production chez l'utilisateur (état 2026-12-02, OBSOLÈTE) : 5 robots + panneau + chaîne 6 h ; 5 ventes ≈ 142 wb ; PR #1 fusionnée dans `main` (`9c74107`, 2026-12-03 10:35) |
| **[S01bis]** Sécurisation + passe 3 interface | Audit AUD-01→32 → programme P0→P3 (passe 1 `77edb15`, rapport `4a4372c`, passe 2 `a3b89fb`, test `889237a`), fusion PR #1, passe 3 UI (`d5738f9`, 64 tests) + correctifs lanceur (`2861f2e`, `d9e8ce4`, `fd0f48a`), draft PR #2 | `main` = passes 1+2 ; `vibe/ui-harmonisation-caf032` @ `fd0f48a` = passe 3 ; PR #2 draft ouverte, non fusionnée ; 64/64 tests verts (sandbox et machine) |
| **[MIG]** Audit visuel indépendant | Audit du dashboard WikiPanneau **réellement rendu en navigateur** (desktop + mobile), rapport destiné à un auditeur indépendant, 0 fichier modifié | 10 sections analysées, 10 erreurs cataloguées (3+ mesurées en navigateur), 10 améliorations prioritaires ; livrables : rapport md, PDF 45 p. (36 captures), JSON, script, guide — bibliothèque Mistral « Audit WikiPanneau 2026-12-03 » ; `main` @ `9c74107` propre ; les 10 erreurs restent ouvertes |
| **[S01-(1)]** UI « trading sombre » | Refonte visuelle v14 des deux UI (ambre `#ffb02e` sur charbon, Bahnschrift/Cascadia), QA navigateur headless (6 onglets × 1440/390 px), correctifs mobiles dashboard, `fraicheur()` sur tous les onglets | Branche `vibe/trading-sombre-ui-35140e` (2 commits `bf4d465`, `64c94e3`), **PR #3 draft** ; v14 déployée chez l'utilisateur (compteurs validés) après une fausse manœuvre de rollback corrigée ; en attente : validation des polices par l'utilisateur, arbitrage PR #2 vs #3 |
| **[D97106]** Développement continue | Phases A-D (enchères manuelles, database locked, timeout /api/state, trésorerie 252 wb), Lot 6 (dashboard + sniper V2), 401 auto-récupération, trésorerie « tout l'excédent », blacklist contournée, lot prix/estimations | `vibe/import-scripts-f63679` @ `3c60099` poussée et installée chez l'utilisateur (compteurs tous conformes) ; en attente des observations des nouveaux prix SR |

⚠ Conflit entre jeux : chaque jeu intitule sa session « SESSION_01 » (ou n'utilise pas de nom) ; les 5 périmètres ci-dessus sont distincts. Ordre relatif établi : [S01] → [S01bis] passe 3 (PR #2 ouverte) → [S01-(1)] (v14) ; [MIG] audite `main` @ `9c74107` (donc après la fusion PR #1, avant la v14) ; [D97106] est postérieur à [S01bis] (le `.env` utilisateur y a `SNIPER_BID_OK=1` et `TREASURY_AUTO=1`, posés pendant la session). L'ordre [D97106] / [MIG] / [S01-(1)] n'est pas établi par les jeux (INCONNU).

## Objectifs portés par les sessions

[D97106] (tous livrés et confirmés sauf mention) :
1. Dashboard fonctionnel et fiable (graphe, notifications, heures réelles du site, santé robots). ✅ livré + confirmé
2. Détection des enchères placées manuellement sur le site. ✅ livré + confirmé
3. Stabilité (database locked, timeout /api/state). ✅ livré + confirmé
4. Plafond de trésorerie strict 100 wb, drain automatique, sans verrou anti-doublon. ✅ livré + confirmé (drain 174→100, POST 201, échange accepté)
5. Sniper V2 : mise planifiée 15 s avant la fin, 409 « terminée » = cas normal. ✅ livré
6. Blacklist fiable (ID **et** titre) au moment de la mise en vente. ✅ livré + confirmé
7. Prix/estimations justes (Porsche 959 Super Rare vendue 6 wb alors que le marché SR est ~55 wb). ✅ livré (commits `f93bea8` + `3c60099`), installé et vérifié par compteurs

[MIG] : audit indépendant du dashboard tel que réellement rendu dans un navigateur (pas une revue de code), toutes pages/onglets, desktop + mobile, rapport structuré pour un auditeur indépendant ; contraintes strictes : **aucune modification de fichier, aucune correction**, blocage POST/PUT/PATCH/DELETE pendant les tests, aucune action modifiant le compte WikiMasters.

[S01] (objectifs métier de l'utilisateur) : garder les cartes « intéressantes », transférer le reste et l'argent vers `Wikimaster727272` par sûreté ; vendre en continu au meilleur prix pour maximiser les wb ; rythme « hackathon » ; pas d'achat hors flip futur (marge ×1,5 minimum) ; packs gratuits (coût d'acquisition 0) ; **aucuns frais de vente constatés** (daté 2026-12-02) ; rester **discret** vis-à-vis du serveur (rythme humain, pas de contournement).

[S01bis] : transformer un audit technique indépendant (32 anomalies AUD-01 à AUD-32) en **programme réel de correction** ; esprit critique (vérifier chaque anomalie dans le code courant) ; sécurité absolue ; ordre P0 → fiabilité → archi/perf → UI/UX → améliorations justifiées ; « un test non exécuté ne doit jamais être présenté comme réussi ».

[S01-(1)] : refonte visuelle « trading sombre » des deux interfaces avec QA par captures réelles (navigateur headless), puis livraison et déploiement sur la machine de l'utilisateur. Choix du questionnaire : cible = les deux interfaces ; direction = « trading sombre » ; animations sobres.

## Contraintes structurelles à retenir

- **Sécurité à opt-ins multiples** ([D97106] 01 + [S01bis] 03) : `WIKI_DRY_RUN=0` + `WIKI_ALLOW_WRITES=1` requis pour toute écriture ; `SNIPER_BID_OK`, `TREASURY_AUTO`, `AUTO_LISTE` sont des opt-ins **dédiés** (défaut 0) que le verrou global ne couvre jamais. État du `.env` utilisateur connu en fin de [D97106] : `WIKI_DRY_RUN=0`, `WIKI_ALLOW_WRITES=1`, `TREASURY_AUTO=1`, `SNIPER_BID_OK=1` (tous posés) + `AUTO_LISTE=1` ([S01] D17, confirmé [S01bis]).
- **Livraison = zip de branche**, jamais de merge sur main sans validation utilisateur ; messages de commit en français, détaillés, autoporteurs.
- Le sandbox de l'IA peut être réinitialisé (perte de `/tmp` et du clone) : toujours revérifier l'état git avant de reprendre ([D97106]) ; l'environnement navigateur headless est volatile, reconstruisible via le guide de reproduction ([MIG], [S01-(1)]).
- L'utilisateur traite son bot comme un **vrai compte de jeu à protéger** : toute écriture distante est par défaut interdite par le double verrou ([MIG] 01). L'instruction projet permanente citée par [MIG] est une seule ligne : « Optimisation du jeux Wikimaster ».
