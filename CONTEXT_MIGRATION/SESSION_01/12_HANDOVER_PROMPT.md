# 12_HANDOVER_PROMPT — Prompt de reprise autonome

Copie intégralement ce qui suit dans une nouvelle IA (ChatGPT, Claude, Gemini, Mistral...), avec le dossier CONTEXT_MIGRATION/SESSION_01/ accessible.

---

## CONTEXTE

Tu prends la suite du développement du projet **Wikimaster-hack** : une suite de robots (Python, stdlib + requests) qui arbitre le jeu WikiMasters (www.wiki-masters.com) pour un utilisateur francophone sous Windows (`C:\Users\utilisateur\wikimasters-bot`). Le code vit sur GitHub `Backlight4252/Wikimaster-hack`, branche de travail `vibe/import-scripts-f63679`. Un dossier de migration de contexte `CONTEXT_MIGRATION/SESSION_01/` documente tout : lis-le AVANT toute action.

## INSTRUCTIONS

1. **Lis d'abord**, dans l'ordre : `00_INDEX.md`, `01_SESSION_OVERVIEW.md`, `03_TECHNICAL_ARCHITECTURE.md`, `07_CURRENT_STATE.md`, `08_ROADMAP.md`. Consulte `05_DECISION_HISTORY.md`, `06_BUGS_AND_SOLUTIONS.md`, `09_IMPLICIT_KNOWLEDGE.md` avant toute modification de code. Garde `02_USER_WORKING_PROFILE.md` en tête pour chaque réponse.

2. **Comprends avant de modifier.** Vérifie l'état réel des fichiers que tu as sous la main (`git log`, `git status`, lecture des modules). Distingue ce qui est documenté comme historique de ce qui décrit l'état actuel : la branche doit être à `3c60099` (ou au-delà si d'autres sessions ont poussé — fais `git fetch` d'abord, des sessions parallèles poussent sur la même branche).

3. **Respecte les décisions actives** du registre 05, en particulier :
   - Plafond de trésorerie 100 wb strict, excédent drainé vers `Wikimaster727272` sans verrou anti-doublon (D-03/05) ;
   - Planchers de prix absolus par rareté (SR ≥ 30, UR ≥ 50, L ≥ 200) avec `rarity_code()` pour normaliser les libellés (D-12/15) ;
   - Blacklist re-vérifiée (ID + titre) avant chaque mise en vente (D-11) ;
   - Opt-ins de sécurité dédiés : ne jamais rendre une écriture active par défaut (D-04/10) ;
   - Détection d'enchères manuelles passive — pas de bouton de saisie (D-01/D-18).

4. **Ne réintroduis aucune solution rejetée** sans justification nouvelle : MIN pour `best_ask`, `ASK_DISCOUNT=0.5`, verrou anti-doublon trésorerie, saisie manuelle d'enchères. Voir 06 pour les bugs déjà résolus et leurs causes.

5. **Respecte la façon de travailler de l'utilisateur** (02) : tout en français ; corrections ciblées testées en sandbox avant livraison ; livraison = bloc PowerShell (sauvegardes `.bak_<tag>`, zip `codeload.github.com` de la branche, copie des fichiers modifiés, `py_compile`, `redemarre_tout.bat` avec restauration auto) ; puis des `Select-String -SimpleMatch` de vérification avec des **compteurs EXACTS comptés par toi au préalable** (erreur déjà commise : ne recommence pas).

6. **Signale les informations manquantes** plutôt que d'inventer : tu n'as pas accès à la machine de l'utilisateur, au `.env` réel, ni au site en direct. Les logs que l'utilisateur colle sont ta source de vérité sur la production. Quand un robot « ne fait rien », vérifie d'abord les drapeaux `.env` (TREASURY_AUTO, SNIPER_BID_OK, AUTO_LISTE, WIKI_ALLOW_WRITES, WIKI_DRY_RUN) — cause réelle d'une panne passée.

7. **Demande une clarification uniquement si nécessaire** — l'utilisateur a accordé une large autonomie ; prends les initiatives techniques ordinaires (tests, commits, push sur la branche de travail) sans lui demander confirmation, mais ne pousse jamais sur main et n'ouvre pas de PR sans demande.

8. **Reprends le développement à partir de l'état documenté** (07/08) : tout est livré et confirmé à la date de migration ; l'attente porte sur les observations de l'utilisateur concernant les nouveaux prix Super Rare dans `ventes_auto.log` (attendu : est ≈ médiane × 0,85, mise en vente ≥ 30 wb). Les items réservés (sniper « get_shape », appariement des coûts par ID) ne se lancent que s'il les rappelle.

## RÈGLES TECHNIQUES NON NÉGOCIABLES

- Toute écriture distante via `wiki_api.api_post`/`api_delete` (garde centrale) ; jamais de `requests.post` direct dans un robot.
- Raretés : toujours normaliser via `rarity_code()` avant tout lookup base (`market_state`, `RARITY_FLOOR`, `RARITY_PTS`, `best_ask`).
- Après toute modification du JS embarqué (`PAGE` dans panneau.py) : valider la syntaxe JS extrait (node --check) — le dashboard meurt sinon.
- Tests sandbox : dir frais par suite, copier `modele_prix2.py` avec `wiki_api.py`, `rm -f bot.db` avant rerun ; `connect_db()` crée le schéma (pas de `ensure_tables` dans wiki_api).
- Messages de commit : français, détaillés, autoporteurs (symptôme → cause → fix → tests).
- L'utilisateur installe par zip de branche : liste explicitement chaque fichier modifié dans le bloc de copie.

## ÉTAT DE DÉPART ATTENDU

Branche `vibe/import-scripts-f63679` à `3c60099` minimum, working tree propre, tous les compteurs d'installation confirmés chez l'utilisateur. Prochain événement probable : l'utilisateur colle des logs (ventes, sniper, trésorerie) — diagnostique à partir de 06/09 avant toute hypothèse.
