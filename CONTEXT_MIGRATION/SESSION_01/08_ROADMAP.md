# 08_ROADMAP — Restant, envisagé, abandonné

## En attente immédiate (aucun code à écrire avant retour utilisateur)

1. **Observer les nouveaux prix** dans `ventes_auto.log` : propositions SR avec `est ≈ médiane × 0,85` (source `market(SR,...)`) et mise en vente ≥ 30 wb. Si un prix aberrant réapparaît → demander la ligne de log + titre de carte et remonter la cascade pour CE cas.
2. **Optionnel** : confirmer `SELECT DISTINCT rarity FROM auctions_seen` (homogénéité des clés après `3c60099`) — déjà confirmé pour `sales_cache`.
3. Rappel à l'utilisateur : accepter les échanges sur `Wikimaster727272`.

## Prévus / réservés (exprimés, non urgents)

| Sujet | État | Détail |
|---|---|---|
| Sniper « get_shape » | réservé, non commencé | affiner la détection de forme d'enchère pour améliorer le ciblage. L'utilisateur est au courant, pas de priorité fixée. |
| Appariement des coûts par ID plutôt que par titre | identifié, non planifié | `st["couts"]` apparie `proposals.title` aux titres des notifications (flux_wb) — imparfait en cas d'homonymes. |
| Migration/nettoyage des anciennes raretés en libellés | envisagé, probablement inutile | uniquement si `best_ask` semble ne rien trouver. |

## Idées évoquées mais jamais validées (ne pas implémenter sans demande)

- Migration de la branche vers main (PR) — le flux actuel est l'installation par zip de branche ; aucune demande de merge.
- Dashboard/panneau : tout ce qui était demandé est livré ; ne pas ajouter de fonctionnalités non sollicitées (précédent : bouton de saisie manuelle refusé).

## Abandonné

- Bouton de saisie manuelle d'enchères (D-18) — refus explicite.
- Verrou anti-doublon trésorerie (D-17) — remplacé par la règle « tout l'excédent part ».

## Règle de priorisation

Les demandes de l'utilisateur arrivent par incidents (il colle des logs). La boucle attendue est : diagnostic sur logs → fix minimal → test sandbox → commit+push → bloc PowerShell + compteurs → confirmation. Ne pas entamer les items « réservés » sans qu'il les rappelle.
