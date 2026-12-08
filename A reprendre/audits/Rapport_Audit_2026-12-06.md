# Audit complet des dashboards — 6 décembre 2026

Audit statique complet de `panneau.py` (WikiPanneau v13/v14, 1 353 lignes) et
`dashboard.py` (v3, 381 lignes), suivi d'une refonte visuelle totale décidée
avec l'utilisateur. Sauvegarde avant modifications : `archive/2026-12-06/`.

Décisions de cadrage (validées par l'utilisateur) :

- Périmètre : les deux dashboards.
- Priorités : design visuel + ergonomie/UX + infos/fonctions + code/performance.
- Architecture : au choix de l'agent → **fichiers séparés** (`static/`).
- Direction visuelle : **refonte totale**.
- Mobile : usage rare — garantir simplement l'absence de casse.

---

## 1. Points forts vérifiés (à préserver)

- **Cache d'état à deux étages** : snapshot servi immédiatement, reconstruit en
  arrière-plan (20 s) + fil d'arrière-plan (15 s) — le panneau reste réactif
  même quand le site ralentit.
- **Sécurité solide** : token 12 h, lockout PIN (5 essais / 30 s), liste
  blanche de robots, double verrou d'écriture côté `.env`, double confirmation
  UI (`arm()`), échappement HTML systématique (`h()`), `safeUrl()`.
- **Fraîcheur affichée** (`state_age_seconds`, données « périmées » marquées),
  bandeau captcha auto-effaçable, restauration du log ouvert entre rendus.
- `prefers-reduced-motion` respecté, `:focus-visible` stylé, images en
  `loading="lazy"`, favicon et titre dynamique (compteur « à valider »).
- Fiche carte instantanée (préchauffage de l'index) + résumé Wikipédia live.

## 2. Problèmes majeurs (corrigés par la refonte)

| # | Problème | Cause | Impact | Solution appliquée |
|---|---|---|---|---|
| 1 | **Trois flux de données calculés mais jamais affichés** : `notifs` (notifications du site), `opps` (candidats snipe / opportunités de flip), `decisions` (refus/expire/erreur) | `_build_state()` les produit, l'UI ne les rend nulle part | Le sniper et les ventes hors bot sont invisibles alors que les données existent | Section « Opportunités » (Portefeuille), flux « Notifications du site » et « Décisions récentes » (Ventes) |
| 2 | **Enter ne valide pas le PIN** | `<input>` hors `<form>`, aucun handler `keydown` | Login à la souris obligatoire | Formulaire avec soumission Entrée |
| 3 | **« ✗ Non » = blacklist définitive sans confirmation** | `arm()` non appliqué au refus | Un clic malheureux blacklist la carte à jamais (retour arrière = édition manuelle de `blacklist.txt`) | Double confirmation sur le refus + message explicite |
| 4 | **Re-rendu innerHTML complet toutes les 5 s** | `render()` reconstruit tout l'onglet | Perte de sélection/survol, scintillement, coût CPU | Rendu conditionnel : skip si l'état sérialisé est identique |
| 5 | **`alert()` bloquant partout** (erreurs d'action, résultats, fiche) | — | Casse le flux, masque le contexte | Système de toasts (`role="status"`) |
| 6 | **Accessibilité** : tabs sans `aria-current`, fiche sans `role="dialog"` ni Escape ni focus trap, `th` sans `scope`, zones qui changent sans `aria-live` | — | Navigation clavier et lecteurs d'écran dégradés | Tabs ARIA, dialog natif + Escape + piège de focus, `scope`, live regions |
| 7 | **Tableaux non scrollables sur écran étroit** | pas d'équivalent `.twrap` (présent dans dashboard.py mais pas panneau.py) | overflow horizontal mesuré en 390×844 dans les audits précédents | Conteneurs scrollables + colonnes priorisées |

## 3. Problèmes secondaires

- **Pas de compte à rebours d'enchères** côté Ventes (fin = `listed_at` +
  `duration_min`, calculable côté client ; `next_free_epoch` l'est déjà pour la
  file). Ajouté.
- Le `state` embarque la carte complète `imgs` (toutes les cartes → URL) à
  chaque réponse : acceptable en local, conservé mais compacté (URLs dedup).
- Aucun cache des assets (no-store) : sans objet en mono-fichier, repris en
  cache court une fois les fichiers séparés.
- Densité Portefeuille : les explications longues vivaient dans les `<h3>`
  (`hint`) → déplacées dans des attributs `title` + ligne d'aide dédiée.
- Sparkline canvas : hover souris seulement, pas de tactile ; conservé tel quel
  (usage desktop).
- **Maintenance** : 470 lignes de HTML/CSS/JS dans une chaîne Python brute,
  échappements mélangés (`\u00e9` vs accents littéraux) → `static/`.
- `PORT` codé en dur : ajout de `PANEL_PORT` (env) pour lancer une instance de
  test sans toucher à l'instance en cours.

## 4. dashboard.py (v3)

- **Doublon fonctionnel** du panneau (robots, props, snipes, top, valhist) mais
  valeur propre : aperçu **sans serveur** (génère `dashboard.html` + JSONP).
- Calcul lourd : `estimate_card` par enchère active toutes les 5 s (CPU), JSONP
  recréé toutes les 5 s. Conservé (lecture seule, usage court).
- UI datée : emojis en titres, tables non responsives, états vides inégaux.
- Traitement : même langage visuel que le panneau, garde son modèle « fichier
  généré », headers sans emoji, états vides harmonisés.

## 5. Refonte visuelle — contrat de design

**Sujet** : salle des ventes nocturne d'un collectionneur de cartes
Wikipédia — registre d'enchéreur × encyclopédie.

- **Palette** (fonds encres bleu-vert, pas de noir pur ni de verre dépoli) :
  `--bg #10161b`, surfaces `#172026`/`#1d272e`, texte `#e9edeb`,
  secondaire `#9fb2ac`, **or enchère** `#e6b551` (estimations, valeurs),
  **bleu lien Wikipédia** `#7fb3ff` (actions, liens, focus), gains `#57d38e`,
  pertes/urgent `#ef6a6a`. Raretés du jeu conservées (sémantique existante).
- **Typographie** : titres et grands chiffres en **serif** (Georgia — ADN
  Wikipédia / catalogue de vente) ; données en Cascadia Mono (tabular) ;
  interface en Segoe UI. Zéro webfont (fonctionne hors ligne).
- **Structure** : nav latérale conservée (pattern adapté à 6 domaines) ;
  hero portefeuille en « plaque de catalogue » à double filet ; tableaux en
  registre (filets fins, chiffres alignés à droite) ; cartes de proposition en
  « tickets d'enchère ».
- **Préceptes** : or = estimation/argent ; bleu = action ; rouge = urgent
  uniquement ; une seule animation orchestrée (compte à rebours d'enchères) ;
  pas de gradients décoratifs ni d'ombres lourdes.

Vérification anti-générique : pas de violet, pas de « near-black + accent
acide » (encre bleu-vert + or chaud), pas de kit SaaS (plaques/registres/
tickets), hero = chiffre du portefeuille en serif sans gradient, aucun emoji
en titre, typographie non par défaut.

## 6. Bug découvert au fil de l'audit (corrigé)

**`cards_index` ne cachait plus rien dès que la collection dépasse 750 cartes.**
La pagination ne parcourait que 15 pages × 50 = 750 cartes ; à 1 548 cartes, la
preuve de fin (page courte ou `hasMore=False`) n'était jamais atteinte, donc le
cache n'était **jamais écrit** et chaque ouverture de fiche refaisait ~15 appels
API à la collection (40 s mesurés, 90 s pour une pagination complète) — et le
thread `_precharge` martelait le site toutes les 10 min pour rien. Corrigé :
plafond porté à 80 pages (4 000 cartes), mesuré après correction : 90 s au
premier build puis **0,007 s** depuis le cache.

## 7. Vérification en navigateur (Playwright, lecture seule)

Instance de test sur `PANEL_PORT=8799` (nouvelle variable d'env), écritures
POST/PUT/PATCH/DELETE bloquées sauf `/api/login`, aucun bouton confirmé.

- **Login** : formulaire + touche Entrée ✓ (bug n° 2 corrigé).
- **6 onglets** rendus à 1440×900 et 390×844 : 0 erreur console, 0 erreur de
  page, 0 débordement horizontal ; badges et titre dynamiques ✓.
- **Sparkline** dessinée (pixels non vides ✓).
- **Fiche carte** : dialog natif centré, fermeture par Escape ✓ (bug n° 6).
- **Refus « ✗ Non »** : premier clic arme le bouton (« Confirmer ? ») et
  **aucun POST n'est envoyé** ✓ (bug n° 3 corrigé).
- **Mobile 390 px** : monogramme « W » dans la nav réduite, aucun chevauchement
  (corrigé : le logo débordait et masquait le titre d'onglet).
- **dashboard.py v4** : généré puis ouvert en `file://` — 4 KPI, 5 robots,
  table de propositions, 0 erreur console, 0 débordement (1440 et 390 px).

Captures : `captures_2026-12-06/` (ce dossier) — portefeuille, à valider,
ventes, fiche, login, mobile 390 px, dashboard v4.

## 8. Mise en service

- Le panneau **en cours d'exécution** (port 8765) garde l'ancienne interface
  chargée en mémoire : rien ne change tant qu'il n'est pas redémarré.
- Pour basculer sur la refonte : arrêter le panneau (fermer sa fenêtre ou
  `taskkill /PID <pid du port 8765>`) puis relancer `python panneau.py`
  (ou via `demarre_tout.bat`). L'interface est relue depuis `static/` à chaque
  requête : les futures retouches visuelles seront visibles en rafraîchissant,
  sans redémarrer.
- Instance de test possible à tout moment sans toucher à la prod :
  `PANEL_PORT=8799 python panneau.py`.
- Sauvegarde de l'ancien code : `archive/2026-12-06/panneau.py` et
  `archive/2026-12-06/dashboard.py`.
