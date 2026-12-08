# Wikimaster-hack

Bot personnel d'arbitrage pour le jeu [Wiki Masters](https://www.wiki-masters.com) :
estimation automatique du prix des cartes, surveillance du marché, ouverture de
boosters, mise en vente **en mode propositions** (rien n'est listé sans validation
manuelle), détecteur de flips/snipes et dashboard local.

## Fonctionnement général

1. `analyse_marche.py` scanne le marché en continu (6 pages + enchères bientôt
   terminées), détecte les ventes réelles et les stocke dans `sales_cache`, puis
   met à jour l'état du marché (`market_state`) et les analytics de la collection.
2. `wiki_api.py` estime chaque carte par cascade : ventes réelles de la carte
   (médiane pondérée, demi-vie 14 j, IQR) → état du marché × 0.5 → modèle
   hédonique entraîné → plancher par rareté.
3. `ventes_auto.py` score les cartes candidates (conf ≥ 0.4, **sans seuil de
   prix** : score = estimation × liquidité × (1 − potentiel de croissance), file
   plafonnée à 20, durées courtes 10/30 min) et crée des **propositions** en
   base. Rien n'est POSTé sans commande manuelle :
   - `python ventes_auto.py liste` — file d'attente
   - `python ventes_auto.py ok <prefixe>` — liste réellement la carte
   - `python ventes_auto.py non <prefixe>` — refuse
4. `flip_scan.py` détecte les enchères nettement sous-estimées (anti-bait :
   les marchés trop fins sont filtrés) et les candidats snipe.
5. `packs_auto.py` ouvre les boosters disponibles, gère la régénération et
   s'arrête proprement si le site demande une vérification humaine.
6. `dashboard.py` génère une page HTML locale (JSONP, ~5 s de rafraîchissement)
   avec KPIs, snipes en direct, propositions, notifications et graphiques —
   aperçu sans serveur, dans le même langage visuel que le panneau.
7. `panneau.py` — **WikiPanneau** : serveur web local (127.0.0.1:8765, stdlib
   uniquement ; `PANEL_PORT` pour un autre port) qui sert l'interface du dossier
   `static/` (index.html + style.css + app.js), relookée « salle des ventes » :
   encre nocturne, or d'enchère, serif catalogue.
   - Portefeuille : double solde (wb réels / estimation), delta depuis la
     dernière visite, courbe d'évolution 30 jours, top 5 valeurs / croissance /
     essoufflées.
   - À valider : chaque proposition en carte (✓ accepter = l'algo vend au
     meilleur moment · ⚡ express 10 min · ✗ refus définitif = blacklist ID).
   - Logs traduits en français avec bascule brut, santé des robots par pastilles,
     actions système (stopper/relancer les robots, ouvrir un paquet, annuler une
     enchère) avec double confirmation, bannière rouge cliquable si vérification
     humaine requise.
   - **Fiche carte** : clique sur n'importe quel titre de carte — image, lien
     Wikipédia, estimation, potentiel, historique de prix (graphique) et
     dernières ventes réelles.
   - Accès protégé par PIN (`PANEL_PIN` dans `.env`, 1234 par défaut).

## Lancement (Windows 11, PowerShell 7)

- `.\demarre_tout.bat` — lance les robots en arrière-plan (pythonw), la chaîne
  de maintenance (cookie, historique prix, entraînement, flip scan) et un
  verrou anti-double-lancement. Arrêt propre via `stop.txt`.
- `.\redemarre_tout.bat` — redémarre tout (attente 70 s).
- `.\arrete_tout.bat` — tout couper.
- `.\dashboard.bat` / `.\dashboard_stop.bat` — dashboard local.
- Panneau : `python panneau.py` puis http://127.0.0.1:8765 (PIN dans `.env`).
- Vérification de santé (lecture seule, GET uniquement) :
  `python verifie_site.py` (complet : site, session, endpoints, panneau,
  dashboard, bot.db, chaînes), `python verifie_site.py rapide` (2 GET),
  `python verifie_site.py boucle 10` (surveillance continue). Code retour
  0 = sain, 1 = problème. Chaque anomalie arrive traduite dans l'onglet Logs
  du panneau. Après toute modification de la stack, mettre à jour
  `verifie_site.py` : voir la compétence `.vibe/skills/verif-stack/`.

Chaîne de maintenance : `refresh_cookie.py` (recrée le token depuis les cookies
Firefox), `historique_prix.py` + `sales_from_history.py` (enrichit le cache de
ventes), `entrainer_modele.py` (régression ridge pur Python), `flip_scan.py`,
`analyse_horaire.py` (histogramme des ventes par heure → heures chaudes).

## Sécurité

- **Double verrou d'écriture** : aucun POST n'est envoyé sans
  `WIKI_DRY_RUN=0` **et** `WIKI_ALLOW_WRITES=1` dans `.env`.
- Un POST dont le résultat est incertain n'est **jamais rejoué**.
- `human_verification_required` → arrêt propre + vérification manuelle dans
  Firefox. **Aucun contournement de captcha.**
- **Blacklist durable** : un refus dans le panneau inscrit la carte dans la
  table `blacklist` de `bot.db` (source de vérité) **et** dans
  `blacklist.txt` (ID + titre). Le fichier seul ne suffit jamais : suite à
  la vente de Nintendo 64 (07/12/2026), toute édition manuelle du fichier ne
  désactive plus la protection.
- **Stats « depuis toujours »** : `python stats_ever.py` — cartes tirées,
  vendues, gain net (wb confirmés serveur), patrimoine, rythme par jour et
  comparaison avec une utilisation sans bot. Snapshot quotidien dans la table
  `stats_ever` (chaîne 6 h) et section « Depuis toujours » du dashboard.
- Aucun token/cookie n'est commité : `.env`, `bot.db` et les logs sont ignorés
  par `.gitignore`. Le schéma de la base est documenté dans
  [`docs/schema_bot_db.sql`](docs/schema_bot_db.sql).
- `blacklist.txt` : cartes jamais vendues (par ID ou par titre).

## Prérequis

- Python 3.13 + `requests`
- `.env` à la racine : `WIKI_AUTH_TOKEN=...`, `WIKI_DRY_RUN=1`, `WIKI_ALLOW_WRITES=0`
- Firefox (profil utilisé pour le rafraîchissement du cookie de session)

## Statut

Projet en cours de développement — voir les issues et les PR pour l'état
détaillé (mode propositions actif, sniper V2 en préparation).
