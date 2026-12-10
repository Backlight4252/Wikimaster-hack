# État en cours — wikimasters-bot

> Journal de reprise du projet. Lire en premier à l'ouverture d'une session. Historique antérieur au 10/12 : voir `~/.vibe/plugins/myknowledge` (journal + état-en-cours) et le coffre `50-Journal`.

- **2026-12-10 (21 h 15) — MÉMOIRE PROJET CRÉÉE.** Ce dossier `memoire/` est créé (6 fichiers + AGENTS.md avec le protocole) pour que la mémoire du projet vive ici et ne pollue plus les mémoires transverses myknowledge. Migration faite depuis les fiches myknowledge (état au 10/12 19 h 10, édité avec les commits git récents). **Le résumé myknowledge projets est allégé en pointeur vers ce dossier.** Rien d'autre changé dans le stack.

- **2026-12-10 (19 h 10) — MISE EN SOMMEIL TOTALE (pause 48 h) après test transferts réel.** Jalon : **262/750 exemplaires transférés et ACCEPTÉS** (6 trades : `379deb62` = 12 blacklistées dont Shrek/Louvre, puis `cd1ed053`/`dad52e59`/`76a2aa5b`/`6b10657b`/`a6d5c74c` = 50 chacun ; le 7ᵉ `9a9affc3` = 50 PC REFUSÉ par le destinataire → cartes revenues au principal) — `/api/trades` fonctionne en bot pendant le flag packs (0 frais testé). **MAIS flag 403 `human_verification_required` au 8ᵉ POST (18:59:46)** — STOP net respecté, **488 restants** (438 jamais partis + 50 du trade refusé) ; solde principal 95 WB. ⚠️ **L'API `/api/my-collection` du principal affiche un chiffre STALE (750) — elle ne décompte pas les cartes transférées ; source de vérité = `transferts_etape.json`** (dédoublonnage par copy_id, commité : `9ebfbfd`). Tout est éteint (19 h 04) : 0 process python, ports 8765/8766 libres, lanceur.lock mort renommé `.stale` (`0bc96b8`), les 2 crons tués (reprise anti-bot + anti-veille) — **plus AUCUN automatisme actif**, la reprise se fait quand Tim le demande. Anti-veille confirmée (0× Kernel-Power 506).

- **Restes en suspens (pas bloquants, à reprendre après la reprise)** : M1–M4 majeurs `verifie_site.py` · révocation session wiki · purge D26 · `docs/cartographie_systeme.md` obsolète (flux packs v2.9) · setInterval doublon userscript.

- **NE JAMAIS relancer** `packs_auto`/`ventes_auto` tant que la pause anti-bot court (ventes_auto re-POSTerait les 19 pending avec prix mirages).
