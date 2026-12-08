# AUDIT INDÉPENDANT — WIKIMASTERS / WIKIPANNEAU

**Rapport technique et fonctionnel — 2 décembre 2026**  
**Périmètre analysé :** 15 fichiers transmis (2 fichiers d'interface/données et 13 scripts Python).  
**Nature de l'audit :** revue statique du code, des règles métier, des flux de données et des contrôles de sécurité.  
**Destinataire :** IA développeuse chargée de corriger et faire évoluer le projet.

---

## 0. Synthèse exécutive

### Verdict

Le projet possède une base de travail intéressante : les rôles sont relativement séparés entre le panneau, l'accès API, l'analyse du marché, les ventes, les packs, les enchères et les transferts. Plusieurs protections utiles existent déjà : le mode lecture est activé par défaut dans `wiki_api.py`, les écritures passent généralement par `api_post()`, les robots utilisent des verrous mono-instance, les transferts manuels sont simulés par défaut et le panneau est lié à `127.0.0.1`.

Cependant, le code présente des incohérences qui touchent directement les garanties de sécurité, la fiabilité des automatisations et la justesse des données. Le problème principal n'est donc pas le style de l'interface : **le système ne garantit pas encore partout que l'action affichée, l'action réellement exécutée et l'état enregistré en base correspondent**.

### Décision recommandée

**Ne pas activer globalement les écritures réelles avant correction et validation des anomalies P0 et P1 de ce rapport.** En particulier, il faut corriger le DELETE non protégé du panneau, empêcher le rejeu d'une ouverture de pack au résultat incertain et imposer un opt-in explicite au robot `sniper`.

Cette recommandation ne signifie pas que toutes les fonctions sont défectueuses. Elle signifie que les contrôles ne sont pas suffisamment homogènes pour autoriser sereinement l'activation d'un mode d'écriture global.

### Les constats les plus importants

1. `panneau.py` annule une enchère avec `requests.Session.delete()` sans vérifier `ALLOW_WRITES` : cette action contourne le verrou central.
2. `packs_auto.py` peut retenter une ouverture après un timeout que `wiki_api.api_post()` qualifie pourtant de résultat incertain et potentiellement déjà envoyé.
3. `sniper.py` considère les mises activées par défaut (`SNIPER_BID_OK=1`) ; le mode devient donc actif dès que le verrou d'écriture global est ouvert.
4. `sales_from_history.py` transforme des moyennes hebdomadaires en lignes de `sales_cache`, puis `estimate_card()`, `compute_market_state()` et l'entraînement du modèle les consomment comme des ventes.
5. Plusieurs écrans promettent des seuils et des états qui ne correspondent pas au code ou à l'échantillon de données fourni.
6. Le panneau peut lancer ou lire des fichiers à partir d'un nom de robot envoyé dans une requête, sans liste blanche stricte.
7. La surveillance de processus repose surtout sur la date du dernier log, pas sur un PID/heartbeat vérifié ; `sniper` et `tresorie` ne sont pas présents dans la liste de santé affichée.

### Échelle de priorité

| Niveau | Signification | Traitement |
|---|---|---|
| **P0 — bloquant** | Risque direct d'action non autorisée, répétée ou financièrement indésirable | À corriger avant toute écriture réelle |
| **P1 — majeur** | Risque important d'état ou de données faux, d'action prématurée ou de faille de contrôle | À corriger avant usage automatisé régulier |
| **P2 — important** | Fiabilité, performance, observabilité, cohérence fonctionnelle | À planifier dans la refonte proche |
| **P3 — amélioration** | Ergonomie, accessibilité, maintenabilité et finition | Après stabilisation du cœur |

---

## 1. Périmètre et méthode

### Fichiers reçus et examinés

| Domaine | Fichiers |
|---|---|
| Interfaces et données | `dashboard.html`, `dashboard_data.js` |
| Serveur et panneau de contrôle | `panneau.py` |
| API, base et estimations | `wiki_api.py` |
| Analyse et collection | `analyse_marche.py` |
| Vente et enchères | `ventes_auto.py`, `sniper.py`, `flip_scan.py` |
| Packs | `packs_auto.py` |
| Trésorerie et transferts | `tresorie.py`, `transferts.py` |
| Historique et modèle | `historique_prix.py`, `sales_from_history.py`, `entrainer_modele.py` |
| Authentification navigateur | `refresh_cookie.py` |

### Vérifications effectuées

- Lecture du code transmis et des dépendances visibles entre modules.
- Vérification des points d'entrée, boucles, appels API, transactions SQLite, contrôles d'écriture, traitements d'erreur et états de robots.
- Compilation syntaxique des scripts Python avec `compileall` : réussite.
- Vérification syntaxique JavaScript avec `node --check` : réussite pour `dashboard_data.js`, le JavaScript intégré à `dashboard.html` et celui de la page intégrée à `panneau.py`.
- Lecture/contrôle de structure HTML basique des pages fournies.
- Comparaison de la description affichée dans l'interface avec les règles métier présentes dans les scripts.

### Ce qui n'a pas été réalisé

Cet audit est une **revue statique du code**. Le site n'a pas été ouvert dans un navigateur et les robots n'ont pas été exécutés contre le service distant. Je n'ai pas effectué de test d'intrusion, de mesure réelle de latence, de test de charge, ni de simulation d'écriture sur le compte.

Les éléments suivants n'étaient pas dans les pièces reçues :

- `.env` (donc les valeurs réellement actives des drapeaux et des clés sont inconnues) ;
- `bot.db` et les données complètes de la base ;
- journaux complets et fichiers de log de chaque robot ;
- scripts lanceurs `demarre_tout.bat` et `redemarre_tout.bat` appelés par le panneau ;
- générateur de `dashboard_data.js` ;
- module `modele_prix2.py`, importé par `wiki_api.py` ;
- captures d'écran et test réel de l'interface sur desktop/mobile.

Les conclusions sont donc qualifiées comme suit :
- **Confirmé dans le code** : le comportement découle directement du code transmis.
- **Risque conditionnel** : l'effet dépend d'une configuration, d'une réponse API ou d'un élément externe non fourni.
- **À vérifier en exécution** : la logique semble fragile, mais il faut le confirmer avec un test runtime ou des données réelles.

---

## 2. Architecture fonctionnelle reconstituée

### 2.1 Vue d'ensemble

```text
                      ┌─────────────────────────────┐
                      │       Site WikiMasters      │
                      │     API + marché + compte   │
                      └──────────────┬──────────────┘
                                     │
                               wiki_api.py
                        sessions / GET / POST / DB
                                     │
          ┌──────────────────────────┼────────────────────────────┐
          │                          │                            │
   analyse_marche.py           ventes_auto.py                 packs_auto.py
   marché / collection         propositions / listings        ouverture packs
          │                          │                            │
          ├── historique_prix.py     ├── notifications             │
          │                          │                            │
          └── entrainer_modele.py     └── list_card()               │
                                     │                            │
                               sniper.py / flip_scan.py        tresorie.py
                               enchères / opportunités         transferts.py
          │                          │                            │
          └──────────────────────────┴────────────────────────────┘
                                     │
                             bot.db / log.jsonl
                                     │
                     ┌───────────────┴────────────────┐
                     │                                │
              panneau.py                         dashboard.html
         serveur local + contrôle              tableau de bord séparé
         et interface interactive              alimenté par JS généré
```

Ce schéma est reconstruit à partir des imports, des appels et des descriptions présents dans les fichiers. Il ne prouve pas l'architecture complète du dossier d'origine.

### 2.2 Deux interfaces différentes

Le projet transmis contient deux présentations distinctes :

- `dashboard.html` : tableau de bord relativement simple, alimenté par `dashboard_data.js`, avec actualisation annoncée toutes les cinq secondes ;
- `panneau.py` : serveur HTTP local sur `127.0.0.1:8765`, qui embarque une autre page HTML/JavaScript avec des onglets et des actions de pilotage.

Les deux interfaces ont des objectifs qui se recoupent, mais elles ne partagent pas le même mécanisme de données. Le générateur de `dashboard_data.js` n'a pas été fourni. Il est donc impossible de confirmer qu'il s'agit de deux interfaces encore maintenues, d'une ancienne version et d'une nouvelle, ou d'un écran de secours.

**Recommandation structurante : choisir un tableau de bord de référence** et faire consommer à toutes les vues une même API d'état versionnée. Tant que les deux restent en parallèle, afficher clairement laquelle est officielle et laquelle est historique/lecture seule.

### 2.3 Source de vérité

Le projet utilise principalement :

- `bot.db` pour les enchères observées, les ventes, les propositions, les états du marché, les estimations et l'historique ;
- `log.jsonl` pour les événements des robots et la reconstitution de certaines notifications ;
- `.env` pour l'authentification et les paramètres ;
- des fichiers annexes tels que `blacklist.txt`, `stop.txt`, `captcha_vu.flag` et `captcha_resolu.flag`.

Le modèle actuel mélange parfois état courant, événements observés, agrégats historiques et événements de simulation dans une même table ou dans une même règle de calcul. C'est l'un des principaux axes de correction.

---

## 3. Constats critiques détaillés

## P0 — Bloquant avant écriture réelle

### AUD-01 — L'annulation d'une enchère contourne le verrou global d'écriture

**Fichier / zone :** `panneau.py`, fonction `do_action()`, lignes 648–655.  
**Constat confirmé :** la branche `typ == "annuler"` appelle directement `s.delete(...)` sur une session `requests`. Elle ne passe pas par `wiki_api.api_post()` et ne teste pas `ALLOW_WRITES`.

**Pourquoi c'est grave :** le code central indique que les écritures sont bloquées tant que `WIKI_DRY_RUN=0` et `WIKI_ALLOW_WRITES=1` ne sont pas réunis. Le bouton d'annulation reste néanmoins capable d'envoyer un DELETE si l'utilisateur est authentifié dans le panneau. Le verrou central ne couvre donc pas toutes les opérations qui modifient le compte.

**Correction exigée :**
1. centraliser toutes les méthodes qui modifient l'état distant : POST, DELETE, PATCH, PUT ;
2. faire vérifier `ALLOW_WRITES` dans cette couche unique ;
3. interdire les appels directs à `session.delete()` dans les modules métier ;
4. valider l'identifiant d'enchère comme chaîne au format attendu avant de construire le chemin ;
5. journaliser l'action, son identifiant, le code HTTP et son résultat sans secret.

**Tests de validation :**
- avec `WIKI_DRY_RUN=1`, le DELETE n'est jamais envoyé ;
- avec `WIKI_ALLOW_WRITES=0`, le DELETE n'est jamais envoyé ;
- l'interface affiche explicitement « écriture désactivée » ;
- seul le couple de paramètres autorisant les écritures permet d'atteindre le client réseau ;
- un identifiant invalide est refusé avant tout appel.

**Priorité : P0.**

### AUD-02 — Une ouverture de pack au résultat incertain peut être rejouée

**Fichiers / zones :** `wiki_api.py`, lignes 245–267 ; `packs_auto.py`, lignes 26–59 et 66–88.

**Constat confirmé :** en cas d'exception réseau pendant un POST, `api_post()` renvoie `{"__error__": ..., "__sent__": True}` et précise que la requête a peut-être été envoyée. `open_packs()` convertit cette réponse en statut `error`. `drain_packs()` retente alors la fonction après cinq secondes, jusqu'à deux erreurs.

**Pourquoi c'est grave :** un timeout ne prouve pas que le serveur n'a pas exécuté l'ouverture. La première ouverture peut avoir réussi côté serveur alors que la réponse s'est perdue. Rejouer le POST peut alors consommer un deuxième pack ou produire une opération inattendue.

**Correction exigée :**
- distinguer strictement `refusé avant envoi`, `échec certain`, `résultat inconnu` et `succès confirmé` ;
- dès que `__sent__ == True`, interrompre la chaîne et ne jamais renvoyer le POST automatiquement ;
- effectuer une lecture de réconciliation (inventaire, compteur de packs ou événement de compte) avant toute décision humaine ;
- conserver un état durable `pending_unknown` avec l'identifiant de tentative et son heure ;
- remplacer la récursion de régénération à la ligne 46 par une boucle bornée, avec une limite de temps et de tentatives.

**Tests de validation :** simuler un timeout après envoi, puis une réussite serveur invisible au client : une seule tentative POST doit être observée. Le robot doit rester en état « résultat à vérifier » et ne pas ouvrir un deuxième pack.

**Priorité : P0.**

### AUD-03 — Le robot `sniper` est activé par défaut lorsque le verrou général est levé

**Fichier / zone :** `sniper.py`, ligne 30 et lignes 143–162.

**Constat confirmé :** `BID_OK` vaut `ENV.get("SNIPER_BID_OK", "1") == "1"`. En l'absence de variable dans `.env`, les mises sont donc autorisées par le drapeau propre au sniper. Le second verrou `ALLOW_WRITES` bloque encore les opérations par défaut, mais dès que l'écriture globale est activée pour une autre fonction, le sniper peut miser sans activation séparée explicite.

**Pourquoi c'est grave :** le drapeau général `WIKI_ALLOW_WRITES` est partagé par plusieurs robots. Une activation destinée à une mise en vente, une ouverture de pack ou un transfert peut également ouvrir la possibilité d'enchérir automatiquement.

**Correction exigée :**
- valeur par défaut de `SNIPER_BID_OK` : `0` ;
- activation par double opt-in explicite, distinct du verrou global ;
- état visible dans le panneau : « sniper en veille », « simulation » ou « mises actives » ;
- demander une confirmation dédiée au moment de la première activation, hors simple redémarrage du robot ;
- ajouter des limites configurées et vérifiées côté serveur avant chaque enchère.

**Tests de validation :** avec `.env` dépourvu de `SNIPER_BID_OK`, aucun POST de mise n'est possible même si `ALLOW_WRITES=True`. Le test ne doit passer en mode actif qu'avec le drapeau explicite et un budget disponible.

**Priorité : P0.**

---

## P1 — Majeur avant automatisation régulière

### AUD-04 — Le sniper ne préserve pas la réserve et marque une cible comme traitée trop tôt

**Fichier / zone :** `sniper.py`, lignes 95–100, 123–151 et 139–142.

**Constats confirmés :**
- le robot se réveille dès que le solde atteint `SNIPER_SOLDE_MIN` (100) ;
- il accepte ensuite une mise pouvant aller jusqu'à `SNIPER_MAX_BID` (5) et jusqu'au solde total ; il ne calcule pas `solde - réserve` ;
- il écrit l'enchère dans `sniper_seen` et valide la transaction SQLite **avant** de vérifier `BID_OK`, `ALLOW_WRITES`, la fraîcheur de l'enchère et le résultat du POST ;
- lors de la relecture, une réponse qui n'a pas la forme attendue peut être considérée active par défaut si le champ `status` est absent.

**Impact :** la réserve de 100 wb annoncée par `tresorie.py` peut être entamée par une mise. Le mode journalisation/dry-run consomme aussi la cible et l'empêche d'être considérée lors d'un futur passage. Une réponse API incomplète ne provoque pas un arrêt suffisamment prudent.

**Correction exigée :**
1. définir une réserve unique et partagée ; calculer `budget_disponible = max(0, solde - réserve)` ;
2. exiger `mise <= budget_disponible`, pas simplement `mise <= solde` ;
3. enregistrer les états `candidate_seen`, `would_bid`, `bid_attempted`, `bid_confirmed`, `bid_rejected`, `bid_unknown` séparément ;
4. ne pas marquer une enchère comme définitivement traitée en mode simulation ;
5. si le GET de vérification ne contient pas une enchère et un statut explicite `active`, abandonner sans POST ;
6. rafraîchir le solde juste avant la mise et vérifier les limites.

**Tests :** solde 100, 101 et 105 wb ; chaque scénario doit démontrer que la réserve reste intacte. Tester aussi un GET `null`, un JSON vide, un JSON sans statut et une enchère déjà terminée : aucun POST ne doit partir.

**Priorité : P1.**

### AUD-05 — Les actions robot du panneau ne sont pas limitées à une liste blanche

**Fichier / zone :** `panneau.py`, lignes 670–716.

**Constat confirmé :** `action_robot()` construit `script = nom + ".py"`, puis vérifie seulement `os.path.exists(os.path.join(BASE, script))`. Le nom fourni par la requête n'est pas comparé à une liste de robots autorisés et le chemin n'est pas normalisé pour garantir qu'il reste dans le dossier du projet. Le nom est aussi concaténé dans une commande PowerShell de recherche de processus. `log_robot()` construit également un chemin à partir du nom envoyé.

**Impact :** un utilisateur disposant d'un jeton du panneau pourrait sortir du périmètre prévu pour sélectionner un script ou un fichier journal. La concaténation dans une commande PowerShell rend en plus le traitement fragile face aux caractères spéciaux. Le fait que le serveur écoute sur `127.0.0.1` réduit l'exposition réseau, mais ne remplace pas une validation correcte.

**Correction exigée :**
- définir un dictionnaire statique `ROBOT_REGISTRY` avec nom logique, chemin exact, log exact, type et commande de lancement ;
- refuser tout nom absent de cette liste ;
- utiliser `Path.resolve()` et vérifier que le chemin final reste sous `BASE` ;
- ne jamais injecter une valeur de requête dans une chaîne de commande PowerShell ;
- mieux encore, conserver les PID au démarrage et contrôler les processus à partir de ces PID, plutôt que de rechercher un texte arbitraire dans leur ligne de commande ;
- appliquer la même liste blanche à la lecture des logs.

**Tests :** nom inconnu, chemin parent, chemin absolu, caractères spéciaux, nom proche d'un robot valide : tous doivent être rejetés. Aucun fichier hors projet ne doit être lu ou exécuté.

**Priorité : P1.**

### AUD-06 — Les moyennes hebdomadaires sont traitées comme des ventes individuelles

**Fichiers / zones :** `sales_from_history.py`, lignes 10–25 ; `wiki_api.py`, lignes 374–408 et 430–456 ; `entrainer_modele.py`, lignes 38–47 ; `panneau.py`, lignes 410–412.

**Constat confirmé :** `sales_from_history.py` copie les agrégats `price_history` de type `weekly` dans `sales_cache`. La valeur `avg` devient `final_price`, et la date de début de semaine devient `settled_at`. Le champ `source='price_history'` existe, mais les principales fonctions de calcul ne filtrent pas cette source :
- `estimate_card()` lit toutes les lignes de `sales_cache` ;
- `compute_market_state()` agrège toutes les lignes ;
- le modèle hédonique entraîne ses données sur toutes les lignes ;
- le panneau compte toutes les lignes pour sa liquidité sur 14 jours.

**Impact :** une moyenne hebdomadaire n'est pas une transaction. Elle peut être comptée comme une vente réelle, augmenter artificiellement le nombre d'observations, modifier une médiane, influencer la confiance, la liquidité, les estimations et les données d'apprentissage. Le tableau de bord affiche pourtant « ventes réelles observées ».

**Correction exigée :**
1. séparer les événements de vente (`sales_cache` ou `sales`) des agrégats (`price_history`) ;
2. ne jamais injecter des moyennes de période comme des transactions individuelles ;
3. si le modèle doit exploiter ces agrégats, les intégrer par une branche statistique dédiée, avec pondération et provenance explicites ;
4. dans tous les calculs de nombre de ventes réelles, utiliser uniquement les transactions `source='live'` ;
5. revoir et reconstruire les estimations et le modèle après correction, car les données déjà contaminées ne seront pas réparées par le seul changement de code ;
6. indiquer dans les interfaces la provenance : vente observée, agrégat hebdomadaire, estimation de marché, plancher, modèle.

**Tests :** injecter une vente réelle et un agrégat hebdomadaire pour la même carte : le nombre de ventes réelles doit rester à un ; la confiance fondée sur le nombre de transactions ne doit pas augmenter à cause de l'agrégat.

**Priorité : P1.**

### AUD-07 — Les états de marché périmés peuvent rester exploitables indéfiniment

**Fichier / zone :** `wiki_api.py`, lignes 410–419 et 430–456.

**Constat confirmé :** `compute_market_state()` ne met à jour que les groupes présents dans les données des 30 derniers jours. Il ne supprime pas les groupes devenus absents. `estimate_card()` utilise ensuite une ligne existante sans âge maximal ; après sept jours, la confiance est seulement multipliée par 0,5. Avec au moins cinq observations, elle peut rester à 0,5 même si l'état est ancien.

**Impact :** une ancienne médiane de marché peut encore être utilisée dans les décisions, y compris par `sniper.py` qui accepte une confiance égale à 0,5. Une catégorie qui n'a plus de ventes récentes peut donner une illusion de connaissance actuelle.

**Correction exigée :**
- imposer un âge maximal d'exploitation à `market_state` ;
- au-delà du TTL, marquer la donnée indisponible ou réduire la confiance sous tous les seuils d'action ;
- conserver éventuellement l'ancien point pour l'historique, mais ne pas le présenter comme actuel ;
- afficher `updated_at`, le nombre d'observations, leur fenêtre temporelle et leur source dans le détail d'une carte.

**Tests :** groupe mis à jour hier, il y a 8 jours, 31 jours et jamais mis à jour ; les décisions automatiques doivent être bloquées au-delà du TTL configuré.

**Priorité : P1.**

### AUD-08 — Un chargement partiel de collection peut produire un portefeuille incomplet comme s'il était valide

**Fichier / zone :** `analyse_marche.py`, lignes 129–150 et 205–248.

**Constat confirmé :** `fetch_collection()` arrête la pagination lorsque `api_get()` renvoie une réponse vide ou invalide, puis retourne les cartes déjà collectées. `refresh_collection()` considère qu'une liste non vide suffit et calcule les analytics et un nouveau snapshot sur cette liste.

**Impact :** une panne temporaire à la page 5 peut produire un portefeuille ne contenant que les pages 0 à 4, puis enregistrer cette valeur partielle comme valeur totale. Le graphique peut ensuite donner l'impression d'une baisse ou d'une hausse réelle.

**Correction exigée :** renvoyer un résultat structuré comportant `cards`, `complete`, `pages_read`, `expected_total` et `error`. Ne modifier les lignes courantes et ne créer un snapshot qu'après une pagination complète. En cas d'échec, garder le dernier état valide et signaler explicitement les données périmées.

**Tests :** simuler une erreur réseau à la première page, au milieu et à la dernière page. Aucun nouveau snapshot ne doit être écrit tant que l'import n'est pas complet.

**Priorité : P1.**

### AUD-09 — Le suivi des enchères peut les archiver prématurément

**Fichier / zone :** `ventes_auto.py`, lignes 296–339.

**Constat confirmé :** lorsque la réponse de détail ne contient pas de statut, le code peut considérer l'enchère terminée si elle est absente de `/api/marketplace/mine` depuis plus de deux minutes (`age_min > 2`). Une absence dans une réponse de liste ne prouve pourtant pas que l'enchère est terminée : il peut s'agir d'un retard API, d'une pagination, d'un échec ou d'une incohérence transitoire.

**Impact :** le robot peut fermer un listing encore actif, libérer un slot localement et proposer à nouveau une carte déjà mise en vente.

**Correction exigée :**
- ne conclure à un état final que sur un statut serveur explicite ou après expiration réelle (`listed_at + duration + marge`) ;
- exiger plusieurs absences consécutives confirmées ;
- distinguer `unknown`, `active`, `sold`, `expired`, `cancelled` ;
- ne jamais assimiler une erreur de lecture à une fin d'enchère.

**Tests :** API `mine` temporairement vide, GET détail en erreur, listing encore actif, listing expiré et listing vendu. Aucun état incertain ne doit libérer le slot.

**Priorité : P1.**

### AUD-10 — L'arrêt global annoncé n'est pas relié aux boucles des robots dans le code fourni

**Fichier / zone :** `panneau.py`, lignes 21 et 612–630 ; boucles principales des scripts.

**Constat confirmé dans les fichiers transmis :** `panneau.py` écrit `stop.txt` et promet un arrêt propre sous 60 secondes. Or aucun des scripts transmis (`analyse_marche.py`, `packs_auto.py`, `ventes_auto.py`, `sniper.py`, `tresorie.py`) ne lit ce fichier ou ne vérifie un signal d'arrêt partagé dans sa boucle principale. Le panneau utilise aussi `taskkill /F` pour arrêter individuellement un robot, ce qui termine le processus de force.

**Limite :** les fichiers lanceurs `.bat` n'ont pas été transmis. Ils pourraient surveiller `stop.txt`, mais cela ne peut pas être vérifié ici.

**Impact :** l'action « tout arrêter » peut n'être qu'un fichier marqueur sans effet sur les boucles Python, à moins que le lanceur externe fournisse le mécanisme manquant. Les arrêts individuels forcés ne permettent pas toujours de finaliser une action en cours ni de fermer proprement les ressources.

**Correction exigée :** définir un seul mécanisme d'arrêt : événement IPC, signal, fichier surveillé par chaque boucle ou superviseur central. Le panneau doit envoyer un arrêt gracieux, attendre la confirmation, puis seulement forcer l'arrêt après un délai explicite. Afficher l'état réel du processus.

**Tests :** arrêter séparément chaque robot, puis tous les robots ; vérifier qu'aucune nouvelle requête ne part après le signal, que la DB est fermée proprement et que le panneau reste disponible.

**Priorité : P1.**

### AUD-11 — Les estimations et la tarification ne séparent pas suffisamment les cartes shiny

**Fichiers / zones :** `wiki_api.py`, lignes 374–408 ; `ventes_auto.py`, lignes 54–66 et 83–102 ; `panneau.py`, lignes 556–590.

**Constats confirmés :**
- `estimate_card()` interroge `sales_cache` par `card_id` mais ne filtre pas `is_shiny`. La variante normale et la variante shiny peuvent donc être mélangées dans les ventes utilisées pour l'estimation.
- `market_floor()` lit uniquement le marché `is_shiny=0` ; `best_ask()` ne filtre pas non plus la variante.
- l'action « express » de `do_validate()` appelle `list_card()` sans transmettre la valeur `is_shiny` de la proposition. Le paramètre retombe donc sur `False`.

**Impact :** l'estimation d'une carte shiny peut être calculée avec des prix non shiny, et l'action express peut tenter de lister l'exemplaire normal à la place du bon exemplaire.

**Correction exigée :** ajouter `is_shiny` à toutes les requêtes de prix, de liquidité, de plancher et de meilleure offre, et le transmettre dans tous les chemins de listing (manuel, express, auto et reprise). Le fallback vers la variante normale doit être explicite, visible et désactivable pour les actions automatiques.

**Tests :** créer deux exemplaires d'un même `card_id`, un normal et un shiny, avec prix très différents ; vérifier les estimations et l'identifiant d'exemplaire envoyé pour chaque parcours d'inscription.

**Priorité : P1.**

### AUD-12 — La trésorerie envoie automatiquement tout excédent sans garde dédiée de réconciliation

**Fichier / zone :** `tresorie.py`, lignes 20–33 et 36–50 ; `transferts.py`, lignes 62–99.

**Constat confirmé :** dès que `ALLOW_WRITES` est vrai et que le solde dépasse `TRANSFERT_RESERVE`, `tresorie.py` calcule l'excédent et appelle `simule_ou_envoie(..., True)`. La boucle recommence environ toutes les quatre minutes. Le transfert automatique ne possède pas de drapeau propre tel que `TREASURY_AUTO=1`.

**Risque conditionnel :** le code ne vérifie pas explicitement les transferts déjà ouverts ou en attente avant de créer une nouvelle offre. L'effet exact dépend du moment où le serveur réserve/déduit les wikibidous lors de la création d'un trade, comportement qui n'est pas démontré par les fichiers fournis.

**Correction exigée :**
- garder l'automatisation de trésorerie désactivée par défaut ;
- exiger un opt-in indépendant du verrou global ;
- vérifier les trades ouverts/en attente avant tout nouveau transfert ;
- enregistrer un identifiant d'opération et empêcher les doublons ;
- prévoir une limite par cycle et une limite quotidienne configurable ;
- afficher la somme à transférer et la réserve protégée avant activation.

**Tests :** balance au-dessous, égale et au-dessus de la réserve ; trade déjà en attente ; réponse de transfert incertaine ; destination absente ; redémarrage du robot après transfert.

**Priorité : P1.**

---

## P2 — Fiabilité, données, observabilité et interface

### AUD-13 — Le rapprochement des ventes utilise le titre de la carte comme identifiant

**Fichier / zone :** `panneau.py`, lignes 320–376 et 393–405.

**Constat confirmé :** `_sync_ventes_site()` extrait le titre depuis le texte de notification puis met à jour les propositions avec `WHERE title=?`. `compute_state()` rapproche les achats et ventes par titre (`achats_par_titre`). Deux cartes différentes ayant le même titre, une variation de nom ou un message mal analysé peuvent donc être rapprochés à tort.

**Impact :** bénéfice réalisé, coût d'acquisition et statut de proposition potentiellement faux. Une notification peut aussi mettre à jour plusieurs propositions portant le même titre.

**Correction :** utiliser d'abord les identifiants stables du serveur (auction ID, card ID, trade ID). Conserver le titre comme donnée d'affichage, jamais comme clé de rapprochement. Si une notification ne contient pas d'identifiant exploitable, l'enregistrer `unmatched` pour rapprochement manuel plutôt que de deviner.

**Priorité : P2.**

### AUD-14 — La gestion HTTP des erreurs 429 et des codes POST n'est pas suffisamment bornée

**Fichier / zone :** `wiki_api.py`, lignes 202–223 et 245–267.

**Constats confirmés :**
- `api_get()` relance récursivement la même fonction après un 429, sans nombre maximal de tentatives ni budget temporel global ;
- `Retry-After` est converti directement en entier ; une valeur non numérique peut lever une exception ;
- `api_post()` journalise `post_done` pour tous les statuts autres que 401 et 429, sans vérifier explicitement une réponse 2xx.

**Impact :** le robot peut rester bloqué longtemps sur un service limité, empiler des appels récursifs, ou journaliser comme « terminé » un POST qui a reçu un 4xx/5xx. Certains consommateurs peuvent ensuite interpréter incorrectement le retour.

**Correction :** implémenter des retries bornés, un backoff exponentiel plafonné, une valeur `Retry-After` validée et un résultat HTTP structuré (`status_code`, `sent`, `confirmed`, `retryable`, `body`). Ne produire `post_done` que pour un succès explicitement défini.

**Priorité : P2.**

### AUD-15 — Le modèle hédonique n'est pas évalué sur des données de validation

**Fichier / zone :** `entrainer_modele.py`, lignes 38–77 ; `wiki_api.py`, lignes 304–329 et 421–424.

**Constats confirmés :**
- le modèle entraîne sur une moyenne de ventes par carte ;
- le R² affiché est calculé sur les mêmes observations que celles utilisées pour l'entraînement ; il ne mesure donc pas la capacité de généralisation ;
- la confiance renvoyée par `_hedonic_estimate()` est fixée à 0,2 ou 0,35 ; le robot de vente demande au minimum 0,4 et le sniper au minimum 0,5 ;
- la branche hédonique est consultée après `market_state`, qui peut donc la masquer ;
- le module `modele_prix2.py` n'a pas été fourni et son comportement n'a pas pu être vérifié.

**Impact :** on ne peut pas conclure de la seule valeur R² affichée que le modèle soit suffisamment fiable pour l'automatisation. Dans le code actuel, le résultat hédonique ne satisfait pas les seuils d'action des robots ventes et sniper.

**Correction :** prévoir un jeu de validation temporel, une comparaison à une baseline simple, des métriques d'erreur (MAE, MdAPE ou équivalent), des intervalles, un rapport par rareté et une version du modèle. La confiance doit être calibrée à partir des erreurs mesurées, pas d'une constante arbitraire. Ajouter un point d'entrée `main()` et un garde `if __name__ == '__main__'` pour éviter l'entraînement à l'import.

**Priorité : P2.**

### AUD-16 — Les commandes de vente par préfixe peuvent agir sur plusieurs cartes

**Fichier / zone :** `ventes_auto.py`, lignes 455–486.

**Constat confirmé :** `approve()` sélectionne toutes les propositions dont le `card_id` commence par le préfixe saisi, puis les traite toutes. `reject()` refuse également toutes les correspondances. La documentation de l'interface présente pourtant le préfixe comme identifiant court d'une action unique.

**Impact :** une collision de préfixe ou un préfixe trop court peut entraîner plusieurs listings ou refus involontaires.

**Correction :** imposer une correspondance unique. Si plusieurs résultats existent, ne rien modifier et afficher les cartes candidates avec un identifiant plus long. Faire la même vérification dans le panneau et la CLI.

**Priorité : P2.**

### AUD-17 — L'état « actif » d'un robot dépend du dernier log, pas de sa santé réelle

**Fichier / zone :** `panneau.py`, lignes 490–511 ; `dashboard_data.js` fourni.

**Constat confirmé :** le panneau considère qu'un robot est vivant lorsque le fichier de log a été modifié dans les quinze dernières minutes. Un processus peut être bloqué ou mort tout en laissant un log récent ; un robot parfaitement vivant mais silencieux pendant une longue opération peut être marqué inactif.

Le panneau liste trois robots continus et cinq robots de chaîne, mais ne recense pas `sniper` ni `tresorie`, alors que l'échantillon de journal `dashboard_data.js` indique leur lancement.

L'échantillon montre aussi le robot « Packs » en vert/actif alors que sa dernière ligne indique une vérification anti-bot nécessaire. L'activité du processus et la réussite du travail sont deux états différents.

**Correction :** enregistrer PID, heure du dernier heartbeat, état métier, dernière erreur, prochaine exécution et état d'authentification. Définir un registre unique de tous les robots. Afficher séparément : processus vivant, travail en pause, action bloquée, erreur, vérification humaine requise.

**Priorité : P2.**

### AUD-18 — Les libellés du dashboard ne reflètent pas les règles métier réelles

**Fichiers / zones :** `dashboard.html`, lignes 60–69 et 71–78 ; `ventes_auto.py`, lignes 251–290 ; `analyse_marche.py`, lignes 182–194 et 300–304 ; échantillon `dashboard_data.js`.

**Constats confirmés :**
- le dashboard dit que les propositions concernent les cartes estimées à au moins 100 wb ; le code de création des propositions ne vérifie que la confiance minimale de 0,4 ;
- l'échantillon transmis contient des propositions estimées entre 11,4 et 17,4 wb ;
- le dashboard dit que « À surveiller » concerne les cartes juste sous 100 wb, mais l'échantillon contient des cartes entre 8,7 et 15,2 wb ;
- l'interface annonce des notifications « temps réel », alors que `ventes_auto.py` interroge les notifications au rythme de sa boucle d'environ quatre minutes ;
- `analyse_marche.decide()` retourne `hold` pour le cas `watch-margin`, mais la commande `watchlist` cherche `recommendation IN ('watch','sell')` : la catégorie `watch` ne peut pas être produite par cette fonction.

**Impact :** l'utilisateur ne sait pas quelles règles déclenchent réellement une proposition, une surveillance ou une notification. Cela affaiblit la confiance dans le tableau de bord.

**Correction :** faire dériver le texte de l'interface de constantes/paramètres centralisés ou générer les libellés depuis l'API d'état. Décider clairement si le seuil de 100 wb existe ; s'il n'existe pas, supprimer les mentions. Clarifier la latence réelle des notifications. Faire correspondre les valeurs de `recommendation` à la commande `watchlist`.

**Priorité : P2.**

### AUD-19 — Les actualisations du panneau masquent les erreurs et peuvent se chevaucher

**Fichiers / zones :** `panneau.py`, lignes 992–1004 et 1216 ; `dashboard.html`, lignes 151–159.

**Constats confirmés :**
- `load()` du panneau avale les exceptions avec `catch(e){}` ;
- la page réinterroge `/api/state` toutes les cinq secondes sans verrou global `inFlight` ;
- l'ancienne donnée reste affichée si le chargement échoue, sans badge visible de fraîcheur ou d'erreur ;
- `dashboard.html` insère un script distant local `dashboard_data.js` sans `onerror` et sans état d'échec explicite ; l'élément `#cd` est présent dans le HTML mais n'est jamais renseigné dans le JavaScript visible.

**Impact :** une interface figée ou obsolète peut continuer à paraître à jour. Des requêtes concurrentes peuvent également arriver dans un ordre inattendu et afficher une réponse plus ancienne.

**Correction :** ajouter un verrou `inFlight`, une séquence de requête ou un `AbortController`, horodater la dernière mise à jour réussie, afficher un état « données périmées » après un seuil, exposer les erreurs non sensibles et prévoir un bouton de réessai. Pour `dashboard.html`, préférer `fetch()` + JSON à l'injection dynamique d'un script de données.

**Priorité : P2.**

### AUD-20 — Le tableau supérieur du panneau contient une cellule HTML supplémentaire

**Fichier / zone :** `panneau.py`, ligne 1040, fonction `topTable()`.

**Constat confirmé :** l'en-tête déclare cinq colonnes, mais la construction de chaque ligne ouvre un `<td>` supplémentaire juste avant la cellule du potentiel ou du nombre de ventes. La rangée comporte donc six cellules pour cinq en-têtes.

**Impact :** décalage d'alignement du tableau et rendu différent selon navigateur.

**Correction :** supprimer l'ouverture de cellule en trop et construire les lignes à partir d'une liste de colonnes, ou utiliser `document.createElement()`/`appendChild()`.

**Test :** un test DOM vérifie que chaque ligne a exactement le même nombre de cellules que l'en-tête.

**Priorité : P2.**

### AUD-21 — Le suivi des premières observations est réinitialisé à chaque scan

**Fichier / zone :** `analyse_marche.py`, lignes 44–60.

**Constat confirmé :** `upsert_auction()` utilise `INSERT OR REPLACE` et renseigne `first_seen=now_iso()` à chaque passage. La date de première observation est donc remplacée par la date de dernier scan.

**Impact :** les analyses de durée de présence, de nouveauté et de comportement des enchères ne peuvent pas s'appuyer correctement sur `first_seen`.

**Correction :** utiliser un `INSERT ... ON CONFLICT DO UPDATE` qui conserve `first_seen` et ne met à jour que `last_seen` et les champs qui ont réellement évolué.

**Priorité : P2.**

### AUD-22 — Les écritures SQLite sont trop fragmentées dans les scans

**Fichier / zone :** `analyse_marche.py`, lignes 50–72 et 75–88.

**Constat confirmé :** `upsert_auction()` et `settle_if_done()` exécutent chacun un `commit()` par enchère. Un scan de dizaines ou centaines d'annonces peut donc effectuer un grand nombre de commits.

**Impact :** coût I/O, ralentissement et davantage de points d'interruption au milieu d'un cycle.

**Correction :** utiliser une transaction par page ou par cycle, avec commits groupés et rollback en cas d'erreur. Conserver une taille de lot raisonnable pour éviter de garder la transaction ouverte trop longtemps.

**Priorité : P2.**

### AUD-23 — Les chemins de configuration, base et logs dépendent du répertoire courant

**Fichier / zone :** `wiki_api.py`, lignes 11–17, 30–46, 92–95 et 134–136 ; `refresh_cookie.py`, lignes 33–44.

**Constat confirmé :** `.env`, `bot.db`, `log.jsonl` sont des chemins relatifs. Plusieurs scripts utilisent également `blacklist.txt` et les fichiers de drapeau en relatif. Le panneau démarre certains processus avec `cwd=BASE`, mais les autres modes de lancement ne sont pas fournis.

**Impact :** un lancement depuis un autre répertoire peut créer une deuxième base, ne pas trouver `.env`, écrire les logs ailleurs ou ignorer la blacklist. Cela peut produire un état incohérent entre panneau et robots.

**Correction :** définir `BASE_DIR = Path(__file__).resolve().parent`, puis construire toutes les routes de fichiers à partir de cette racine, sauf les emplacements explicitement configurés. Écrire au démarrage le chemin absolu de la base et de la configuration dans un log non sensible.

**Priorité : P2.**

### AUD-24 — Le rafraîchissement du cookie n'est pas atomique

**Fichier / zone :** `refresh_cookie.py`, lignes 3–18 et 33–45.

**Constat confirmé :** le script copie le fichier SQLite de Firefox et ses fichiers `-wal`/`-shm` séparément vers un même nom temporaire, puis écrit directement le nouveau token dans `.env` avec `open(..., 'w')`.

**Risques :** une copie pendant que Firefox écrit peut être incohérente ; deux exécutions peuvent réutiliser le même fichier temporaire ; un arrêt pendant l'écriture `.env` peut laisser le fichier tronqué. Le token lui-même est correctement exclu des logs visibles, mais reste un secret sensible à protéger sur disque.

**Correction :** utiliser l'API SQLite Backup plutôt que copier les fichiers actifs, un dossier temporaire unique, écrire une version temporaire de `.env`, faire `flush`/`fsync`, puis `os.replace()` atomique ; préserver les permissions ACL et vérifier que le fichier final est relisible avant de considérer l'opération terminée.

**Priorité : P2.**

---

## P3 — Ergonomie et maintenabilité

### AUD-25 — L'interface a des incohérences de version et de sémantique

**Fichiers / zones :** `panneau.py`, ligne 1, lignes 967 et 1235 ; `dashboard.html`, ligne 2.

Le module annonce `WikiPanneau v12`, le bandeau embarqué affiche `v9` et le démarrage imprime `v13`. Le dashboard séparé porte le titre `WikiMasters — Dashboard`. Cela rend difficile de savoir quelle version est réellement lancée.

**Correction :** une seule constante `APP_VERSION`, utilisée par le serveur, la page HTML, le log de démarrage et l'endpoint de santé. Afficher aussi une version de schéma de base et une version de contrat API.

### AUD-26 — Améliorations d'accessibilité et d'affichage mobile

**Fichiers / zones :** `dashboard.html`, ligne 2 ; `panneau.py`, lignes 968–973 et règles CSS autour de 958.

- `dashboard.html` ne déclare pas de `meta viewport` ;
- les liens de navigation du panneau sont des éléments `<a>` sans `href`, pilotés uniquement par JavaScript ;
- sur petit écran, certains libellés de navigation sont masqués sans alternative textuelle visible ;
- les tableaux doivent être vérifiés en débordement horizontal.

**Correction :** ajouter `meta viewport`, utiliser des boutons ou liens sémantiquement corrects, `aria-label`, gestion clavier/focus, tableaux dans des conteneurs scrollables sur mobile, et tester les résolutions téléphone/tablette.

### AUD-27 — Le calcul de durée et plusieurs paramètres ne correspondent pas à la documentation

**Fichier / zone :** `ventes_auto.py`, lignes 1–8, 24–34 et 69–73.

Le module annonce une durée configurable et définit `DURATION_MIN=60`, mais `pick_duration()` renvoie 10 ou 30 minutes selon la liquidité. Les durées autorisées contiennent d'autres valeurs, mais la sélection de propositions n'utilise pas `DURATION_MIN` comme paramètre principal.

**Correction :** soit exposer une vraie configuration documentée, soit retirer les commentaires devenus faux. Afficher la durée choisie et la règle explicative dans chaque proposition.

### AUD-28 — La catégorie `watch` n'est jamais renvoyée par l'algorithme de décision

**Fichier / zone :** `analyse_marche.py`, lignes 182–194 et 300–304.

`decide()` retourne `hold` pour `watch-margin`, alors que la commande `watchlist` filtre `recommendation IN ('watch','sell')`. Le motif peut exister dans `reason`, mais la catégorie `watch` est inaccessible avec la fonction actuelle.

**Correction :** décider si `watch` doit être un statut distinct ou si la commande doit filtrer `reason='watch-margin'`. Ajouter un test unitaire couvrant chaque branche de décision.

---

### AUD-29 — Une réussite API générique peut masquer une vérification humaine encore active

**Fichier / zone :** `panneau.py`, lignes 528–553.

**Constat confirmé :** `_human_state()` considère comme récupération tout événement `post_done` dont le statut est 200, 201 ou 202. L'événement n'est pas associé au robot ou à l'action qui avait déclenché la vérification humaine.

**Impact :** une opération sans rapport (par exemple un transfert ou une autre vente réussie) peut faire disparaître le bandeau de vérification humaine alors que le robot Packs ou Ventes reste bloqué. Le panneau peut donc afficher un état rassurant qui ne correspond pas au robot concerné.

**Correction :** suivre les incidents par robot et par endpoint ; ne clore un incident que par un événement de reprise correspondant (captcha résolu, test de session réussi, nouveau cycle métier réussi) et afficher l'incident jusqu'à cette confirmation.

**Priorité : P2.**

### AUD-30 — Le PIN et les jetons de session ont des protections limitées

**Fichier / zone :** `panneau.py`, lignes 24, 732–733, 765–773 et 963–986.

**Constat confirmé :** le PIN retombe sur `1234` si `PANEL_PIN` n'est pas défini ; l'interface limite la saisie à quatre caractères ; le code ne montre ni limitation des tentatives, ni délai après échecs. Les jetons sont stockés dans un ensemble en mémoire et ne disposent pas d'une expiration visible ; le navigateur les conserve dans `sessionStorage`.

**Contexte :** le serveur écoute sur `127.0.0.1`, ce qui est une bonne réduction d'exposition. Ce contrôle ne suffit cependant pas si le panneau est ensuite rendu accessible à d'autres utilisateurs, ouvert par un navigateur compromis ou exposé via un proxy.

**Correction :** refuser le démarrage avec PIN par défaut, permettre un secret plus robuste, limiter les tentatives, expirer/révoquer les sessions, invalider les jetons au redémarrage et ne jamais exposer le panneau sur le réseau sans revoir son modèle d'authentification.

**Priorité : P2.**

### AUD-31 — L'échappement HTML du panneau ne protège pas les attributs et les URL

**Fichier / zone :** `panneau.py`, lignes 987 et 1132–1152.

**Constat confirmé :** la fonction `h()` échappe `<`, `>` et `&`, mais pas les guillemets. Des valeurs comme l'URL de l'image ou le lien Wikipédia sont interpolées dans des attributs HTML (`src`, `href`) par concaténation de chaînes. Le protocole des URL n'est pas vérifié dans ce code.

**Risque conditionnel :** si des métadonnées distantes contiennent des guillemets ou un protocole dangereux, elles pourraient sortir du contexte d'attribut prévu. La provenance et le niveau de contrôle de ces valeurs doivent être vérifiés.

**Correction :** construire les éléments DOM et définir `img.src`/`a.href` après validation ; autoriser uniquement `https:` pour les liens distants attendus ; si des chaînes HTML sont conservées, appliquer un encodage adapté au contexte d'attribut, pas seulement au texte.

**Tests :** métadonnées contenant guillemets, caractères spéciaux, URL `javascript:`, URL avec protocole inattendu et titre contenant du HTML. Aucun attribut ou nœud supplémentaire ne doit être créé.

**Priorité : P1 si les champs sont contrôlables à distance, sinon P2 de défense en profondeur.**

### AUD-32 — L'index de cartes du panneau peut être incomplet par rapport à la collection

**Fichier / zone :** `panneau.py`, lignes 199–222 ; échantillon `dashboard_data.js`.

**Constat confirmé dans le code :** `cards_index()` ne parcourt que huit pages et s'arrête dès qu'une page contient moins de 50 éléments. Les autres fonctions de collection parcourent jusqu'à quinze pages ; l'échantillon de données mentionne 599 cartes rafraîchies.

**Impact conditionnel :** si le endpoint renvoie environ 50 éléments par page, l'index d'images et de métadonnées peut plafonner autour de 400 éléments. Des cartes présentes dans les statistiques pourraient alors ne pas avoir d'image, de lien Wikipédia ou de fiche enrichie dans le panneau.

**Correction :** utiliser le même mécanisme de pagination complet que la collection, avec détection explicite de fin et de doublons ; ne remplacer le cache qu'après un chargement complet.

**Priorité : P2.**

## 4. Analyse fichier par fichier

### `dashboard.html`

**Rôle :** vue de supervision read-only alimentée par `dashboard_data.js`.

**Points positifs :** interface simple à charger, échappement de base des valeurs textuelles, états visuels pour les robots, séparation des sections importantes.

**À corriger :** libellés de seuils en contradiction avec les propositions réelles ; promesse « temps réel » incorrecte ; pas de viewport ; actualisation par injection d'un script plutôt que récupération JSON ; aucune gestion visuelle des erreurs/staleness ; élément `#cd` non alimenté ; largeur des tableaux à tester en mobile.

### `dashboard_data.js`

**Rôle :** snapshot de données consommé par le dashboard.

L'échantillon transmis est généré le **2 décembre 2026 à 19:01:31** ; il s'agit d'une photographie de données, pas d'une mesure en direct au moment de l'audit. Il indique entre autres un portefeuille estimé à 10 584 wb, 1 882 ventes en cache, 25 propositions en attente et trois robots visibles.

L'échantillon est utile pour confronter la description du dashboard à ses données : plusieurs propositions sont sous 100 wb alors que le texte présente un seuil de 100 wb. Il montre également le décalage entre un processus présent et un travail bloqué par une vérification humaine.

Le générateur du fichier n'a pas été fourni ; il faut donc auditer également sa logique, sa validation de schéma et sa gestion des données périmées lorsqu'il sera disponible.

### `panneau.py`

**Rôle :** serveur local, API d'état, interface interactive, actions sur les robots et les enchères.

**Points positifs :** serveur lié à `127.0.0.1`, routes d'état protégées par un jeton, validation/refus de propositions, interface divisée en onglets, cache de métadonnées et lecture centralisée de l'état.

**À corriger en priorité :** DELETE hors verrou global ; liste blanche de robots absente ; recherche PowerShell construite avec une entrée externe ; PIN par défaut `1234` sans limite d'essais visible ; jetons en mémoire sans expiration ; arrêt global non raccordé aux boucles transmises ; statut processus fondé sur la fraîcheur des logs ; oubli de `sniper` et `tresorie` dans le registre de santé ; rapprochement d'événements par titre ; mode express qui ne transmet pas `is_shiny` ; tableau `topTable()` avec cellule en trop ; erreurs réseau de rafraîchissement avalées sans indicateur.

Le serveur étant limité à la boucle locale, il ne faut pas le publier tel quel derrière un reverse proxy ou sur le réseau sans revoir authentification, sessions, CSRF, limites de requêtes et journalisation.

### `wiki_api.py`

**Rôle :** configuration centrale, session HTTP, verrous, base SQLite, estimation et agrégation du marché.

**Points positifs :** mode écriture désactivé par défaut ; garde central pour `api_post()` ; absence de rejeu automatique d'un POST dont le résultat est incertain ; requêtes SQLite majoritairement paramétrées ; WAL activé ; verrous mono-instance.

**À corriger :** toutes les méthodes d'écriture doivent être gardées au même endroit ; retries GET 429 bornés ; statuts HTTP POST traités précisément ; sources de ventes filtrées ; prix shiny séparés ; `market_state` périmé invalidé ; chemins de fichiers absolus ; contrat de retour API structuré. Le module importe `modele_prix2` avant le bloc `try` de `_pooling_estimate()` : si ce module est absent à l'exécution, l'erreur peut remonter avant le fallback. Ce module n'a pas été transmis.

### `analyse_marche.py`

**Rôle :** scan de marché, historique des enchères, collection, statistiques de rareté, recommandations.

**Points positifs :** collecte paginée, calculs de potentiel explicites, mises à jour de la collection, historique des valeurs et du marché.

**À corriger :** pagination partielle considérée comme complète ; première date d'observation réinitialisée ; commits par annonce ; valeurs de recommandation et commande `watchlist` incohérentes ; snapshots à ne générer que sur import complet ; vérifier que la pagination s'arrête sur une preuve de fin et non sur une erreur.

### `ventes_auto.py`

**Rôle :** scoring des cartes, file de propositions, listings, prix et notifications.

**Points positifs :** mode propositions par défaut (`AUTO_LISTE=0`), plafond de file, contrôle de slots, blacklist, détection des cartes possédées, prise en compte de la confiance.

**À corriger :** filtre de valeur minimale absent alors qu'annoncé par le dashboard ; prix shiny/non-shiny mélangés ; surveillance d'enchères trop agressive quand l'API ne répond pas clairement ; validation par préfixe non unique ; paramètres de durée/documentation divergents ; vérifier le traitement des POST incertains pour chaque action de listing et distinguer un refus certain d'un résultat inconnu.

### `packs_auto.py`

**Rôle :** ouverture périodique et vidage limité de packs.

**Points positifs :** détection explicite du besoin de vérification humaine ; limite `DRAIN_CAP`; délais entre ouvertures ; aucun contournement de captcha ; mode dry-run au démarrage.

**À corriger :** ne jamais rejouer une ouverture au résultat incertain ; remplacer la récursion de régénération par une attente bornée ; afficher un incident persistant lorsque l'état est ambigu.

### `sniper.py`

**Rôle :** repérage de cibles et, lorsque les drapeaux sont actifs, envoi d'une mise.

**Points positifs :** seuil de confiance, marge de prix, plafond de mise, une tentative par enchère, relecture de l'enchère avant l'envoi.

**À corriger :** désactivation par défaut ; réserve protégée ; enregistrement d'état après contrôle et selon le résultat ; vérification serveur fail-closed ; surveillance de la balance ; séparation entre simulation et tentative réelle.

### `tresorie.py` et `transferts.py`

**Rôle :** maintien d'une réserve de wikibidous et transfert de cartes/monnaie vers un compte cible.

**Points positifs :** transfert manuel simulé sans `--go`, destinataire recherché parmi les amis acceptés, création de payload structurée, réserve configurable.

**À corriger :** opt-in spécifique pour le drainage automatique ; contrôle des échanges en attente ; limite par période ; état durable des opérations ; réconciliation des réponses incertaines ; ne pas dépendre exclusivement du solde courant si le serveur ne réserve pas les montants dès la création de l'offre.

### `historique_prix.py` et `sales_from_history.py`

**Rôle :** récupération de moyennes par période et branchement de l'historique dans le système de prix.

**Point positif :** la sonde est reprenable et évite de resonder une carte pendant sept jours.

**À corriger :** conserver les agrégats dans leur propre table ; ne pas les convertir en ventes individuelles ; enregistrer la source et la fenêtre de chaque donnée ; contrôler les périodes qui se recouvrent.

### `entrainer_modele.py`

**Rôle :** apprentissage d'un modèle hédonique sur les prix et les attributs des cartes.

**À corriger :** séparer train/test dans le temps, calibrer les intervalles, documenter les variables et leur disponibilité, mesurer l'erreur par rareté, exclure les agrégats assimilés à des ventes, ajouter une fonction `main()` et éviter l'exécution au simple import.

### `flip_scan.py`

**Rôle :** détection en lecture seule d'opportunités de flip et de cibles proches de la fin d'enchère.

**Point positif :** le fichier précise clairement qu'il n'achète rien automatiquement. Il doit rester un module d'analyse/observation tant que l'estimation et les protections du sniper ne sont pas validées.

### `refresh_cookie.py`

**Rôle :** récupération d'un cookie d'authentification dans le profil Firefox et mise à jour de `.env`.

**À corriger :** sauvegarde SQLite cohérente, fichier temporaire unique, écriture atomique du `.env`, permissions adaptées et vérification après remplacement. Ne jamais intégrer la valeur du token dans des logs ou un rapport.

---

## 5. Recommandations d'architecture cible

### 5.1 Une seule frontière d'écriture

Tous les appels distants qui modifient le compte doivent passer par un service unique, par exemple `write_gateway` :

- vérifie le verrou général et le verrou fonctionnel ;
- vérifie le type d'action autorisé ;
- valide les identifiants, montants, limites et réserves ;
- attribue un identifiant de tentative ;
- journalise avant et après l'appel ;
- gère les états `not_sent`, `sent_unknown`, `confirmed`, `rejected` ;
- ne rejoue jamais automatiquement une opération `sent_unknown`.

Il ne doit exister aucun `requests.post()`, `requests.delete()` ou autre appel d'écriture à côté de cette frontière.

### 5.2 Séparer les données événementielles des agrégats

Modèle de données conseillé :

- `sales_transactions` : une ligne par vente réelle confirmée ;
- `market_price_buckets` : agrégats hebdomadaires/mensuels ;
- `auction_observations` : observations d'annonces ;
- `estimates` : estimation, source, version du modèle, confiance, date ;
- `robot_heartbeats` : PID, état, dernière activité, dernière erreur ;
- `write_attempts` : journal d'actions, idempotence et rapprochement.

Les champs d'une table ne doivent jamais avoir deux significations différentes selon la source.

### 5.3 Un registre de robots unique

Chaque robot doit être décrit une fois : nom logique, script, commande, mode (continu/planifié), stratégie d'arrêt, log, heartbeat, capacité d'écriture et paramètres fonctionnels. Le panneau, le lanceur et la santé doivent utiliser ce registre commun.

### 5.4 État métier plutôt que couleur simplifiée

Ne pas réduire l'état d'un robot à « vert/rouge ». Exemples :

- `RUNNING_OK` : processus actif et dernier cycle réussi ;
- `RUNNING_WAITING` : processus actif en attente normale ;
- `BLOCKED_HUMAN` : vérification humaine requise ;
- `DEGRADED` : processus actif avec erreur récente ;
- `STOPPED` : processus arrêté ;
- `STALE` : heartbeat absent ;
- `UNKNOWN` : impossible de vérifier.

### 5.5 Une API d'état versionnée pour les interfaces

Fournir au dashboard une réponse JSON plutôt qu'un fichier JavaScript exécutable. Ajouter : `schema_version`, `generated_at`, `last_success_at`, `data_age_seconds`, `errors[]`, `robots[]`, `portfolio`, `proposals`, `listings`, `notifications` et `write_mode`.

---

## 6. Feuille de route recommandée

### Lot 0 — Mettre le système en sécurité

- garder les écritures désactivées tant que les P0 ne sont pas corrigés ;
- protéger DELETE par le verrou global ;
- supprimer le rejeu d'une ouverture de pack au résultat incertain ;
- désactiver le sniper par défaut ;
- ajouter un opt-in séparé aux transferts automatiques ;
- établir une liste blanche des scripts robot.

**Livrable :** un mode dry-run fiable et impossible à contourner depuis le panneau.

### Lot 1 — Fiabiliser les données de prix

- séparer vente réelle et historique agrégé ;
- corriger tous les calculs qui consomment `sales_cache` ;
- séparer normal et shiny ;
- invalider les états de marché périmés ;
- protéger les snapshots contre les imports partiels ;
- réconcilier les listings à partir d'identifiants stables.

**Livrable :** chaque estimation affiche une provenance, un volume réel, une date et une confiance justifiable.

### Lot 2 — Fiabiliser l'exploitation des robots

- registre unique des robots ;
- heartbeat et PID réels ;
- arrêt gracieux commun ;
- logs structurés et rotation maîtrisée ;
- contrôle des états inconnus et des erreurs persistantes.

**Livrable :** le panneau sait distinguer un processus vivant d'un robot réellement opérationnel.

### Lot 3 — Unifier l'interface

- désigner une interface officielle ;
- centraliser la génération d'état ;
- supprimer les seuils/labels contradictoires ;
- afficher les données périmées et les erreurs ;
- corriger la table HTML et l'accessibilité mobile ;
- utiliser une API JSON avec schéma versionné.

**Livrable :** une interface cohérente qui ne donne pas une fausse impression de temps réel ou de santé.

### Lot 4 — Valider le modèle et optimiser

- jeu de test temporel ;
- comparaison aux baselines ;
- calibration de confiance ;
- métriques par rareté/shiny ;
- réduction des commits SQLite et optimisation des scans ;
- revue des index et du plan de requêtes sur une copie de la base.

**Livrable :** une estimation objectivement évaluée avant d'être utilisée dans une action automatique.

---

## 7. Plan de tests d'acceptation

L'IA développeuse doit exécuter ces tests sur une copie du projet et une base de test, sans compte réel ni action distante réelle.

### Sécurité et écritures

- [ ] `WIKI_DRY_RUN=1` bloque POST, DELETE, PUT et PATCH.
- [ ] `WIKI_ALLOW_WRITES=0` bloque toutes les écritures même si un drapeau robot est activé.
- [ ] Le panneau ne peut pas contourner le verrou d'écriture via une route secondaire.
- [ ] Le sniper est inactif par défaut.
- [ ] Le drainage de trésorerie est inactif par défaut et nécessite son propre opt-in.
- [ ] Une action inconnue, un chemin hors projet ou un nom robot non autorisé est rejeté.
- [ ] Les opérations au résultat incertain ne sont jamais rejouées.
- [ ] Une mise ne peut pas réduire la réserve de monnaie configurée.

### Données et estimations

- [ ] Une moyenne hebdomadaire ne compte jamais comme une vente individuelle.
- [ ] Les ventes réelles et les agrégats sont visibles comme deux sources distinctes.
- [ ] Les données de prix shiny ne sont pas mélangées aux données normales.
- [ ] Un état de marché dépassant son TTL ne peut pas autoriser une action.
- [ ] Une importation de collection partielle ne produit pas de snapshot.
- [ ] Une enchère incertaine n'est pas archivée comme terminée.
- [ ] Une vente est rapprochée par identifiant stable, jamais uniquement par titre.

### Robots et exploitation

- [ ] Chaque robot de la liste a un PID, un heartbeat et un état métier.
- [ ] `sniper` et `tresorie` apparaissent dans la santé si lancés.
- [ ] Une erreur de log ne suffit pas à déclarer un processus vivant ou mort.
- [ ] L'arrêt global arrête chaque boucle proprement.
- [ ] Un redémarrage ne crée pas une deuxième instance.
- [ ] Une erreur 429 répétée n'entraîne pas de récursion infinie.

### Interface

- [ ] Une requête d'actualisation échouée donne un message visible et un âge de données.
- [ ] Les requêtes d'état ne se chevauchent pas.
- [ ] Les libellés et les seuils sont issus des mêmes paramètres que les robots.
- [ ] Chaque ligne du tableau a le même nombre de cellules que l'en-tête.
- [ ] Toutes les actions affichent un résultat explicite ou une erreur exploitable.
- [ ] L'interface reste utilisable au clavier et sur mobile.

### Modèle

- [ ] Le modèle est évalué sur un jeu temporel non vu à l'entraînement.
- [ ] Les métriques sont calculées par rareté et variante shiny.
- [ ] La confiance est calibrée et cohérente avec l'erreur observée.
- [ ] Un modèle non validé ne peut pas autoriser une action automatique.

---

## 8. Consignes directes à l'IA développeuse

Le texte ci-dessous peut être utilisé comme instruction de travail. Il ne l'autorise pas à activer les écritures réelles.

> Tu dois corriger le projet WikiMasters à partir du rapport d'audit fourni. Traite les anomalies dans l'ordre P0, P1, P2, puis P3. Ne fais aucune action sur le compte distant et ne bascule jamais `WIKI_DRY_RUN` ou `WIKI_ALLOW_WRITES` pour tester. Travaille sur une copie du projet et de la base de données.
>
> Avant chaque lot, fais une sauvegarde et présente les fichiers concernés. Mets en place des tests automatisés qui prouvent le comportement attendu. Ne remplace pas un état incertain par une supposition : les opérations ayant pu être envoyées doivent être rapprochées par lecture, jamais rejouées automatiquement.
>
> Centralise les écritures API et rends impossible tout POST/DELETE/PUT/PATCH en mode lecture. Désactive par défaut le sniper et les transferts automatiques, avec des opt-ins indépendants. Corrige les sources de prix pour séparer ventes réelles et agrégats, isole les variantes shiny, invalide les marchés périmés et empêche les snapshots partiels.
>
> Unifie le registre des robots, la surveillance par heartbeat/PID et le mécanisme d'arrêt gracieux. Sécurise les commandes du panneau par une liste blanche exacte. Unifie les données du dashboard via une API JSON versionnée et corrige les incohérences entre textes, seuils et logique métier.
>
> Pour chaque anomalie, fournis : cause, fichiers et lignes touchés, solution retenue, migration éventuelle, tests ajoutés, résultats des tests et risques résiduels. Ne déclare pas une correction terminée sans test reproductible. À la fin de chaque lot, fournis un diff et un compte-rendu. Toute activation d'écriture réelle doit rester en attente d'une validation humaine séparée.

---

## 9. Limites et éléments qui permettraient un audit de deuxième niveau

Le rapport couvre largement la logique visible dans les 15 fichiers. Il ne prétend pas certifier :

- le rendu visuel exact (aucune capture n'a été fournie) ;
- la qualité réelle des couleurs, espacements, typographies ou adaptations mobiles ;
- la disponibilité actuelle des endpoints et leurs contrats exacts ;
- la justesse des valeurs de la base ;
- la configuration effectivement chargée depuis `.env` ;
- la robustesse du lanceur Windows et des scripts `.bat` ;
- le comportement du modèle `modele_prix2.py` absent ;
- la sécurité du compte ou du site distant au-delà des contrôles locaux examinés.

Pour un audit de deuxième niveau, les pièces les plus utiles seraient, dans cet ordre :
1. `demarre_tout.bat` et `redemarre_tout.bat` ;
2. `modele_prix2.py` et le générateur du dashboard ;
3. un schéma de base ou une copie anonymisée de `bot.db` ;
4. des logs complets expurgés des données personnelles et secrets ;
5. une vérification en navigateur si elle devient possible.

**Conclusion finale :** WikiMasters dispose d'une base fonctionnelle, mais doit d'abord renforcer ses garanties d'écriture, la provenance des données et la supervision des robots. La priorité n'est pas d'ajouter davantage de fonctionnalités : c'est de rendre chaque état fiable, chaque action contrôlée et chaque estimation explicable. Une fois ces fondations corrigées, les améliorations de design et les fonctions supplémentaires auront beaucoup plus de valeur.

---

## Annexe — Inventaire rapide des dépendances non auditées

| Élément appelé ou attendu | État dans les fichiers reçus | Conséquence |
|---|---|---|
| `modele_prix2.py` | Non transmis ; importé par `wiki_api.py` | Vérifier sa présence et sa logique avant de valider la cascade d'estimation |
| `demarre_tout.bat` | Non transmis ; lancé par le panneau | Impossible de vérifier démarrage, arrêt, PID et gestion des erreurs du lanceur |
| `redemarre_tout.bat` | Non transmis ; lancé par le panneau | Impossible de confirmer le redémarrage complet |
| Générateur de `dashboard_data.js` | Non transmis | Impossible de vérifier la fraîcheur, le calcul et la validation du snapshot |
| `.env` | Non transmis (à juste titre pour les secrets) | Les valeurs réellement actives des drapeaux ne sont pas connues |
| `bot.db` | Non transmis | Les calculs peuvent être analysés, pas les valeurs réelles ni les migrations déjà appliquées |
| Logs complets | Non transmis | Les événements fournis dans le snapshot ne sont qu'un échantillon |

