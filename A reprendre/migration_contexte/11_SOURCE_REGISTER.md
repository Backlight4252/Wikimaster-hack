# 11_SOURCE_REGISTER — Registre des sources (fusion des 4 registres + variantes)

> Cette fusion repose sur les 4 registres d'origine + la variante (1) de SESSION_01. Chaque jeu a consulté ses propres sources ; ici, tout est repris avec son origine. Les sources « machine de l'utilisateur » n'ont JAMAIS été accédées directement par aucune session : tout ce qui les concerne vient de sorties/logs collés.

## Sources par jeu

### [S01] — Sources consultées
| Source | Emplacement | Ce qui en a été tiré | Statut |
|---|---|---|---|
| Export de conversation | `Y9XGSIpc-vibe-2026-12-03.md` (173 messages, ~475 KB, exporté 2026-12-03 21:52) | Prompt v3.0, dump des 13 fichiers, chronologie, décisions, bugs, préférences (condensé intermédiaire `/tmp/conv_c2.txt`) | VÉRIFIÉ — lu en entier |
| Dépôt Git `Backlight4252/Wikimaster-hack` (main @ `9c74107`) | lecture directe | Code, tests, docs, git log complet (62 commits) | VÉRIFIÉ |
| `README.md`, `docs/rapport_final.md`, `docs/configuration_securite.md`, `docs/schema_bot_db.sql` (15 tables + comptes de lignes à l'import) | dépôt | Architecture, audit AUD-01..32, verrous/opt-ins, schéma | VÉRIFIÉ (lus) |
| `tests/test_securite.py` (896 lignes, 59 tests) | dépôt | Couverture des garde-fous (présence + entêtes) | VÉRIFIÉ |
| `git log` (`77edb15`, `4a4372c`, `a3b89fb`, `50694b3`, `889237a`, `9c74107`, `654ba48`, `4f44c47`…) | dépôt | Chronologie de la session parallèle | VÉRIFIÉ |
| Code des modules (`wiki_api.py`, `ventes_auto.py`, `sniper.py`, `tresorie.py`, `transferts.py`, `panneau.py`, `demarre_tout.py`…) | greps ciblés + lectures | Variables d'env, gardes, cascade, opt-ins | VÉRIFIÉ |

### [S01-(1)] — Sources consultées (et contrôle de préservation)
| Source | Accès | Tirage | Statut |
|---|---|---|---|
| Historique de la conversation (SESSION_01) | direct, complet | brief design, questionnaire, patch UI, setup sandbox, audits, bugs, déploiement, fausse manœuvre | VÉRIFIÉ/EXPLICITE |
| Clone `/workspace/github__Backlight4252__Wikimaster-hack` | lecture+git | code v14 (panneau.py 1351 l., dashboard.py 381 l., wiki_api.py 585 l.), tests, docs | VÉRIFIÉ |
| `git log` complet (25+ commits), branches, `git status` | direct | époque A, commits `bf4d465`/`64c94e3` | VÉRIFIÉ |
| `gh` API : PR#1 (MERGED), #2 (OPEN draft), #3 (OPEN draft) — titres, fichiers, lignes | direct | état des PR, chevauchement #2/#3 | VÉRIFIÉ |
| `docs/rapport_final.md`, `docs/configuration_securite.md` | lecture | programme P0→P3, double verrou, opt-ins, risques résiduels | DOCUMENTÉ |
| `docs/schema_bot_db.sql` | lecture | déclaré **OBSOLÈTE** (ne correspond pas à la DB réelle) | OBSOLÈTE |
| `tests/test_securite.py` | exécution | 59/59 OK | VÉRIFIÉ |
| Schéma réel `bot.db` | PRAGMA sur la copie `/tmp/wm-audit` | colonnes réelles (12/15/10/8/10/14) | VÉRIFIÉ |
| Artefacts sandbox `/tmp/wm-audit`, `/tmp/run_in_ns.sh`, `/tmp/libs`, `/tmp/audit*.json`, `/tmp/audit.py` | lecture | preuves du setup + résultats | VÉRIFIÉ |
| Captures `/workspace/.qa-shots/*.png` | analyse d'image + pixels PIL | validation visuelle v14 | VÉRIFIÉ |
| `ARTEFACTS/` (copie de `/tmp` faite en fin de session : `audit.py`, `run_in_ns.sh`, `audit2/`, `audit3/`, `audit_results{,2,3}.json`, `captures_qa/`) | lecture | preuves durables | VÉRIFIÉ — **scan anti-secrets réalisé : aucun token/cookie/mot de passe détecté** |
| `.gitignore` | lecture | secrets/DB/logs/artefacts exclus | VÉRIFIÉ |

### [S01bis] — Sources consultées + git log vérifié
| Source | Chemin / accès | Utilité |
|---|---|---|
| Historique de conversation | contexte de session (intégral) | décisions, diagnostics, échanges |
| Dépôt git local | `/workspace/github__Backlight4252__Wikimaster-hack` | code réel, `git log --all` vérifié |
| Branche de travail | `vibe/ui-harmonisation-caf032` (HEAD `fd0f48a`) | passe 3 + correctifs lanceur |
| `main` | `9c74107` (merge PR#1) | état fusionné des passes 1+2 |
| Rapport d'audit | `/mnt/vibefs/uploads/ec9ae713-9471-4d82-800f-0223e6fbfc16/pyuXErHb-Rapport_Audit_WikiMasters.md` | 32 anomalies AUD-01→AUD-32 |
| Sauvegarde pré-session | `/workspace/work/sauvegarde_originale/` (code d'origine, ~34 fichiers) | rollback indépendant |
| Docs du dépôt | `docs/rapport_final.md`, `docs/configuration_securite.md`, `docs/schema_bot_db.sql` | bilan, sécurité, schéma |
| Tests | `tests/test_securite.py` (64 tests, `grep -c "def test_"` = 64 VÉRIFIÉ) | filet de sécurité |
| Sorties PowerShell utilisateur | collées (13:15, 14:15-14:20, 15:30-15:40, 18:00-19:06) | état réel de sa machine |

**Historique git vérifié** (extrait `git log --all --oneline`, VÉRIFIÉ) : `fd0f48a` → `d9e8ce4` → `2861f2e` → `d5738f9` → `9c74107` (merge PR#1) → `50694b3` → `889237a` → `a3b89fb` → `4a4372c` → `77edb15` → `4f44c47` → `654ba48` → `a206517` → `1aff227` → `162c276` → `4e69b8e` → `787bb71` → `444b11e` (revert) → `bde9bd7` → `1e68ad6` (…hist. antérieur). Copie intégrale dans `artefacts/git_log_complet.txt`.

### [MIG] — Sources consultées
| Source | Chemin / identifiant | Tirage |
|---|---|---|
| Dépôt Git (main, HEAD `9c74107`, propre) | `/workspace/github__Backlight4252__Wikimaster-hack` | arborescence, 24 modules Python, docs, tests ; `git status`/`git log` |
| `panneau.py` (1 346 l.) | dépôt | architecture UI, lignes de référence (TRAD 41+, compute_state 403-560, repli 429, `vivant` 562, do_action 671, media query 1048, JS 1075+ (resize 1312), bind 1342) |
| `dashboard.py` (367 l.) | dépôt + rendu contrôle | dashboard legacy, JSONP, génération `dashboard.html`/`dashboard_data.js` |
| `wiki_api.py` (585 l.) | dépôt | cascade d'estimation, double verrou, api_get, human_sleep |
| `README.md` | dépôt | rôles des modules, lancement Windows, PIN, sécurité |
| `docs/rapport_final.md` | dépôt | historique pré-session : audit initial 14 anomalies, corrections P0→P3, AUD-01→32, choix documentés |
| `docs/configuration_securite.md`, `docs/schema_bot_db.sql` | dépôt | verrous/opt-in/stop.txt/résultats incertains ; tables, `price_history` buckets jour |
| `tests/test_securite.py` | dépôt | existence des 59 tests (contenu non relu intégralement) |
| Artefacts d'audit | `/workspace/.vibe/audit/` | rapport (25,4 Ko), `A/B_results.json` (17,7/22 Ko, relus pendant l'extraction), 52 captures, script, guide |
| Environnement de test | `/tmp/wm-audit`, `/tmp/run_in_ns.sh`, `/tmp/seed_db.py`, `/tmp/make_pdf.py`, `/tmp/zipsrc`, `/tmp/libs` (71 paquets), `/tmp/debs` | recette, seed, génération PDF |
| Historique de conversation | 8 messages utilisateur + réponses | demandes, corrections, décisions, résultats — pas de transcription fichier |
| Bibliothèque Mistral | « Audit WikiPanneau 2026-12-03 », id `01a23d54-03e8-7329-aa55-2afe8be11156` | 7 documents publiés (vérifiés via get_document/list) |
| Mesures d'exécution | traces (curl→201, HTTP 201 uploads, zip 3 859 222 o, PDF 3 377 919 o / 45 pages) | faits vérifiables |

### [D97106] — Sources consultées
| Source | Accès | Tirage |
|---|---|---|
| Historique de conversation (messages récents + réponses) | direct | phases 401/trésorerie/blacklist/prix verbatim ; blocs PowerShell ; logs |
| Résumés de session structurés (début de contexte) | direct | phases A-D, Lot 6, contexte technique, décisions anciennes (pas de verbatim) |
| Dépôt (branche `vibe/import-scripts-f63679` @ `3c60099`) | direct, VÉRIFIÉ | architecture, constantes, fonctions, schéma DB, git log complet, diff des commits |
| `git log` des branches `origin/main`, `origin/vibe/ui-harmonisation-caf032` | direct | historique des sessions parallèles |
| `docs/rapport_final.md`, `docs/configuration_securite.md`, `README.md`, `blacklist.txt` | direct | programme d'audit, règles, présentation |
| `tests/test_securite.py`, `docs/schema_bot_db.sql` | listés (non lus intégralement) | existence et rôle |
| Bacs `/tmp/pt7`…`/tmp/pt10` | direct | tests réalisés, `/tmp/pt10/test_prix.py` 8/8 |

## Sources NON accessibles (union — INCONNU, ne pas inventer)

1. **La machine Windows 11 de l'utilisateur** (`C:\Users\utilisateur\wikimasters-bot`) : `bot.db` réel (446 cartes, 34 493 enchères, 1 072 ventes à un instantané cité par la conversation [S01-(1)] — non re-vérifiables), `.env` de production (valeurs — `wikipanneau` jamais lu, interdit), logs actuels, `redemarre_tout.bat` réel, polices Bahnschrift/Cascadia (rendu non vérifié). Dernière sortie collée = seule fait foi ; état après 2026-12-02 ~20:50 = INCONNU [S01].
2. **Le site WikiMasters en direct** : aucun appel API pendant les extractions ; le compte réel reste non authentifié (401 sans cookie) [MIG] — les « faits API » sont ceux établis expérimentalement (03).
3. **Messages les plus anciens** : disponibles seulement en résumés structurés [D97106] ; l'export [S01] s'arrête avant le 2026-12-02 20:50→export (trou ~1 jour, comblé par git jusqu'au 2026-12-03 10:35) ; horodatages message par message non exploitables (bornes seulement).
4. **L'identifiant du compte principal** de l'utilisateur : jamais partagé ; seule la destination du drain (`Wikimaster727272`, id `9bb6f392`) est connue.
5. **`/workspace/work/sauvegarde_originale`** [MIG] : non présent dans la sandbox actuelle (cité par `docs/rapport_final.md`).
6. **L'historique Git au-delà des 5 derniers commits** [MIG] : dans le dépôt mais non exploité en détail.
7. **La réaction de l'auditeur indépendant** au rapport [MIG] : non connue.
8. **Conversations des sessions antérieures** (audit, PR#1, PR#2) [S01-(1)] : reconstituées par traces git/docs/PR uniquement.
9. **Motif des trous de 2 h** (16:02→18:00) : DÉDUIT (veille PC), non confirmable à distance ; **durée de vie des tokens ~2 h** : DÉDUIT des logs (15:30 refresh → 18:00 premier 401) ; **401 transitoires 18:00-18:05 puis `session_ok` 18:08 sans refresh** : INCONNU (hypothèse : incident site ou rotation de refresh-token Supabase).

## Qualification globale des affirmations (union des statuts)

- Architecture, constantes, fonctions, schéma, commits, PR : **VÉRIFIÉ** (dépôt / exécution / PRAGMA).
- Faits API, chronologie récente, logs, sorties collées : **EXPLICITE** (messages utilisateur / commits).
- Phases anciennes : **EXPLICITE via résumés** (non verbatim) [D97106].
- Décisions [S01] : EXPLICITE sauf D19/D24 (DÉDUIT).
- « Ça marche mais pas encore observé » (nouvelles mises en vente SR, mises sniper réelles) : **INCERTAIN/EN ATTENTE**.
- Spirale de prix (cause racine card_sales) : **HYPOTHÈSE (DÉDUIT)**.
- État production, chiffres de tables/ventes/solde : **OBSOLÈTE/INCONNU** (instantanés datés).
- Statuts utilisés dans tout le dossier : VÉRIFIÉ / EXPLICITE / DÉDUIT / INCERTAIN / INCONNU / OBSOLÈTE / HISTORIQUE. Les contradictions conservent toutes les versions (ex. D10 vs D11).

## Règle appliquée

Aucune information n'a été inventée pour combler une source manquante : les trous sont marqués INCONNU/INCERTAIN dans les fichiers concernés (07, 08, 10, 13).
