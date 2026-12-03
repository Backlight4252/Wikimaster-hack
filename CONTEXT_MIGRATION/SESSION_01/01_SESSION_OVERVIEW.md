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
