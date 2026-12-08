# Migration de contexte WikiMasters — jeu fusionné

**Projet :** Wikimaster-hack (`Backlight4252/Wikimaster-hack`) — suite de robots d'arbitrage pour le jeu Wiki Masters.
**Date de fusion :** 2026-12-06
**Fusion de :** 4 jeux de documents de « migration de contexte » (73 fichiers examinés : 72 lus intégralement, 1 vérifié par sondage), issus de la même collaboration, chacun couvrant une session de travail différente.

## Sources fusionnées

| Source (dossier `archive/2026-12-03/migrations_originales/…`) | Session documentée | Fichiers lus |
|---|---|---|
| `D97106/` | Session de développement continue (phases A → lot prix/estimations) sur `vibe/import-scripts-f63679` @ `3c60099`. **Jeu de référence** en cas de désaccord de détail. | 14 fichiers numérotés (00 à 13) lus intégralement ; `D97106_MIGRATION_SESSION_01_COMPLETE.md` vérifié être une concaténation fidèle des 14 + artefacts (contrôle sur la section 13) ; 6 artefacts listés sans être fusionnés |
| `MIG/` | Audit visuel indépendant du dashboard WikiPanneau (10 erreurs cataloguées, aucun code modifié), `main` @ `9c74107`, 2026-12-03 ~18:00→20:15 UTC | 15 fichiers (00 à 14, dont le journal `14_VERIFICATION_LOG`) |
| `SESSION_01/` | Session de développement initiale (prompt « CONTEXTE WIKIMASTERS BOT — MAJ v3.0 » → merge PR #1 `9c74107`), extraite d'un export de 173 messages (`Y9XGSIpc-vibe-2026-12-03.md`) | 14 fichiers sans « (1) » + 14 variantes « (1) » (voir note) |
| `SESSION01/` | Session de sécurisation (audit AUD-01→32 → programme P0→P3) + passe 3 interface (PR #2 draft sur `vibe/ui-harmonisation-caf032` @ `fd0f48a`, 64 tests) | 15 fichiers (00 à 13 + `14_CONTROLE_CONTENUS.md`) |

**Note variantes « (1) » :** annoncées « quasi identiques », elles ne le sont pas (différences de 77 à 267 lignes par fichier, casse ignorée) : elles documentent une **5ᵉ session distincte** — la refonte UI « trading sombre » (WikiPanneau v14, branche `vibe/trading-sombre-ui-35140e`, commits `bf4d465` + `64c94e3`, PR #3 draft, déploiement v14 chez l'utilisateur). Pour éviter toute perte d'information, leur contenu est intégré et tagué **[S01-(1)]**.

## Tags de session utilisés dans ce jeu

- **[D97106]** — session de développement continue (f63679 @ `3c60099` : prix/estimations, trésorerie, blacklist, 401).
- **[MIG]** — audit visuel indépendant du dashboard (0 correction, 10 erreurs ouvertes).
- **[S01]** — session de développement initiale (v3.0 → PR #1).
- **[S01-(1)]** — session UI « trading sombre » (v14, PR #3 draft).
- **[S01bis]** — session de sécurisation P0→P3 + passe 3 interface (PR #2 draft).

## Ordre de lecture de la table

| # | Fichier | Contenu en une ligne |
|---|---|---|
| 00 | `00_INDEX.md` | Ce fichier : sources, tags, ordre de lecture, conflits, artefacts |
| 01 | `01_SESSION_OVERVIEW.md` | Le projet, les 5 sessions documentées, objectifs et état final de chacune |
| 02 | `02_USER_WORKING_PROFILE.md` | Profil de collaboration : langue, sécurité, livraison, style attendu |
| 03 | `03_TECHNICAL_ARCHITECTURE.md` | Architecture vérifiée : modules, sécurité, cascade de prix, DB, lanceur, tests |
| 04 | `04_PROJECT_HISTORY.md` | Chronologie complète : pré-historique + les 5 sessions |
| 05 | `05_DECISION_HISTORY.md` | Registres des décisions (5 registres, un par session) |
| 06 | `06_BUGS_AND_SOLUTIONS.md` | Bugs corrigés/ouverts, erreurs d'IA, pièges d'environnement |
| 07 | `07_CURRENT_STATE.md` | État final connu par session + état le plus récent |
| 08 | `08_ROADMAP.md` | Restant à faire, en attente de décision, envisagé, abandonné |
| 09 | `09_IMPLICIT_KNOWLEDGE.md` | Règles tacites, dépendances cachées, raccourcis de langage |
| 10 | `10_UPDATE_PROMPT_AUDIT.md` | Audit des prompts de mise à jour / continuité retrouvés (v3.0, missions, guide) |
| 11 | `11_SOURCE_REGISTER.md` | Sources consultées par session, limites d'accès |
| 12 | `12_HANDOVER_PROMPT.md` | Prompt de reprise autonome fusionné |
| 13 | `13_EXTRACTION_AUDIT.md` | Audits d'extraction des 4 jeux + méthode de fusion |
| 14 | `14_VERIFICATION_LOG.md` | Journal de vérification des livrables (MIG_14 + contrôle SESSION01) + vérification de la fusion |

Ordre conseillé : 01 → 03 → 07 → 08 → 12 ; puis 05, 06, 09 avant toute modification de code ; 02 en tête de chaque réponse ; 04, 10, 11, 13, 14 en référence.

## Conflits détectés

Liste complète (détail et notes « ⚠ Conflit entre jeux » dans les fichiers concernés) :

1. **Périmètre du nom « SESSION_01 »** — chaque jeu nomme « SESSION_01 » une session différente (développement initiale [S01], audit visuel [MIG], sécurisation+interface [S01bis], UI v14 [S01-(1)]) ; le dossier D97106 n'utilise pas ce nom. Les 5 périmètres sont distincts et tous conservés.
2. **Anomalies de l'audit initial** — « 14 anomalies » ([D97106] 10) vs « 32 anomalies AUD-01→AUD-32 » ([MIG] 01, [S01bis] 01/11, [S01-(1)] 01). Compatible si le programme P0→P3 a étendu la première liste, mais les chiffres divergent entre jeux.
3. **Archivage des enchères absentes** — « 2 absences consécutives » ([S01] B02, [MIG] AUD-09, [S01-(1)] bloc B) vs « 3 vérifications consécutives (`_absent_compt`, commit `9eb75dd`) » ([D97106] 03/BUG-08). États du code différents selon le commit (voir 03).
4. **`ASK_DISCOUNT`** — 0.5 ([S01] 03, [MIG] 03, états pré-`f93bea8`) vs 0.85 depuis `f93bea8` ([D97106] 03/05).
5. **Durées de mise en vente** — « 10/30 min » ([S01] 03, [MIG] 03 via README) vs « durées 10→720 min » ([S01] 04 phase E) vs `DURATIONS_ALLOWED=(10,30,60,180,360,720)` ([D97106] 03).
6. **`AUTO_LISTE`** — « 1 sur la machine » ([S01] D17, [S01bis] relance) vs « défaut repo 0 / opt-in jamais activé à connaissance de la session » ([D97106] 03, [MIG] D-01). État machine ≠ état dépôt, selon la date.
7. **`docs/schema_bot_db.sql`** — VÉRIFIÉ comme référence ([D97106], [MIG], [S01], [S01bis]) vs « FAUX / ne correspond PAS au schéma réel (PRAGMA : `collection_analytics` 12 colonnes réelles vs 20 documentées) » ([S01-(1)] 03/06).
8. **`auctions_seen`** — 16 colonnes dont `pageviews`, `q_score` ([D97106] 03) vs 14 colonnes dont `seller_id`, `duration_min` ([S01-(1)] 03, PRAGMA).
9. **Tailles de modules** — plusieurs mesures incompatibles en absolu (ex. `wiki_api.py` 585/636/~640 lignes ; `panneau.py` 1 346/1 351/~1 340/1 362) : mesures à des commits différents (tableau d'évolution en 03).
10. **Cycle trésorerie** — 10 → 4 min ([S01] D14) vs sonde 4-6 min → 90 s ± 20 s ([D97106] 04/06, commit `f8cfb24`).
11. **Reconstruction du snapshot panneau** — « ≤ toutes les 20 s » ([D97106], [S01], [S01bis]) vs « 15-20 s » ([MIG] 03).
12. **Attribution du commit `654ba48`** — fix snapshot `/api/state` ([D97106] 04, [S01] 04 partie C, [S01bis] 04) vs « fix plafond trésorerie » ([S01] 03, ligne tresorie.py du tableau) — cette dernière contredit le git log des trois autres jeux.
13. **Collisions d'identifiants de décisions** — les 5 registres utilisent les mêmes préfixes D-xx avec des contenus différents ; la numérotation est propre à chaque jeu (voir 05).
14. **Version du panneau** — « WikiPanneau v13 » ([D97106], [MIG], [S01], [S01bis]) vs « v14 » ([S01-(1)]) : la v14 est postérieure à la passe 3 ; l'ordre relatif des sessions [D97106] / [MIG] / [S01-(1)] n'est pas établi.
15. **Chiffres de production** — « 5 ventes ≈ 142 wb, ~600 cartes » ([S01], daté 2026-12-02, OBSOLÈTE) vs drain 174→100 wb ([D97106], plus récent) vs `cards=1261 total_value=18040` ([S01bis]) : instantanés à des dates différentes, tous OBSOLÈTES.

## Artefacts annexes (non copiés dans ce jeu)

Par règle de fusion, les artefacts (bundles git, captures, scripts) restent dans `archive/2026-12-03/migrations_originales/` :

| Dossier | Artefact | Nature |
|---|---|---|
| `D97106/` | `D97106_MIGRATION_SESSION_01_COMPLETE.md` (101 370 o) | Fichier unique consolidé = concaténation des 14 documents + artefacts (vérifié) |
| `D97106/` | `D97106_artefact_blocs_installation_session01.md` | Blocs d'installation PowerShell livrés (verbatim, compteurs confirmés) |
| `D97106/` | `D97106_artefact_journal_commits_branche.md` | Messages de commit de la branche (`3c60099`, `f93bea8`, `00baf59`, …) |
| `D97106/` | `D97106_artefact_messages_commits_session.md` + variante `(1)` (23 870 o chacun, **identiques au bit près**) | Messages de commit de la session |
| `D97106/` | `D97106_artefact_test_prix.py` + `D97106_artefact_test_prix_sortie_8sur8.md` | Script de test sandbox prix/estimations + sortie réelle 8/8 PASS |
| `SESSION_01/` | `SESSION_01_ARTEFACTS_bundle.md` (23 841 o) | Bundle texte des artefacts `/tmp` : scripts d'audit, `run_in_ns.sh`, résultats JSON des 3 passes, captures QA v14 |
| `SESSION01/` | `SESSION01_artefact_git_log.md` (18 214 o) | Journal `git log --all --oneline --decorate` (72 lignes, toutes branches) |

Les livrables distants cités par les jeux (bibliothèque Mistral « Audit WikiPanneau 2026-12-03 », id `01a23d54-03e8-7329-aa55-2afe8be11156` ; PDF 45 pages ; `/workspace/.vibe/audit/` ; `/workspace/work/sauvegarde_originale/` ; rapport d'audit `/mnt/vibefs/uploads/ec9ae713-9471-4d82-800f-0223e6fbfc16/pyuXErHb-Rapport_Audit_WikiMasters.md`) sont documentés en 07 et 11 — ils ne sont pas dans cette archive locale.
