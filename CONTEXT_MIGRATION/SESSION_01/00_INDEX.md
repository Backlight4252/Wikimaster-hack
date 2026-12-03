# 00_INDEX — Migration de contexte, SESSION_01

**Projet :** Wikimaster-hack — suite de robots d'arbitrage pour le jeu WikiMasters
**Dépôt :** GitHub `Backlight4252/Wikimaster-hack`, branche de travail `vibe/import-scripts-f63679`
**Session documentée :** SESSION_01 (couvre l'intégralité de la collaboration connue, phases A → lot prix/estimations inclus ; les dernières actions confirment l'installation du lot prix chez l'utilisateur)
**Date de l'extraction :** fin SESSION_01, après commit `3c60099` et confirmation d'installation par l'utilisateur

## Présentation de l'extraction

Ce dossier reconstitue la mémoire complète de la session : historique, décisions, architecture, bugs, profil utilisateur, connaissances implicites. Il vise à permettre à une IA étrangère au projet de reprendre le travail avec une perte de contexte minimale.

## Liste des fichiers produits

| Fichier | Contenu |
|---|---|
| `00_INDEX.md` | Ce fichier |
| `01_SESSION_OVERVIEW.md` | Vue d'ensemble : projet, objectifs, état actuel |
| `02_USER_WORKING_PROFILE.md` | Profil de collaboration de l'utilisateur |
| `03_TECHNICAL_ARCHITECTURE.md` | Architecture technique réelle et vérifiée |
| `04_PROJECT_HISTORY.md` | Historique chronologique complet |
| `05_DECISION_HISTORY.md` | Registre des décisions (D-01 à D-16) |
| `06_BUGS_AND_SOLUTIONS.md` | Registre des bugs et résolutions |
| `07_CURRENT_STATE.md` | État réel actuel, fonctionnalités, problèmes ouverts |
| `08_ROADMAP.md` | Restant à faire, envisagé, abandonné |
| `09_IMPLICIT_KNOWLEDGE.md` | Règles tacites, pièges, dépendances cachées |
| `10_UPDATE_PROMPT_AUDIT.md` | Audit des documents de mise à jour retrouvés |
| `11_SOURCE_REGISTER.md` | Sources consultées, limites d'accès |
| `12_HANDOVER_PROMPT.md` | Prompt de reprise autonome |
| `13_EXTRACTION_AUDIT.md` | Contrôle qualité de l'extraction |
| `14_ARTIFACTS/` | Artefacts historiques préservés : script de test 8/8 + sortie réelle, journal des commits, messages de commit, blocs d'installation PowerShell livrés et confirmés |

## Ordre de lecture conseillé

1. `01_SESSION_OVERVIEW.md` — comprendre quoi et pour qui.
2. `03_TECHNICAL_ARCHITECTURE.md` — comprendre comment c'est construit.
3. `07_CURRENT_STATE.md` — où on en est exactement.
4. `08_ROADMAP.md` — ce qu'il reste à faire.
5. `12_HANDOVER_PROMPT.md` — pour démarrer.
6. Le reste en référence ponctuelle (décisions : `05` ; avant de toucher à un module : `06` et `09`).

## Périmètre des sources

- L'historique de conversation disponible : **partiellement reconstitué** — le tout début de la collaboration (phases antérieures aux messages visibles) provient de résumés de session structurés inclus dans le contexte, pas de messages verbatim. Voir `11_SOURCE_REGISTER.md` § limites.
- Le dépôt sandbox `/workspace/github__Backlight4252__Wikimaster-hack` (clone complet, branche `vibe/import-scripts-f63679` à `3c60099`).
- Les branches distantes (`origin/main`, `origin/vibe/ui-harmonisation-caf032`).
- Les bacs de test sandbox `/tmp/pt7`…`/tmp/pt10` (dont `/tmp/pt10/test_prix.py`, 8/8 PASS).
- Aucun accès : machine Windows de l'utilisateur (`C:\Users\utilisateur\wikimasters-bot`), site WikiMasters en direct, `bot.db` réel de l'utilisateur, contenu réel du `.env` utilisateur.

## Limites de l'analyse

- Les dates : le système de l'utilisateur affiche des horodatages `2026-12-03` ; c'est la référence temporelle utilisée.
- Certaines décisions très anciennes (avant les résumés disponibles) sont documentées par leurs effets (commits) plutôt que par leur délibération.
- Le contenu du `.env` utilisateur n'est pas connu valeur par valeur (secrets protégés) ; les drapeaux actifs sont connus par les logs (`tresorie_start auto=True writes=ON`).
