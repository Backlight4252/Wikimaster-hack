# 02_USER_WORKING_PROFILE — Profil de collaboration

Langue : **français** exclusivement (communication, code, commits, logs).

## Communication

- Messages courts, parfois truffés de fautes de frappe (« prb de prix !! estimations !!! ») — le sens doit être déduit du contexte des logs qu'il colle systématiquement.
- **Fournit presque toujours des logs bruts** (PowerShell : `Get-Content xxx.log -Tail N`, `Select-String`, sorties de compteurs) comme preuve de l'état réel. C'est la matière première du diagnostic — les lire attentivement, ils contiennent souvent la cause.
- Niveau technique : utilisateur capable d'exécuter des blocs PowerShell complexes fidèlement, mais ne lit pas le code. Les explications doivent être **en langage jeu/utilisateur** (« plancher 30 wb », « jamais plus de 100 wb réels »), pas en jargon interne.
- Attend des réponses : diagnostic clair (avant/après), bloc d'installation prêt à coller, puis vérifications numériques à recopier. Statut du style « confirmé fonctionnel par l'utilisateur » après chaque livraison.

## Développement

- **Corrections ciblées** : jamais de réécriture. Chaque bug = cause racine identifiée → correctif minimal → test sandbox → commit → livraison.
- **Compatibilité maximale** : il mélange des fichiers de plusieurs branches (il a pris `demarre_tout.py` de `vibe/ui-harmonisation-caf032` avec le reste de `vibe/import-scripts-f63679`) — tout changement doit rester compatible avec les fichiers qu'il n'a pas mis à jour.
- **Sécurité par opt-ins** : respecter strictement le modèle (DRY_RUN, ALLOW_WRITES, opt-ins dédiés SNIPER_BID_OK / TREASURY_AUTO). Ne jamais rendre une écriture active par défaut. [EXPLICITE, doc interne docs/configuration_securite.md]
- Messages de commit : **français, longs, autoporteurs** — décrivent le symptôme vécu chez l'utilisateur, la cause, le fix, et les tests sandbox. Convention établie de fait par toutes les sessions.
- Tests : chaque correctif est validé en **sandbox IA** (bacs `/tmp/ptN`, monkeypatch, assertions PASS/FAIL avec score `n/n`) avant livraison. Ne jamais livrer sans test sandbox.

## Collaboration avec l'IA

- **Autonomie large accordée** : lecture du dépôt, tests, commits, push sur la branche de travail. Aucune validation intermédiaire demandée.
- **Livraison = bloc PowerShell unique** : sauvegardes `.bak_<tag>`, zip codeload de la branche, copie des fichiers modifiés uniquement, `py_compile`, `redemarre_tout.bat` avec restauration automatique en cas d'échec, puis les `Select-String -SimpleMatch` de vérification.
- **Compteurs de marqueurs EXACTS obligatoires** : chaque marqueur doit être compté par grep dans le dépôt AVANT l'envoi. (Erreur déjà commise : des compteurs annoncés faux — ex. « 4 attendus » pour 2 réels — perturbent l'utilisateur ; toujours vérifier.)
- Changer un comportement **sans demande explicite est mal perçu** s'il touche à ses règles : il a refusé un bouton de saisie manuelle d'enchères (« je voulais que le scripte détecte lorqsque je met une carte aux encheres manuelement... c tout »).
- À l'inverse, il peut demander des assouplissements forts (« tous les wb au-dessus de 100 doivent être envoyés, pas grave les doublons » → suppression du verrou anti-doublon). Exécuter sa demande, mais documenter la preuve de sécurité dans le commit.
- Il oublie parfois les opt-ins : quand un robot ne fait rien, **vérifier d'abord les drapeaux `.env`** (cause réelle du drain mort : `TREASURY_AUTO=0`).
- Rappels à lui laisser : accepter les échanges sur `Wikimaster727272` (l'excédent n'arrive réellement que s'il accepte le trade).

## Préférences implicites (qualifiées)

| Préférence | Statut |
|---|---|
| Tout en français, y compris commits et logs | [EXPLICITE, constant] |
| Diagnostic avant/après pédagogique (pourquoi ça cassait, ce qui change) | [CONFIRMÉ, chaque livraison] |
| Vérification numérique post-installation systématique | [CONFIRMÉ, chaque livraison] |
| Plafond 100 wb = règle absolue de son économie de jeu | [EXPLICITE : « il ne faut plus que ca arrive »] |
| Aucune mise en vente d'une carte blacklistée, même acceptée avant | [EXPLICITE, bug signalé] |
| Les prix ne doivent pas dépendre d'enchères trollées | [EXPLICITE, Porsche 959] |
| Pas de fonctionnalité non demandée « en bonus » | [DÉDUIT, refus du bouton manuel] |
| Il accepte les compromis techniques documentés (ex. doublons d'échanges possibles) | [EXPLICITE] |

## Comportements à éviter

- Annoncer des compteurs de marqueurs sans les avoir comptés soi-même.
- Lui faire installer un fichier sans sauvegarde `.bak` ni restauration automatique.
- Laisser un robot en échec silencieux : il colle les logs, s'attend à ce que l'IA repère les anomalies (ex. coupure réseau 13h13, 401 en boucle).
- Répondre en anglais ou livrer un patch à appliquer à la main.
