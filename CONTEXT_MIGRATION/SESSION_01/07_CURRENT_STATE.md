# 07_CURRENT_STATE — État réel actuel (fin SESSION_01)

## Ce qui est terminé, livré ET confirmé par l'utilisateur

| Fonctionnalité | Commit(s) | Confirmation |
|---|---|---|
| Détection enchères manuelles | `a206517` | oui |
| Fix database locked | `1aff227` | oui |
| Snapshot /api/state (dashboard fiable) | `654ba48` | oui (HTTP 200, 189 908 o) |
| Trésorerie auto-réparante | `4f44c47` | oui (drain 252→100) |
| Graphe portefeuille + fil notifications + heures réelles + gains cartes gratuites | `5444f38`/`ecf3ae2`/`9eb75dd` | oui (compteurs conformes) |
| Sniper V2 T-15 s + 409 normal | `5444f38` | installé (compteurs `sniper_plan`=7, `cible_perimee`=4) ; mises réelles : pas encore d'événement observé |
| Auto-récupération 401 | `b35f4a2` | installé (compteurs 2/2/2/2) |
| Sonde trésorerie 90 s + drain sans verrou anti-doublon | `f8cfb24`/`cee917b` | **oui, en production** : drain 174→trade 74→accepté→`tresorie_ok solde=100` en boucle |
| Blacklist re-vérifiée (ID) | `00baf59` | installé (compteur 1) |
| Prix/estimations (3 fixes + planchers + best_ask anti-troll + blacklist par titre) | `f93bea8` | installé, compteurs conformes |
| Normalisation rareté à l'entrée (market_state retrouvé pour les libellés) | `3c60099` | installé, compteurs conformes (rarity_code=3, Normalisation d'entree=1, rarete normalisee=1, rarity_code(a.get=2) |

## État de la branche et des environnements

- `vibe/import-scripts-f63679` = `origin/vibe/import-scripts-f63679` = `3c60099`. Working tree propre.
- Sandbox : clone à jour ; bacs de test `/tmp/pt7` (sniper/panneau), `/tmp/pt10` (`test_prix.py`, **8/8 PASS**).
- `.env` utilisateur : `WIKI_DRY_RUN=0`, `WIKI_ALLOW_WRITES=1`, `TREASURY_AUTO=1`, `SNIPER_BID_OK=1` (tous posés, valeurs secrètes non exportées).
- Lanceur utilisateur : `demarre_tout.py` de `vibe/ui-harmonisation-caf032` (compatible).
- `blacklist.txt` utilisateur : `Stéphane Bern` (UTF-8 valide ; l'affichage CP850 en console est un faux problème).

## Ce qui fonctionne mais n'a pas encore été observé en conditions réelles

- **Nouvelles mises en vente SR à prix correct** (est ~46,8 pour un marché à 55 ; ≥ 30 quoi qu'il arrive) — c'est LA vérification en attente. Les propositions acceptées AVANT l'installation gardent leur ancien prix (à refuser à la main si absurdes).
- Sniper : mise réelle exécutée à T-15 s (`snipe_planifie`), `cible_perimee` en conditions réelles.
- `analyse_marche` : clés auctions_seen/sales_cache désormais toutes en codes courts (les anciennes lignes en libellés éventuels restent telles quelles — pas de migration de données).

## Problèmes ouverts (connus, non urgents)

1. **Appariement des coûts par titre** : `st["couts"]` apparie par `proposals.title` vs titres des notifications — imparfait si homonymes. (Réserve connue de l'utilisateur)
2. **Sniper « get_shape »** : affiner la détection de forme d'enchère — idée en attente, non commencée.
3. **Spirale de prix** (cf. 06 BUG-10 bis) : mitigée par les planchers, cause racine potentielle intacte au niveau card_sales.
4. **Anciennes lignes de rareté** éventuelles en libellés dans auctions_seen (avant `3c60099`) : inoffensif, mais un `SELECT DISTINCT rarity FROM auctions_seen` pourrait le confirmer si un jour `best_ask` semble vide.
5. **Rappel utilisateur récurrent** : accepter les échanges sur `Wikimaster727272`.

## Rien de commitable en suspens

Tous les correctifs de la session sont commités, poussés et installés. Prochaine action = réagir aux observations de l'utilisateur (logs de ventes post-fix).
