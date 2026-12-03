# 11_SOURCE_REGISTER — Sources consultées, limites

## Sources effectivement consultées pendant cette extraction

| Source | Accès | Ce qui en a été tiré |
|---|---|---|
| Historique de conversation (messages utilisateur récents + réponses IA) | direct | Phases 401/trésorerie/blacklist/prix verbatim ; blocs PowerShell ; logs utilisateur |
| Résumés de session structurés inclus au début du contexte | direct | Phases A-D, Lot 6, contexte technique, décisions anciennes (pas de verbatim) |
| Dépôt `/workspace/github__Backlight4252__Wikimaster-hack` (branche `vibe/import-scripts-f63679` @ `3c60099`) | direct, VÉRIFIÉ | Architecture, constantes, fonctions, schéma DB, git log complet, diff des commits de session |
| `git log` des branches `origin/main`, `origin/vibe/ui-harmonisation-caf032` | direct | Historique des sessions parallèles |
| `docs/rapport_final.md`, `docs/configuration_securite.md`, `README.md`, `blacklist.txt` | direct | Programme d'audit, règles de sécurité, présentation officielle |
| `tests/test_securite.py`, `docs/schema_bot_db.sql` | listés (non lus intégralement dans cette extraction) | Existence et rôle |
| Bacs de test `/tmp/pt7`…`/tmp/pt10` | direct | Tests réalisés, état `/tmp/pt10/test_prix.py` 8/8 |

## Sources NON accessibles (limites explicites)

- **La machine Windows de l'utilisateur** (`C:\Users\utilisateur\wikimasters-bot`) : `bot.db` réel, `.env` (valeurs), logs actuels, `redemarre_tout.bat` réel. Tout ce qui les concerne vient de logs collés par l'utilisateur.
- **Le site WikiMasters en direct** : aucun appel API n'a été fait pendant l'extraction ; les « faits API » sont ceux établis expérimentalement au fil des sessions (voir 03).
- **Les messages les plus anciens de la collaboration** : disponibles uniquement sous forme de résumés structurés, pas en verbatim. Les citations entre guillemets de la Phase A et du Lot 6 proviennent de ces résumés (fiables mais non vérifiables caractère par caractère).
- **Le contenu intégral du `.env` utilisateur** : protégé volontairement (`[SECRET_NON_EXPORTÉ]`) ; les drapeaux actifs sont déduits des logs (`auto=True writes=ON`, `SNIPER_BID_OK=1` ajouté par commande observée).
- **L'identifiant du compte principal** de l'utilisateur : jamais partagé ; seule la destination du drain (`Wikimaster727272`, id `9bb6f392`) est connue.

## Qualification globale des affirmations

- Architecture, constantes, fonctions, schéma, commits : **VÉRIFIÉ** (dépôt).
- Faits API site, chronologie récente, logs : **EXPLICITE** (messages utilisateur / commits).
- Phases anciennes (A-D, Lot 6) : **EXPLICITE via résumés** (non verbatim).
- « Ce qui marche mais pas encore observé » (nouvelles mises en vente, mises sniper réelles) : **INCERTAIN/EN ATTENTE**.
- Spirale de prix (cause racine card_sales) : **HYPOTHÈSE (DÉDUIT)**.
- Dates/horodatages : ceux de la machine utilisateur (2026-12-03) — **EXPLICITE**.
