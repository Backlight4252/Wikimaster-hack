# REPRISE — WikiMasters bot (mis à jour le 6 décembre 2026)

Tu reprends le projet après une pause ? Lis ce fichier, puis suis l'ordre de lecture.

## Le projet en 3 lignes

Bot d'arbitrage pour le jeu wiki-masters.com (dépôt GitHub `Backlight4252/Wikimaster-hack`).
Vente automatique de cartes, récupération de boosters, sniper, analyse de marché,
dashboard (panneau.py). Lancement : `demarre_tout.bat` — arrêt : `arrete_tout.py`.

## Ordre de lecture

1. **`migration_contexte/00_INDEX.md` puis 01 → 14** — LA référence : fusion des
   4 jeux de migration en un seul jeu vérifié. Commence par `12_HANDOVER_PROMPT.md`
   si tu veux juste le prompt à coller dans une nouvelle IA.
2. **`sessions_brutes/`** — les 5 exports de conversation bruts du 1er décembre
   (même journée coupée en 5 : création du projet → restructuration en 3 scripts + SQLite).
3. **`audits/`** — audit du dashboard WikiPanneau du 3 décembre (rapport PDF + md,
   données brutes A/B, script d'audit réutilisable, planches de captures).
   Voir `audits/LISEZMOI.md` pour le détail.

## Les 5 sessions brutes

| Fichier | Exporté à | Contenu |
|---|---|---|
| `session-1.md` | 13h03 | Création du projet : vente auto de cartes + boosters |
| `session-2.md` | 13h07 | Reprise de la mise en place |
| `session-3.md` | 13h15 | Reprise |
| `session-4.md` | 13h25 | Reprise |
| `session-5.md` | 13h46 | Restructuration : 3 scripts + base SQLite commune |

## Conflits à connaître

Les 4 jeux sources divergent sur 5 points (périmètre du nom « SESSION_01 », nombre
d'anomalies de l'audit initial, archivage des enchères absentes, valeur `ASK_DISCOUNT`,
durées de mise en vente). Chaque conflit est sourcé et documenté : voir la section
« Conflits détectés » de `migration_contexte/00_INDEX.md`.

## Archives

Tout l'historique est dans `../archive/`, classé par date :

- `archive/2026-12-01/` — 6 backups du 1er déc + 2 PDF de contexte
- `archive/2026-12-02/` — 83 backups + `sauvegardes/` + `PROJET_DUMP.txt` + `captures/`
- `archive/2026-12-03/` — 20 backups + snapshot complet `sauvegarde_20261203_112829/`
  + `migrations_originales/` (les 4 jeux sources de la fusion, intacts)

Rien n'a été supprimé hormis `__pycache__/` (régénérable) et `.env.bak_hygiene`
(backup contenant des secrets, remplacé par `.env`).
