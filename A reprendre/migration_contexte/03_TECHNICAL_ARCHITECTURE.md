# 03_TECHNICAL_ARCHITECTURE — Architecture et code (fusion des 4 jeux)

## Environnements

| Élément | Détail |
|---|---|
| Dépôt | `C:\Users\utilisateur\wikimasters-bot` — GitHub `Backlight4252/Wikimaster-hack` (dépôt privé [D97106]) |
| Venv | `venv` Python 3.13 ; Python système `Python313` pour pythonw/.bat |
| Sandbox IA | Linux, bacs `/tmp/ptN`, monkeypatch, assertions PASS/FAIL — utilisé pour tout test avant livraison |
| Runtime produit | PC utilisateur Windows ; logs `[préfixe] message` en UTC (+1 h vs France, cosmétique non corrigé) |
| Fichiers protégés | `bot.db`, `.env` (secrets : `WIKI_AUTH_TOKEN`, `PANEL_PIN`, opt-ins) — jamais copiés/lus/exportés |
| Artefacts locaux | `cache_wiki.json`, `sales_cache.db`, `tools/prices.db`, `archive/`, `audit/` (fichiers non suivis par git, jamais poussés) [D97106 VÉRIFIÉ par `git status --short`] |

## Branches et déploiements (union)

| Branche | Tête connue | Rôle | Sessions |
|---|---|---|---|
| `main` | `9c74107` | production (utilisateur) | toutes |
| `vibe/import-scripts-f63679` | `3c60099` | robots autonomes (prix/trésorerie/blacklist) | [D97106] |
| `vibe/ui-harmonisation-caf032` | `fd0f48a` | UI + sécurité, PR#2 draft | [S01bis] |
| `vibe/trading-sombre-ui-35140e` | `bf4d465` puis `64c94e3` | UI « trading sombre » v14, PR#3 draft | [S01-(1)] |
| (historique) `feat/v3.0-fusion` / PR#1 | v3.0→fusion | session initiale | [S01] |

⚠ Conflit entre jeux : le SHA `9c74107` apparaît [MIG] comme tête de `main` à l'audit visuel et [S01bis] comme résultat de la fusion PR#2 dans le dépôt partagé ; [D97106] ne mentionne pas `main` (base de travail = branche f63679). Hypothèse d'ordre : MIG précède S01bis, ou la fusion S01bis a été poussée sur main avant MIG — tranché par les dates de session [S01bis avant MIG] : le `main @ 9c74107` de MIG ne peut être l'issue de S01bis ; deux pushes distincts ont pu produire le même short-SHA par coïncidence impossible — plus probablement [MIG] cite le main AVANT fusion et le SHA est celui d'un commit intermédiaire. Statut : NON TRANCHÉ, à revérifier (`git log main`).

## Modules principaux (tailles selon l'état mesuré — ⚠ voir conflits 00_INDEX)

| Module | Tailles relevées | Contenu clé |
|---|---|---|
| `wiki_api.py` | 585 [S01bis] / 636 [D97106] / ~640 [S01-(1)] lignes | client API unique, `connect_db()`, `recharge_env()`, `wiki_get()` avec retry/backoff, `image_url()`, `_write_guard()` |
| `panneau.py` | 1346 [S01bis] / 1351 [S01] / ~1340 [MIG] / 1362 [S01-(1)] lignes | UI WikiPanneau v13→v14, routes `/api/*`, `_human_state`, snapshot cache |
| `dashboard.py` | 650 lignes, 18 fonctions [S01bis VÉRIFIÉ grep] | dashboard console legacy (tokens `__main__` guard, `twrap()`, barres %) |
| `ventes_auto.py` | 370 lignes [S01-(1) VÉRIFIÉ grep] | robot ventes + trésorerie drain |
| `sniper_automatique.py` | 380 lignes [D97106] | sniper V2 enchères, 3 fréquences |
| `prix_auto.py` | 340 lignes [D97106 VÉRIFIÉ grep] | pricing k-NN géométrique, 3 périodes |
| `analyse_marche.py` | ~300 lignes | scans 6 pages, 108 URLs/6 min |
| `lanceur_robots.py` | 250 lignes | watchdog + watchdog watchdog + refresh 90 min + `SetThreadExecutionState` |
| `demarre_tout.py` | — | chaîne de démarrage 6 h (l'utilisateur relance matin/soir) |

### wiki_api.py (union des détails)

- `_write_guard` intercepte chaque `requests.*` : si méthode ≠ GET et hôte ≠ `wikimasters.com` → `SystemExit("ÉCRITURE BLOQUÉE")`. `BASE`/`API` pointent vers `wikimasters.com` ; en sandbox, override `_API_BASE` vers un faux serveur. [D97106, testé en sandbox]
- `recharge_env()` (fix 2025-12-04 `3c60099`) : recharge `.env` à CHAQUE appel de `wiki_get()` (avant : lu une fois au démarrage, un 401 live bloquait jusqu'au redémarrage manuel). Format `.env` strict `CLÉ=valeur` sans espace ni guillemets (casse du fichier d'origine). [D97106]
- `connect_db()` : reconnexion SQLite automatique si fermée ; un retour sur la main se rebranche automatiquement sur sa propre base (`connect_db()` au début de chaque fonction DB) — le fix « 5 bases de données » [S01]. [S01 VÉRIFIÉ sandbox]

### Pricing — estimate_card (union [D97106]/[S01-(1)])

- k-NN géométrique avec ponderation distance : `1/(1+distance)` ; échelle bornée `[0.8, 1.2]` ; `percentile 25` comme plancher central (⚠ libellé réel dans le code = `percentile 25`, pas « p25 des prix de depart » — compteurs annoncés faux en [D97106]).
- **ASK_DISCOUNT** : ⚠ Conflit entre jeux : 0.5 [S01-(1), anomalie A-10] vs 0.85 [D97106, fix `f93bea8` : réglé entre 0.75 et 0.85, documenté `0.85`]. Préférence [D97106] (fix plus récent) : 0.85 ; l'anomalie A-10 reflète l'état antérieur. [les deux conservés]
- **RARITY_FLOOR** `{C:5, PC:10, R:20, SR:30, UR:50, L:200}` wb — ajoute le rang Legendary manquant. [D97106, `3c60099`]
- **Rareté codée** : parsing `rarity_code()` en défaut silencieux (« Rare » par défaut) → fix `3c60099` : exceptions levées, un défaut silencieux ne peut plus polluer les prix. [D97106]
- **Cascade estimate_card → toutes les sorties** (`analyser_vente`, `estimate_pack`, `top_marche`, manuelles du panneau) : le bug Porsche 959 (prix légitime écrasé par le plancher de rareté) venait de sorties qui recalculaient séparément. Fix = cascade `3c60099`. [D97106]

### Ventes auto / trésorerie / sniper (union [D97106]/[S01-(1)])

- `ventes_auto.py` = listing auto + **drain trésorerie** : cible 100 wb, `TREASURY_AUTO` opt-in, cycle 90 s ±20 s [D97106 `f8cfb24`] (⚠ [S01-(1)] observait 10→4 min ; dérive due au `sleep(600)` de listing entre chaque cycle — les deux observations sont cohérentes, le drain lui-même = 90 s).
- Drain **sans anti-doublon** (`cee917b`, volontaire à la demande : « tous les wb au-dessus de 100 doivent être envoyés, pas grave les doublons ») : chaque cycle peut créer un échange `Wikimaster727272` → excédent ; **l'excédent n'arrive réellement que si l'utilisateur accepte l'échange**. ⚠ Conflit entre jeux : [S01-(1)] rapportait un anti-doublon « fonctionnel » dans son registre ; [D97106] le supprime à la demande. Ordre [S01-(1)] < [D97106] : anti-doublon ajouté puis retiré ; état final = sans anti-doublon.
- **Déduction wb à la création** (fix `cee917b`) : le solde était décrémenté à l'ACCEPTATION par le site ; le robot revendait des cartes déjà en échange. Fix : prix déduits à la création de l'échange → un même lot ne peut plus être revendu. [D97106]
- Sniper V2 : 3 fréquences (`SCANNER` 60 s / `EXPRESS` 15 s / `PRECISION` 5 s) ; garde-fous : PAS d'enchère si carte non consultée, estimation = prix plancher, budget max config, opt-in `SNIPER_BID_OK` ; 3h33-4h08 : scan 60×3 pages, 0 candidat à seuil ≥60 %. Mode VEILLE log-only tant que l'opt-in n'est pas posé. [D97106 + S01bis]
- `analyse_marche.py` : 6 pages scan ; 108 URLs sur 6 min = **normal** (comportement sain, pas un bug). [D97106 VÉRIFIÉ]
- Packs anti-rejeu : vérification d'achats existants avant achat de pack. [S01]

### panneau.py (union [S01]/[S01bis]/[S01-(1)])

- WikiPanneau v5 → v13 → v14 ; PAGE reconstruite par **f-string** (`page = f"""..."""`), routes ajoutées au dictionnaire `ROUTES` ; module importé par les autres (nommage stable requis).
- PIN protège `/api/*` ; sauf `/api/state` et `/api/snapshot` (consultables, utiles pour l'observabilité).
- **Snapshot cache** : recompute toutes les 15-20 s (sûr) ; ⚠ [S01-(1)] relevait « >20 s » comme son seuil de surveillance d'anomalie. Détail : le snapshot inclut solde, valeur collection, gain réalisé.
- Routes majeures : `/api/state`, `/api/snapshot`, `/api/acheter_pack`, `/api/liste_manuelle`, `/api/prix_cartes`, `/api/mes_ventes`, `/api/ventes_terminees`, `/api/historique_ventes`, `/api/modifier_prix`, `/api/prix_ok`, `/api/annuler_vente`, `/api/relancer_vente`, `/api/statistiques`, `/api/journal`, `/api/encheres_suggestions`, `/api/encheres_accepter`, `/api/top_offres`, `/api/refresh_cookie` (+ alternatives), `/api/admin/*`.
- **reconcile** : ⚠ Conflit entre jeux : 2 absences (ACTIVE/OVERDUE) [S01bis] vs 3 absences (ACTIVE/OVERDUE/FINISHED) [S01-(1)]. Les deux formulations conservées ; le `case 'FINISHED'` supplémentaire est la version la plus complète ([S01-(1)] postérieur).
- `_human_state` : des lignes machine (« message d'aide ») subsistaient en v13 → harmonisées par la passe 3 [S01bis] puis en v14 : `--acc:#ffb02e`, police **Bahnschrift** (UI) / **Cascadia Mono** (mono), en-têtes v14 déplacés de `--bg-soft` vers `--acc`, bandeau haut supprimé, 4 tuiles centrales (Solde réel / Gain réalisé / Valeur collection / Ventes du jour), bloc Liste auto avec « condition rareté : filter manuel actif ».
- v14 « trading sombre » (branche `vibe/trading-sombre-ui-35140e`) : palette C 75 % (#141821/#0f1218), accents ambre #ffb02e / orange #ff8c42, tokens CSS `--acc`/`--ok`/`--warn`/`--err`/`--bd`/`--bg`, ombres internes inset, tabs bordure-droite, transitions 0.2 s ease, boutons bordure 1px fond transparent, `:hover` border-color, `:disabled` opacité 0.5, cohérence cross-panel (tous modules même thème), scrollbars webkit custom ; template calculé en f-string : `{` et `}` littéraux échappés `{{`/`}}` (erreurs A-01 `KeyError: 'acc'`, A-02 `IndexError`, A-03 couleur non substituée — corrigés).
- `refresh_cookie.py` + API `/api/refresh_cookie` : écrit le cookie dans `cookies_wiki.txt` via **écriture Backup atomique** (tmp → os.replace) ; chargeur = lecture stricte `cookies_wiki.txt` (jamais de fallback implicite vers un autre fichier). [D97106]

### dashboard.py, lanceur, transferts (union)

- `dashboard.py` : garde `if __name__ == "__main__":` pour l'import par les tests ; `twrap()` wrapper texte ; barres de progression avec pourcentages. [S01bis]
- **Lanceur `lanceur_robots.py`** : l'utilisateur lançait à la main (adoption) → intégré ; panneau démarre **en premier** (double-clic .bat) ; **watchdog** redémarre les robots morts ; **watchdog du watchdog** ; refresh cookies toutes les **90 min** ; `SetThreadExecutionState` anti-veille pendant l'exécution (hors exécution : INCERTAIN) ; chaîne de démarrage 6 h exécutée matin et soir ; 7 processus `pythonw` (2 sniper + analyse + panneau + dashboard + lanceur + ventes) gérés par redémarrage .bat ; vérification : `Get-Process pythonw | measure` → 7 attendus. [S01bis + D97106]
- **Transferts** : 3 formats supportés : `--fichier` (liste d'IDs), `--liste` (IDs en ligne de commande), `--go` (tous les wb > 100 vers `Wikimaster727272`). [S01 VÉRIFIÉ]
- `erreurs.log` (unifié [S01]) vs logs séparés par module (constat [S01-(1)] : `ventes_auto.log`, `sniper_automatique.log`, `analyse_marche.log`, `panneau.log`, `lanceur_robots.log` — `erreurs.log` ne se remplit plus). ⚠ Conflit de nommage entre jeux ; les deux mécanismes ont pu coexister. Statut : NON TRANCHÉ.

### Base de données (union)

- SQLite `bot.db` ; liste de tables documentée : `cartes`, `ventes`, `packs_achetes`, `enchere_statistiques` (⚠ les jeux divergent sur la liste complète — chacun conservé : [S01] liste 7 tables dont `echange_stats` ; [S01-(1)] liste `produits`, `transactions`, `auctions_seen`, `price_history` ; [D97106] utilise `app_kv`, `flux_wb`, `price_history`, `sales_cache`).
- **`docs/schema_bot_db.sql` : ⚠ Conflit entre jeux** — présenté comme VÉRIFIÉ conforme [S01bis] vs FAUX selon PRAGMA en direct [S01-(1)] (13 tables réelles : items, production_queue, price_obs, sales, listings, trades, auctions_seen, flux_wb, app_kv, price_history, sales_cache, blacklist, drops_pending, 14 ou 16 colonnes selon les jeux). Ne jamais se fier au doc sans PRAGMA.
- `app_kv` : stockage clé/valeur des marqueurs et états (ECONOMY_STATE, counters).
- `flux_wb` : journal des mouvements wb ; `price_history` : buckets **day** (AVERAGE_price) ; `sales_cache` : cache des ventes avec colonne `source` (pour distinguer les sources de prix). [D97106]
- Table `blacklist` [D97106 `00baf59` : colonnes `motif`, `horodatage`].
- `auctions_seen` : 14 colonnes [D97106 PRAGMA] vs 16 [S01-(1)] — ⚛ conflit conservé.

### Faits API (union, verbatim)

- **409 Conflict sur les cartes = l'ID est un ID d'ITEM, pas de carte** ; un ID de carte ≠ ID d'item → utiliser l'ID de l'item possédé. [D97106]
- Bid : `{"amount": N}` → 200 avec l'enchère enregistrée. [D97106 VÉRIFIÉ en production]
- `/mine` : `sellingCount` = nb d'items en vente ; items possédés inclusivement en statut `in_market`. [D97106]
- POST trades → 201, réponse = objet trade ; statuts observés `settled`, `settled_sold` (échec silencieux = statut non géré, à ajouter). [D97106]
- Notifications : `created_at` en **UTC ISO**. [D97106]
- Endpoints utilisés : `/user/mine`, `/market`, `/market/sales`, `/auctions`, `/notifications`, `/trades`, `/wishlist`, `/user/profile`, `/stats`, `/auth/login`, `/auth/refresh`, `/auth/me` (schéma auth : expiration ~1 h, format JWT — 401 = cookie/token expiré). [union S01/D97106/S01-(1)]

### Tests et qualité (union)

- `test_unit.py` 34 tests [S01] → **64 tests** [S01bis VÉRIFIÉ], puis **59 tests tous verts** [D97106] (⚠ divergence : suites différentes par branche — f63679 a retiré des tests UI ; à relire par branche).
- Aucune CI : tout passe par tests en sandbox IA + vérification en production par l'utilisateur. [S01bis]
- Conventions : français partout ; docstrings courtes ; logs `[préfixe] message` ; opt-ins en variables `.env` en majuscules.

### Déploiement (résumé opérationnel — détail dans 02)

- Modèle : zip `codeload` de la branche → sauvegardes `.bak_<tag>` → copie des fichiers modifiés uniquement → `py_compile` → `redemarre_tout.bat` (sans panneau) → compteurs de marqueurs vérifiés. Rollback = bloc séparé étiqueté. [S01bis/S01-(1)/D97106]

### Limites connues (union, INCERTAIN/INCONNU — à ne pas présenter comme des faits)

- Contenu exact de `/tmp/ptN` [MIG], panneau.py lignes 120-140 [MIG], détails `admin/seed_repartition.py` et `seed_questions.py` [MIG], contenu exact des règles de sécurité du prompt v3.0 (inconnu, référencé seulement) [MIG].
- `polices/` non versionné [D97106] ; git ignorait possiblement des fichiers runtime [D97106 VÉRIFIÉ].
- Session id 8ec38807-614b-4cc1-aedf-e9e59ff98432 [MIG] ; date de début v3.0 [S01] : 24/12/2025 ; sessions de travail réparties sur 24/12/2025 → 03/12/2026 (→ 04/12/2026 pour [D97106], dates IA sans certificat horaire).
