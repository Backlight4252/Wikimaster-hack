# Projet wikimasters-bot — règles de session

## Mémoire projet (OBLIGATOIRE)
- La mémoire du projet vit dans `memoire/` : `ETAT-EN-COURS.md` (lu en premier à la reprise), `JOURNAL.md`, `DECISIONS.md`, `CARTOGRAPHIE-API.md`, `SOURCES.md`, `REPRISE.md`.
- Toute session qui avance le projet : 1) met à jour `memoire/ETAT-EN-COURS.md` en haut (nouvelle entrée datée), 2) ajoute une ligne datée dans `memoire/JOURNAL.md`, 3) commit.
- Avant d'éditer `ETAT-EN-COURS.md` ou `JOURNAL.md` : relire le HAUT du fichier (sessions concurrentes possibles).
- Le prompt de reprise est dans `memoire/REPRISE.md` : commencer toute session neuve par celui-ci.
- Les mémoires transverses myknowledge (`~/.vibe/plugins/myknowledge`) ne reçoivent plus l'état de ce projet : leur fiche `projets` est un pointeur vers ce dossier.

## Sécurité
- Identifiants et cookie wiki : JAMAIS écrits dans un fichier du projet ni dans une mémoire. Uniquement dans `.env` (ignoré par Git) ou saisis à la volée.
- `.env` jamais commité, jamais lu intégralement par un agent (lire la structure, pas les valeurs).
- Ne jamais logger de mot de passe, token ou cookie en clair. Capture HAR : passer par le skill `capture-har` (scrub des secrets), ne jamais analyser le fichier brut.
- `blacklist.txt` : appends only, jamais réécuter/supprimer lors d'un nettoyage ; miroir en table `blacklist` de `bot.db`.

## Anti-bot (règles mesurées)
- GET only tant que le module POST n'est pas explicitement validé. Rythme doux : ≤ 1 requête/s sur les endpoints de masse ; POST de transferts : 1/2 min, lots de 50.
- STOP NET au 1ᵉʳ 403 / QCM / Turnstile : jamais de boucle de retry, jamais de re-POST automatique, insister aggrave (cooldown 24-48 h). Escalade utilisateur.
- Pendant la pause anti-bot : NE JAMAIS relancer `packs_auto` / `ventes_auto` ni `demarre_tout`.
- Geste Turnstile manuel : 1 fois par plage de plusieurs heures, cocher UNE fois sans re-cliquer.

## Méthode
- Arrêt/démarrage des process : procédure process-watchdog (pidfiles, arrêt doux, /F par PID précis en dernier recours, jamais de doublon).
- 1 module API = 1 fiche dans `memoire/CARTOGRAPHIE-API.md` (ou `docs/`) AVANT d'écrire le code.
- Tests : suite de sécurité pytest verte obligatoire avant de clore un chantier.
- Flotte 12 sous-agents dans `.vibe/agents/` (6 en lecture seule) : chargement skills étape 0, règles projet intégrées. Session pilote = orchestration par fichiers (skill `flotte-comm`).
- Mode de décision : l'agent prépare et explique (pour/contre), Tim tranche. Suppression/archivage : toujours montrer avant.
