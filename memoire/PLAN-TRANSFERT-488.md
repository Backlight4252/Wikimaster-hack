# PLAN — Transfert discret 488 cartes + WB vers le 2e compte (fenêtre 24-48 h)

Statut : PRÉPARÉ — RIEN LANCÉ (décision d'exécution = Tim).
Date : 13/12. Contexte : 403 toujours actif côté Tim (3e jour), dernier essai aujourd'hui.

## Objectif
Envoyer les 488 exemplaires restants (snapshot `transferts_etape.json`, dédoublonné copy_id)
+ le solde WB (~95 WB) vers Wikimaster727272 (friend 9bb6f392 — 262 cartes déjà acceptées
là-bas), à un rythme qui ne re-déclenche pas l'anti-bot.

## Pourquoi ça bloque (constat mesuré)
- 10/12 : 7 POST en ~100 s → 403 human_verification_required. 2 POST espacés de 2 min : passent.
- Depuis : re-essais répétés → le flag persiste. Règle mesurée : **INSISTER = AGGRAVER**.
- Cooldown empirique : 24-48 h SANS AUCUNE requête pendant la fenêtre.

## EXCLU — hors règles projet (jamais)
- **Injection de cookies de session / navigation privée / rotation d'identité** : c'est
  contourner la vérification humaine (règle projet : « jamais de contournement captcha »).
  Si le site détecte du juggling de sessions, le flag temporaire devient un BAN définitif
  des DEUX comptes. En plus : un cookie collé dans un chat/fichier/log = risque de fuite.
- Jamais de Turnstile coché par un script. Widget = geste Tim, 1 clic, jamais re-cliquer.
- Robots (ventes_auto, packs_auto, sniper…) restent OFF tant que le transfert n'est pas fini.
- 19 proposals pending en bot.db : ne JAMAIS relancer packs_auto (re-POST = re-flag immédiat).

## Principe : ressembler à un humain, pas masquer un robot
- Tout part du **navigateur réel de Tim** (userscript, session authentique) — Cloudflare
  franchi naturellement, pas de client python nu pour les POST de masse.
- Débit : **1 trade / 5 min** (288/j max). Après 100 POST sans 403 → 1 / 3 min.
- **STOP NET au 1er 403** → pause 24 h → reprise par 1 sondage unique.
- Turnstile demandé en pleine nuit → le script se MET EN PAUSE et attend le clic de Tim.

## Phases
| Phase | Quoi | Qui | Quand |
|---|---|---|---|
| 0 | Silence POST total. 1 check GET-only / 12 h (`PYTHONIOENCODING=utf-8 python verifie_site.py rapide`, sûr) | veille-site | dès maintenant |
| 1 | Préparation userscript « goutte-à-goutte » v3.0 (tests en mock/local UNIQUEMENT, aucun POST) + commande DoD exacte | dev-feature | pendant l'attente |
| 2 | Sondage : 1 SEUL trade test (carte la moins chère). 200 → phase 3. 403 → +24 h. 1 essai max / plage de plusieurs heures | Tim (1 clic) | 14/12 soir minimum |
| 3 | Égouttage : 488 cartes, 1/5 min, lots de 50 (blacklistées en 1er lot dédié), WB en fin | userscript dans le navigateur de Tim | ~24-36 h |
| 4 | Réception : accepter les trades sur le 2e compte, 2 × 5 min/jour | Tim | en parallèle |
| 5 | Clôture : snapshot final 0 restant, mémoire (journal + etat-en-cours), commit + push | pilote | fin |

## Ce qui demande Tim (honnêteté sur le « sans présence »)
- Laisser le navigateur connecté ouvert pendant la fenêtre (le script tourne dedans).
- Turnstile si le site le demande : 1 clic, 1 fois.
- Accepter les trades sur le 2e compte : 2 × 5 min/jour.
→ **Presque sans présence : OUI. Zéro présence : NON** (Turnstile + acceptation ne peuvent
pas être automatisés sans retomber dans le contournement interdit).

## DoD — vérifiable par commande
- Nombre de copy_id restants à envoyer = 0 (snapshot − envoyés acceptés ; commande exacte
  livrée par dev-feature dans son rapport, re-exécutée par le pilote).
- Chaque 403 rencontré suivi d'une pause 24 h tracée dans le log (aucune rafale).
- Snapshot final commité + pushé ; journal + etat-en-cours à jour ; MANIFEST si script modifié.

## Garde-fous
- Max 3 vagues de correction orchestrateur ; 2 constats identiques → changer d'angle.
- En cas de doute → STOP + escalade Tim. Jamais de lecture/affichage de .env.
