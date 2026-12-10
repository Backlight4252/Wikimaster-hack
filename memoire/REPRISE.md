# Prompt de reprise — wikimasters-bot

> À coller tel quel dans une session neuve ouverte dans ce dossier. Dernière mise à jour : 10/12 21 h 15.

---

```text
Reprise wikimasters-bot. Lis d'abord memoire/ETAT-EN-COURS.md et memoire/DECISIONS.md, puis suis.

Contexte : pause anti-bot 48 h posée le 10/12 (flag 403 human_verification_required au 8e POST).
Tout est éteint : 0 process, 2 crons tués, locks .stale. Reprise prévue à partir du 12/12 au soir,
SEULEMENT quand Tim le demande.

Checklist de reprise (12/12) — suis-la dans l'ordre, STOP à la moindre anomalie :
1) Vérifier que Tim a accepté les 7 trades sur le 2e compte (si trades non acceptés et expirés
   → cartes en escrow, à vérifier d'abord).
2) Relancer recoit_cookie.py standalone.
3) Vérifier le navigateur connecté au PRINCIPAL (userscript → cookie frais).
4) Geste Turnstile si le site le demande : 1 fois, sans re-cliquer.
5) python verifie_site.py (GET only) — ne continuer que si code 0.
6) Reprise des 488 transferts : 1 POST / 2 min, lots de 50, STOP NET au 1er 403.
   État : transferts_etape.json (262 envoyés + 488 restants, dédoublonné par copy_id).
7) Après la reprise : rafraîchir docs/cartographie_systeme.md (obsolète depuis userscript v2.9).

Règles non négociables :
- GET only tant que le module POST n'est pas explicitement validé ; rythme ≤ 1 req/s en masse.
- STOP net au 1er 403, jamais de retry, jamais de re-POST automatique.
- NE JAMAIS relancer packs_auto / ventes_auto avant déblocage confirmé (les 19 pending, prix mirages).
- Source de vérité collection = transferts_etape.json (l'API my-collection affiche STALE).
- blacklist.txt : appends only, jamais réécuter/supprimer.
- Identifiants uniquement dans .env (ne jamais lire ni logguer).
- À la fin de la session qui avance : maj memoire/ETAT-EN-COURS.md (en haut) + JOURNAL.md + commit
  (voir AGENTS.md). Ne plus écrire l'état du projet dans myknowledge (pointeur seulement).
```
