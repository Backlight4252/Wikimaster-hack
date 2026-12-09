# Cartographie du système WikiMasters — 6 décembre 2026

Carte complète du bot : modules, API du site, base de données, lancement, sécurité,
architecture du site réel. Sources : lecture directe du code (20 `.py`),
`docs/schema_bot_db.sql`, `demarre_tout.py`, HAR du 2 déc, bundle JS du site.

## 1. Vue d'ensemble

```text
Firefox (cookie de session)
   │  refresh_cookie.py (toutes les 45 min)
   ▼
.env (WIKI_AUTH_TOKEN)
   │
   ▼
wiki_api.py ─── couche partagée : sessions, rechargement token, DRY_RUN,
   │             api_get/api_post, connect_db (SQLite WAL)
   ▼
www.wiki-masters.com  ◄──── 6 robots en continu (cf. §2)
   │
   ▼
bot.db (SQLite, 43 Mo, 18 tables) ◄──── aussi lues par panneau/dashboard
   │
   ▼
panneau.py (interface web locale, PIN) + dashboard.py (legacy)
```

## 2. Modules

### Robots continus (lancés par demarre_tout.py, redémarrage auto)

| Module | Rôle | Endpoints appelés |
|---|---|---|
| `analyse_marche.py` | Scraping marché + collection : état du marché, enchères vues, historique de valeur, pages vues | marketplace, my-collection, wikibidous |
| `ventes_auto.py` | Surveille mes ventes, propose/liste les cartes au bon moment (DRY_RUN : propositions seulement) | marketplace(+mine), my-collection, wikibidous, notifications |
| `packs_auto.py` | Ouvre les boosters toutes les 10 min ± 90 s (anti double-dépense) | packs/open, wikibidous |
| `sniper.py` | Achète des cartes sous-évaluées aux enchères ; DORMANT si solde < SNIPER_SOLDE_MIN (100 wb) | marketplace, wikibidous |
| `tresorie.py` | Garde ≤ 100 wb sur le compte, transfère le surplus (DÉSACTIVÉ par défaut) | trades |
| `panneau.py` | Serveur web local (127.0.0.1) + UI : validation des propositions, actions manuelles, PIN | 14 endpoints (cf. §3) |

### Chaîne périodique (séquentielle, relancée par le lanceur)

| Module | Rôle | Écrit dans |
|---|---|---|
| `refresh_cookie.py` | Copie le cookie Firefox → `.env` (toutes les 45 min) | .env |
| `historique_prix.py` | Phase A : price-history par carte (lecture seule, reprenable) | price_history, price_probe |
| `sales_from_history.py` | Phase B : price_history → sales_cache (moyennes hebdo, marquées) | sales_cache |
| `entrainer_modele.py` | Phase C : modèle hédonique, validation temporelle 80/20 | hedonic_model |
| `flip_scan.py` | Phase E : détecteur de flips (lecture seule, n'achète rien) | — |
| `analyse_horaire.py` | Histogramme des heures de vente + prix moyen | — |

### Outils et stoppers

`backtest_prix.py` (backtest walk-forward des modèles), `modele_prix2.py` (pooling bayésien, en parallèle de la cascade `estimate_card`), `transferts.py` (transferts manuels via trades), `arrete_tout.py` / `arrete_dashboard.py` / `arrete_tout.bat` / `dashboard.bat` / `panneau.bat` / `redemarre_tout.bat`, plus les outils de diagnostic dans `outils/`.

### Legacy

`dashboard.py` (HTML v3, rafraîchi toutes les 5 s) — remplacé par `panneau.py`, conservé.

## 3. API wiki-masters.com (base : https://www.wiki-masters.com)

| Endpoint | Usage (nb d'appels dans le code) | Modules |
|---|---|---|
| `/api/marketplace` (+ `/mine`, `/cards/{id}`, `/{id}`) | 25 | analyse_marche, ventes_auto, sniper, historique_prix, panneau |
| `/api/wikibidous` (solde wb) | 6 | tous les robots, panneau |
| `/api/my-collection` | 7 | analyse_marche, ventes_auto, transferts, panneau |
| `/api/action` | 8 | panneau (bid/achat/listing) |
| `/api/trades` (POST) | 3 | tresorie, transferts |
| `/api/validate`, `/api/reorder`, `/api/state`, `/api/card/{id}` | routes locales du serveur HTTP du panneau (pas le site) | panneau |
| `/api/packs/open` | 2 | packs_auto, panneau |
| `/api/notifications` | 2 | ventes_auto, panneau |
| `/api/login`, `/api/friends` | 3 | panneau |
| `fr.wikipedia.org/api/rest_v` (API Wikipédia externe, résumé fiche carte) | 1 | panneau (JS) |

Écriture côté site = POST, soumise au triple verrou (cf. §5).

## 4. Base de données `bot.db` (SQLite WAL, 19 tables)

| Table | Contenu | Écrivain(s) |
|---|---|---|
| `market_state`, `market_state_history` | état + historique du marché | wiki_api, analyse_marche |
| `auctions_seen` | enchères déjà vues | analyse_marche |
| `collection_analytics`, `collection_value_history` | valeur de la collection | analyse_marche, panneau |
| `pageviews_history` | trafic du site | analyse_marche |
| `price_history`, `price_probe` | historique de prix par carte | historique_prix |
| `sales_cache` | ventes réelles (moyennes hebdo marquées) | sales_from_history, wiki_api |
| `hedonic_model` | modèle de prix entraîné | entrainer_modele |
| `estimates` | estimations par carte | (lecture cascade wiki_api) |
| `proposals`, `listings`, `rarity_fails` | ventes proposées/listées, échecs de rareté | ventes_auto, panneau |
| `sniper_plan`, `sniper_seen` | plans et vues du sniper | sniper |
| `flux_wb`, `ventes_site` | notifications wb + ventes site (UI) | panneau |
| `listings` (panneau) | listings validés via UI | panneau |

⚠ Corrigé le 6 déc : `docs/schema_bot_db.sql` est maintenant complet — la 6ᵉ table
manquante au comptage initial (`app_kv`, vide) a été ajoutée avec les 5 autres.

## 5. Lancement et surveillance (`demarre_tout.py`)

1. Verrou OS (`msvcrt`) + `lanceur.lock`/`demarre.lock` → un seul lanceur possible
2. Chaîne initiale : refresh_cookie → historique_prix → sales_from_history → entrainer_modele → flip_scan → analyse_horaire
3. Lancement des 6 robots (pythonw, un `.log` chacun)
4. Surveillance : relance si crash (MAX_CRASH = 3), « relance lente » si module trop lent, refresh cookie toutes les 45 min
5. PC maintenu éveillé (`SetThreadExecutionState`), arrêt : `arrete_tout.py`

## 6. Sécurité (3 niveaux)

1. `WIKI_DRY_RUN=1` (défaut) : aucun POST, les ventes sont seulement proposées
2. `WIKI_ALLOW_WRITES=1` + `WIKI_DRY_RUN=0` : double opt-in pour tout POST
3. `PANEL_PIN` sur le panneau : aucune écriture sans double confirmation UI
   (seule exception listée : blocage POST/PUT/PATCH/DELETE sauf `/api/login` côté audit)

## 7. Le site réel (vérifié en direct le 6 déc — session du bot + bundle JS + HAR)

```text
www.wiki-masters.com  = Next.js (turbopack), 4 pages publiques : /, /login, /signup, /verify-email
        │               tout le reste de l'app est derrière le login (client-side)
        ▼
Supabase (cyrxjeppjqsxxjayfrur.supabase.co)
   auth : cookie sb-…-auth-token (celui que refresh_cookie.py copie ; le token extrait vit 40-60 min, mesuré le 07/12)
   REST : /rest/v1/rpc/get_my_profile
        │
        ▼
/api/* — backend métier ; robots.txt : tout autorisé sauf /api/
```

### API vérifiée en direct (session du bot, GET lecture seule)

| Endpoint | Réponse (clés JSON) | Utilisé par le bot |
|---|---|---|
| `GET /api/wikibidous` | solde wb | tous les robots |
| `GET /api/my-collection` | collection, total, rarityCounts, tagOptions, pendingTradeCardIds | analyse_marche, ventes_auto, transferts |
| `GET /api/marketplace?page&limit&sort` | auctions, page, limit, hasMore | analyse_marche, sniper, ventes_auto |
| `GET /api/marketplace/{id}` | **auction, bids** (l'historique des enchères est inclus) | historique_prix, panneau |
| `GET /api/marketplace/mine` | sellingCount, **maxConcurrentAuctions** | ventes_auto |
| `GET /api/notifications` | notifications | ventes_auto, panneau |
| `GET /api/friends` | friendships, counts | transferts, panneau |
| `GET /api/trades` | trades | tresorie, transferts |

### Écriture (POST) — côté bot et côté site

| Endpoint | Source | Rôle |
|---|---|---|
| `POST /api/action` | code du bot (8 usages) | bid/achat/listing du bot |
| `POST /api/marketplace/{id}/bid` | HAR du 2 déc | enchère du site web |
| `POST /api/packs/open` | code | ouverture de booster |
| `POST /api/validate`, `/api/reorder`, `/api/login` | code | panneau |
| `POST /api/push/web-subscription`, `/api/auth/post-confirmation` | JS du site | push, post-inscription |

### Endpoints référencés mais introuvables en GET (404 le 6 déc)

`/api/marketplace/{id}/bids` (l'historique est inclus dans `/api/marketplace/{id}`),
`/api/broadcast` (probablement POST/websocket, vu 2× dans le JS).
Correction du 6 déc : `/api/state` et `/api/card/{id}` ne sont **pas** des
endpoints du site — ce sont les routes locales du serveur HTTP du panneau ;
le 404 venait du test effectué à tort contre le site. `rest_v` est l'API
Wikipédia externe appelée par le JS du dashboard.

## 8. Points d'attention en cours

- ✅ Corrigé le 6 déc (effectif au prochain redémarrage des process) : `database is locked`
  en série (800+ occurrences). Causes : `connect_db()` rejouait 6 CREATE + 1 UPDATE de scan
  à **chaque** connexion (chaque process devenait écrivain) et `reconcile_listings` gardait
  des écritures non commitées pendant ses appels HTTP. Fixs : migrations une fois par process,
  commit immédiat après chaque écriture. Test réel : 2ᵉ connexion 0,011 s (contre 32,8 s
  d'attente de verrou avant fix).
- ✅ Corrigé : horodatage des logs modules à l'heure locale (`log()` affichait l'heure UTC, −1 h en hiver)
- ✅ Corrigé : `docs/schema_bot_db.sql` complété avec les 6 tables manquantes
- Reste à qualifier un jour : `/api/marketplace/{id}/bids` et `/api/broadcast` (POST/websocket probable)
