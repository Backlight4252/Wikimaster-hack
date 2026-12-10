# Décisions — wikimasters-bot

Décisions durables du projet avec leur raison. Pour ne pas les rediscuter à chaque session.

- **2026-12-10** — **Règles anti-bot mesurées en réel** : 2 POST espacés de 2 min passent ; ~7 POST en ~100 s = flag 403 ; Turnstile = token 300 s usage unique, cooldown empirique 24-48 h, **insister = aggraver**. Raison : mesuré pendant le test transferts du 10/12.
- **2026-12-10** — **STOP net au 1ᵉʳ 403 `human_verification_required`** : jamais de boucle de retry, jamais de re-POST automatique. Raison : chaque tentative entretient le flag (cause du blocage du 08/12 : 3 boucles maison re-POSTaient).
- **2026-12-10** — **Décision Tim : pause anti-bot 48 h → reprise ~12/12 au soir.** Transferts repris à : 1 POST / 2 min, lots de 50, STOP net au 1ᵉʳ 403. Raison : laisser retomber le cooldown Turnstile.
- **2026-12-10** — **Jamais relancer `packs_auto`/`ventes_auto` tant que la pause court** (ventes_auto re-POSTerait les 19 pending avec prix mirages).
- **2026-12-10** — **Source de vérité de la collection = `transferts_etape.json`** (dédoublonnage par copy_id). L'API `/api/my-collection` du principal affiche un chiffre STALE (750).
- **2026-12-09** — **`blacklist.txt` : appends only** — jamais réécuter/supprimer lors d'un nettoyage ; miroir en table `blacklist` de `bot.db`.
- **2026-12-09** — **GET only tant que le module POST n'est pas explicitement validé** ; rythme doux : pas plus d'1 requête/s sur les endpoints de masse ; une erreur QCM de connexion = STOP + escalade utilisateur (jamais de retry).
- **2026-12-09** — **Mode de décision : l'agent prépare, Tim tranche** — l'agent explique l'aspect technique au maximum (pour/contre), Tim décide. Interdits : supprimer/archiver sans montrer avant, refondre sans demander.
- **2026-12-09** — **Flotte 12 sous-agents** dans `.vibe/agents/` (auditeur, correcteur, testeur, documentaliste, securite, veille-site, analyste-logs, analyste-marche, lanceur, dev-feature, chercheur, testeur-ui) ; 6 en lecture seule ; étape 0 = chargement des skills. Une session en cours ne voit la flotte que si elle a démarré après sa création (snapshot figé au démarrage).
- **2026-12-06** — **Arrêt/démarrage des process : procédure process-watchdog** (pidfiles, arrêt doux d'abord, /F par PID précis seulement en dernier recours, jamais de doublon).
