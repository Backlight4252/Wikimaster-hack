# 10_UPDATE_PROMPT_AUDIT — Audit des documents de mise à jour / continuité retrouvés

## Ce qui a été retrouvé

Aucun « prompt de mise à jour » au sens strict (document destiné à une IA) n'existe **dans le dépôt**. En revanche, trois catégories de documents de continuité ont été trouvées et auditées :

### 1. Les résumés de session structurés (dans le contexte de conversation)
- **Rôle** : ce sont les anciens « prompts de mise à jour » de fait — chaque session a ouvert avec un résumé structuré (objectifs, chronologie, contexte technique, fichiers, travail actif, prochaine étape). C'est le format de continuité réellement utilisé par cette collaboration.
- **Apport** : ils ont servi de source primaire pour 04/05/06.
- **Pertinence** : toujours pertinents ; le présent dossier les remplace et les prolonge.
- **Éléments obsolètes à l'intérieur** : les « prochaine étape immédiate » des résumés anciens sont dépassés (ex. « finir le rebase Lot 6 », « faire passer le test 5 points » — faits depuis). Les prévisions de compteurs erronées qu'ils contiennent (4 attendus pour recharge_env/auth_ko_recent ; « 2 attendus » pour Notifications du site alors que la réalité était 3 puis corrigée à 2) ne doivent PAS être recopiées comme vérité.
- **Copie documentaire** : intégrés et sourcés dans 04_PROJECT_HISTORY.md et 11_SOURCE_REGISTER.md.

### 2. docs/rapport_final.md (dans le dépôt, session parallèle de sécurisation)
- **Rôle** : rapport final de l'audit P0→P3 (14 anomalies, corrections, tests, installation, retour arrière).
- **Pertinence** : VALIDÉ et à jour pour la sécurité ; décrit l'état après `77edb15`. Toutes ses règles (verrou central, opt-ins dédiés, anti-rejeu, stop.txt, liste blanche) sont toujours actives.
- **Obsolète partiellement** : ne connaît ni le Lot 6 (sniper V2, notifications), ni la trésorerie sans verrou anti-doublon (cee917b contredit la ligne « trades en attente vérifiés fail-closed » — la lecture reste fail-closed mais l'envoi n'est plus bloqué), ni les fixs prix (`f93bea8`/`3c60099`). Sa table AUD-12 décrit l'ancien comportement de la trésorerie.

### 3. docs/configuration_securite.md (dans le dépôt)
- **Rôle** : référence des verrous et opt-ins.
- **Pertinence** : VALIDÉ, à jour sur les drapeaux (SNIPER_BID_OK=0, TREASURY_AUTO=0, AUTO_LISTE=0, stop.txt, PIN, liste blanche).
- **Nuance** : le tableau des opt-ins reste exact ; seule la sémantique de `TREASURY_AUTO` a évolué (envoi même si trades en attente — cf. D-05).

## Recommandations

1. Conserver les deux docs du dépôt tels quels (ne pas les réécrire dans cette migration) ; toute future modification de la sémantique trésorerie/sniper devrait y être répercutée par un commit dédié.
2. Continuer le format « résumé structuré en tête de session » — il a fait ses preuves ; ce dossier en est la version consolidée.
3. Si un prompt de mise à jour formel est un jour créé, l'ajouter à cet audit.
