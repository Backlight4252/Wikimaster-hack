# Journal — wikimasters-bot

Journal de session du projet (les plus récents en haut). Historique complet avant le 10/12 : myknowledge `journal` + coffre `50-Journal`.

- **2026-12-14 (15 h 55)** — Checklist reprise 12/12 verte sur les étapes 1-5 : cookie capturé (14/12 13:25, userscript → `.env`), `refresh_cookie.py` a reconstruit le token (expiré depuis 4425 min), `verifie_site.py rapide` **code 0 « tout sain »** (session OK, solde 95 WB). `recoit_cookie` ré-actif malgré 3 orphelinats App Server. Étape 6 (488 transferts) = décision Tim : fenêtre de retest ouverte à partir du 14/12 soir (1 sondage unique, puis 1 POST/5 min, STOP net au 1ᵉʳ 403 — voir `PLAN-TRANSFERT-488.md`).

- **2026-12-13 (21 h 35)** — Reprise partielle selon la checklist du 12/12 : trades déjà réglés (262 acceptées / 488 restants, constaté le 12/12) ; `recoit_cookie.py` retrouvé mort (orphelin App Server) et relancé (écoute 8766) ; `verifie_site.py rapide` = code 1 (site 200, session OK solde 95 WB, **token .env expiré 4425 min** → refresh après reconnexion navigateur Tim). **Étape 6 (reprise 488) volontairement non exécutée** : dernier 403 le 13/12, silence POST jusqu'au 14/12 soir (insister = aggraver). Plan transfert discret écrit (`PLAN-TRANSFERT-488.md`), Tim a tranché « plan seul » ; cookies/navigation privée refusés (contournement vérif humaine = risque ban définitif).

- **2026-12-10 (21 h 15)** — Création de la mémoire projet `memoire/` (6 fichiers + protocole dans AGENTS.md) : l'état du projet vit désormais ici, myknowledge ne garde qu'un pointeur. Migration fidèle de l'état au 10/12 19 h 10 (pause anti-bot, checklist reprise 12/12) enrichie des 3 derniers commits (`31f54b9`, `9ebfbfd`, `0bc96b8`).
