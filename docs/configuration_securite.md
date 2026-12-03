# Configuration sécurité / verrous (état après corrections 2026-12)

## Verrou global d'écriture
Toute écriture distante (POST **et** DELETE) passe par `wiki_api.api_post()` / `wiki_api.api_delete()`.
Aucun module métier n'est autorisé à appeler `requests` en écriture directement.
- `WIKI_DRY_RUN=1` (défaut) + `WIKI_ALLOW_WRITES=0` (défaut) : **aucune** écriture possible, y compris depuis le panneau.

## Opt-in dédiés (jamais couverts par le verrou global seul)
| Drapeau | Défaut | Effet quand `=1` (et écritures autorisées) |
|---|---|---|
| `SNIPER_BID_OK` | **0** | le sniper envoie de vraies mises. Sans lui : veille log-only (`would_bid`). |
| `TREASURY_AUTO` | **0** | la trésorerie envoie l'excédent au compte cible. Sans lui : observation seule. |
| `AUTO_LISTE` | 0 | le robot ventes liste seul les meilleures cartes (sans validation manuelle). |

## Arrêt global
Le bouton « Tout arrêter » du panneau écrit `stop.txt` ; **chaque robot le lit à chaque cycle** et se met en pause proprement
(aucune requête, aucune écriture). Le lanceur `demarre_tout.py` termine ensuite les processus.

## Panneau
- PIN : `PANEL_PIN` dans `.env` — **le changer** (le défaut 1234 est signalé à l'écran) ;
- 5 essais de PIN max puis verrouillage 30 s ; sessions expirées après 12 h et invalidées à chaque redémarrage ;
- actions robots limitées à la liste blanche interne (`ROBOTS_AUTORISES`) : aucun nom arbitraire n'atteint le shell ou les logs.

## Résultats incertains (anti double-dépense)
Un POST parti sans réponse (`__sent__=True`) n'est **jamais** rejoué automatiquement :
- packs : le robot passe en `uncertain` et attend une vérification humaine sur le site ;
- annulation d'enchère : le panneau affiche « résultat incertain — vérifie sur le site ».
