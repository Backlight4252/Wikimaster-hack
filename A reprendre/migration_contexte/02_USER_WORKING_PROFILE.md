# 02_USER_WORKING_PROFILE — Profil de collaboration (fusion des 4 jeux)

Statuts de qualification utilisés par les jeux et conservés ici : **EXPLICITE** (dit tel quel), **CONFIRMÉ/CONFIRMÉE** (constaté de façon répétée), **VÉRIFIÉ** (constaté dans un fichier/test/sortie), **DÉDUIT/DERIVED**, **INCERTAIN/INCONNU**. Ne jamais transformer une déduction en certitude.

## Langue et communication

- Langue : **français exclusivement** (communication, code, commits, logs, UI). [EXPLICITE, constant]. Exception ponctuelle [MIG] : la demande d'export zip (message 4) était en anglais ; le rapport est resté en français.
- Messages courts, impératifs, orientés action ; parfois truffés de fautes de frappe (« prb de prix !! estimations !!! », « instructioon », « reporduire », « preoces », « Finis la phase A », « On finis », « Les scripte », « FILEfile », « t'envlyer », « c quoi », « Onvérife », « inochérence ») — **ne jamais y voir un indice de faible sérieux** ; interpréter l'intention, ne pas corriger publiquement. [EXPLICITE/CONFIRMÉ]
- **Fournit presque toujours des logs bruts** (PowerShell : `Get-Content xxx.log -Tail N`, `Select-String`, sorties de compteurs, `Get-Process`, `netstat`, messages d'erreur Firefox) comme preuve de l'état réel. C'est la matière première du diagnostic — les lire attentivement, ils contiennent souvent la cause. Ne jamais redemander « proprement » sauf impossibilité réelle.
- Réponses attendues : directes, factuelles, sans remplissage, étapes numérotées ; diagnostic clair (avant/après : pourquoi ça cassait, ce qui change) ; tableaux, tops, métriques chiffrées, bilans par phase bienvenus. Statut « confirmé fonctionnel par l'utilisateur » après chaque livraison.
- Questions numérotées Q1, Q2… bien reçues (« 20 questions / 20 suggestions en une passe » a bien fonctionné). Pour tout choix non technique (visuel, produit) : demander **point par point** (il l'a exigé pour l'interface : « Redemande-moi point par point », réponses D1-D8 / P1-P4). [S01bis, EXPLICITE]
- Capacité à circonscrire rétroactivement : après un livrable jugé trop large, il restreint (« créer ce seulement pour la partie reproduction dans ton sandbox de vérification visuel c tout »). Mieux vaut délimiter le périmètre ou produire modulaire que produire du trop-large. [MIG/CONFIRMÉ]

## Niveau technique

- Opérateur compétent en PowerShell/Windows : exécute fidèlement des blocs complexes, suit des procédures pas à pas, colle les résultats ; **ne lit pas le code**. Les explications doivent être **en langage jeu/utilisateur** (« plancher 30 wb », « jamais plus de 100 wb réels »), pas en jargon interne.
- GitHub côté agent uniquement (PR/commits) ; l'utilisateur n'y touche pas et n'a pas git sur sa machine. [S01bis VÉRIFIÉ]

## Sécurité du compte et du code (règles intangibles)

- **Refus DÉFINITIF du contournement de captcha** (Cloudflare Turnstile / cloudscraper). Refusé 4+ fois, maintenu dans le prompt v3.0. `human_verification_required` (403) = arrêt propre + vérification MANUELLE dans Firefox. « Ne pas en reparler » → toute IA nouvelle ne doit **JAMAIS** réouvrir ce sujet. [EXPLICITE, intouchable]
- Jamais de HAR complets (5 fuites de cookies passées) ; jamais de token/cookie en clair. Compromis acté : `nettoie_har.py` assainit localement avant envoi. [S01, EXPLICITE puis étendue]
- Secrets : `.env` (`WIKI_AUTH_TOKEN`, `PANEL_PIN`…) jamais lus ni exportés, marqués `[SECRET_NON_EXPORTÉ]` ; ne citer que des noms de variables. Ne jamais remplacer ni lire le `.env`, ne jamais toucher `bot.db` lors des déploiements. [EXPLICITE]
- **Sécurité par opt-ins** : respecter strictement le modèle (DRY_RUN, ALLOW_WRITES, opt-ins dédiés `SNIPER_BID_OK` / `TREASURY_AUTO` / `AUTO_LISTE`). Ne jamais rendre une écriture active par défaut ; ne jamais activer un opt-in à la place de l'utilisateur — ils appartiennent à son `.env`, décision personnelle. [S01bis VÉRIFIÉ : logs `sniper_start mode=VEILLE log-only`, `tresorie_ok solde=100 reserve=100` tant qu'il n'avait pas posé les opt-ins]
- Un POST au résultat incertain (`__sent__:True`) n'est **JAMAIS rejoué**. [règle projet]
- Il oublie parfois les opt-ins : quand un robot ne fait rien, **vérifier d'abord les drapeaux `.env`** (cause réelle du drain mort : `TREASURY_AUTO=0`). [D97106]

## Livraison et patchs (protocole standard, ne jamais dévier)

1. Livraison = **blocs PowerShell prêts à coller**, pas de git/GitHub chez l'utilisateur ; PowerShell 7, jamais cmd. [S01 EXPLICITE + CONFIRMÉ]
2. Patchs : `@'...'@ | Set-Content patch_X.py -Encoding UTF8` (heredoc) ; lecture `utf-8-sig` (le BOM casse `compile()`) ; ancres `src.count(old) == 1` avec `SystemExit` **avant** toute écriture ; écriture `utf-8`, `newline=""` ; backup `.bak_TAG` avant ; suppression du patch après ; `compile(src, p, "exec")`. [S01]
3. Les blocs longs sont **corrompus par le collage** → livrer en **base64** découpé en 3 petits blocs avec vérification de longueur. [S01 D07]
4. Chemin pythonw **complet** dans les .bat : `C:\Users\utilisateur\AppData\Local\Programs\Python\Python313\pythonw.exe`. Lancer un .bat depuis PS exige `.\nom.bat` ; `python fichier.bat` = SyntaxError.
5. Modèle de déploiement éprouvé (fourni par l'utilisateur lui-même, message 4 de [S01bis], repris à l'identique et validé 3 fois [S01-(1)]) : sauvegardes `.bak_<tag>` → `Invoke-WebRequest` du zip `codeload.github.com/Backlight4252/Wikimaster-hack/zip/refs/heads/<branche>` → `Expand-Archive` → copie des fichiers modifiés uniquement (jamais `bot.db`/`.env`) → `python -m py_compile` → `.\redemarre_tout.bat` si OK, restauration automatique des `.bak_*` sinon → compteurs.
6. **Compteurs de marqueurs EXACTS obligatoires** : chaque marqueur compté par grep dans le dépôt AVANT l'envoi, avec `(Select-String ...).Count  # valeur attendue`. (Erreurs déjà commises : compteurs annoncés faux — « 4 attendus » pour 2 réels — perturbent l'utilisateur ; toujours vérifier.) [D97106 + S01-(1) D-11]
7. Blocs de rollback **séparés et étiquetés** : l'utilisateur en a exécuté un par erreur (`.bak_sombre` recopiés) ; signaler immédiatement quand une commande collée est destructive. [S01-(1) A-13]
8. `redemarre_tout.bat` relance les robots mais **pas** le panneau (`python panneau.py` à la main). [S01-(1) VÉRIFIÉ]
9. Rappels à lui laisser : accepter les échanges sur `Wikimaster727272` (l'excédent n'arrive réellement que s'il accepte le trade). [D97106]

## Développement

- **Corrections ciblées** : jamais de réécriture complète d'un fichier qui fonctionne ; chaque bug = cause racine identifiée → correctif minimal → test sandbox → commit → livraison. [CONFIRMÉ toutes sessions]
- **Compatibilité maximale** : il mélange des fichiers de plusieurs branches (ex. `demarre_tout.py` de `vibe/ui-harmonisation-caf032` avec le reste de `vibe/import-scripts-f63679`) — tout changement doit rester compatible avec les fichiers qu'il n'a pas mis à jour. [D97106]
- Tests : chaque correctif est validé en **sandbox IA** (bacs `/tmp/ptN`, monkeypatch, assertions PASS/FAIL avec score `n/n`) avant livraison. Ne jamais livrer sans test sandbox ; « un test non exécuté ne doit jamais être présenté comme réussi ». [D97106 + S01bis]
- Changer un comportement **sans demande explicite est mal perçu** s'il touche à ses règles : il a refusé un bouton de saisie manuelle d'enchères (« je voulais que le scripte détecte lorqsque je met une carte aux encheres manuelement... c tout »). À l'inverse, il peut demander des assouplissements forts (« tous les wb au-dessus de 100 doivent être envoyés, pas grave les doublons ») : exécuter sa demande, documenter la preuve de sécurité dans le commit. [D97106]
- Pas de peur des refontes : il a accepté une refonte visuelle complète des deux UI en une passe (« trading sombre »), sans micro-gestion du CSS ; les bugs trouvés pendant la QA sont corrigés directement sur la même branche/PR. [S01-(1) CONFIRMÉ]
- Il **valide par l'action** (exécute lui-même les procédures et confirme par les résultats, ex. « Relance effectuee » + trace complète) et **corrige l'agent** quand une hypothèse est fausse (« si c moi qui est relancé ») : poser la question plutôt que conclure seul quand un fait utilisateur est en jeu. [S01bis]
- Il pose des **questions de complétude** (« As tu finis toute les modification demandé dans le fichier d'audit ? ») et attend une réponse honnête qui déclenche le travail manquant. [S01bis]

## Attentes envers l'IA

- **Autonomie large accordée** : lecture du dépôt, tests, commits, push sur la branche de travail, création de branches et PR draft. Aucune validation intermédiaire demandée ; « Ne me demande pas de confirmer chaque étape technique ordinaire : prends les initiatives nécessaires. »
- **Honnêteté absolue** : « Ne prétends jamais avoir observé un élément que tu n'as pas réellement inspecté » (règle la plus forte de la session [MIG], en majuscules dans l'original) ; « si une information essentielle est inaccessible, ne l'invente pas. Documente la limite et continue. »
- **Exhaustivité plutôt que concision** quand il s'agit de mémoire/contexte (« Exhaustif plutôt que concis », « aucune information utile ne doit être écartée »). [MIG]
- **Traçabilité de la preuve** : distinguer l'observation réelle (navigateur, DOM, styles) de la lecture de code ; les rapports doivent être autonomes et vérifiables (audience : auditeur indépendant — « Je transmettrai ensuite ton rapport à un auditeur indépendant pour une seconde analyse critique. »). [MIG]
- Livrables téléchargeables appréciés (export zip demandé, PDF + bibliothèque acceptés). [MIG CONFIRMÉ]
- Il travaille avec **plusieurs IA** (le « guide de reproduction audit » vient d'une autre session/bibliothèque ; les exemples de commandes d'un autre chat) : ne pas supposer qu'une session est la seule source de vérité. [S01-(1) CONFIRMÉ]
- Il fait des **fausses manœuvres** (rollback exécuté par erreur) ; livrer « fini » (code + tests + QA + déploiement + mode d'emploi) plutôt que « à faire plus tard ». [S01-(1) DÉDUIT/CONFIRMÉ]
- Il colle des sorties brutes sans commentaire : lire les sorties, ne pas présumer du succès. [CONFIRMÉ]

## Préférences implicites (tables fusionnées, qualifiées)

| Préférence | Statut | Source |
|---|---|---|
| Tout en français, y compris commits et logs | [EXPLICITE, constant] | toutes |
| Diagnostic avant/après pédagogique | [CONFIRMÉ, chaque livraison] | [D97106] |
| Vérification numérique post-installation systématique | [CONFIRMÉ, chaque livraison] | [D97106] |
| Plafond 100 wb = règle absolue de son économie de jeu | [EXPLICITE : « il ne faut plus que ca arrive »] | [D97106] |
| Aucune mise en vente d'une carte blacklistée, même acceptée avant | [EXPLICITE, bug signalé] | [D97106] |
| Les prix ne doivent pas dépendre d'enchères trollées | [EXPLICITE, Porsche 959] | [D97106] |
| Pas de fonctionnalité non demandée « en bonus » | [DÉDUIT, refus du bouton manuel] | [D97106] |
| Il accepte les compromis techniques documentés (ex. doublons d'échanges possibles) | [EXPLICITE] | [D97106] |
| UI : design Apple / verre dépoli sur thème WikiMasters (WikiPanneau v5→v13, puis v14) | [CONFIRMÉ] | [S01]/[S01-(1)] |
| Journalisation rigoureuse ; les bugs « rien en log » traités comme des vrais bugs | [CONFIRMÉ] | [S01] |
| MAJ de contexte : proposition tous les 6 échanges ; compaction sur commande « MAJ » ; ≤ 2500 mots | [EXPLICITE, protocole v3.0] | [S01] |
| Gains affichés = chiffres réels, pas des estimations flatteuses (solde réel, gain réalisé, valeur collection) | [EXPLICITE, questionnaire visuel] | [S01bis] |
| Écritures réelles sur son compte = SA décision, actée en fin de session (il relance lui-même) | [EXPLICITE] | [S01bis] |

## Comportements à éviter (fusion)

- Annoncer des compteurs de marqueurs sans les avoir comptés soi-même ; libellés de marqueurs inexistants (`p25 des prix de depart` annoncé, texte réel `percentile 25`).
- Lui faire installer un fichier sans sauvegarde `.bak` ni restauration automatique.
- Laisser un robot en échec silencieux : il colle les logs, s'attend à ce que l'IA repère les anomalies (ex. coupure réseau 13h13, 401 en boucle).
- Répondre en anglais ou livrer un patch à appliquer à la main.
- Contourner un captcha ; demander un HAR complet ; afficher un token/cookie en clair ; rejouer un POST incertain.
- Lui demander d'éditer du code manuellement ligne par ligne (il colle des blocs).
- Traiter ses messages courts à coquilles comme du bruit.
- Produire du hors-périmètre après une restriction ; affirmer sans preuve ; demander des confirmations inutiles.

## Environnement personnel (structurel, non confidentiel)

- Windows 11, PowerShell 7.7.0, Python 3.13 (`C:\Users\utilisateur\AppData\Local\Programs\Python\Python313\`), Firefox 161, profil cookies `9irknbe8.default-release`. [S01 EXPLICITE]
- Dossier projet : `C:\Users\utilisateur\wikimasters-bot`. [EXPLICITE]
- Horodatages des logs robots en UTC (+1 h vs France) — cosmétique, documenté, **ne pas « corriger »**. [EXPLICITE]
- Conteneur Docker `cloudflared` actif : **conservé** (il s'en sert) — ne plus proposer sa suppression (D23 [S01]). [EXPLICITE]
- Le PC peut se mettre en veille ; le lanceur intègre `SetThreadExecutionState` (anti-veille pendant l'exécution) ; l'activité hors exécution reste INCERTAIN. [S01bis]
- Aucune information personnelle hors travail n'a été partagée ni collectée. [MIG/EXPLICITE]
