# Reproduction de la vérification visuelle — sandbox sans sudo

Objectif : relancer le dashboard `panneau.py` (WikiPanneau v13, HTTP stdlib sur 127.0.0.1:8765, auth PIN)
dans une sandbox Debian 13 sans droits root, l'inspecter avec un vrai navigateur headless (desktop + mobile),
sans jamais écrire sur le compte ni modifier le dépôt.

## 0. Sécurité avant tout

1. Copier le dépôt, ne jamais toucher l'original : `cp -r <repo> /tmp/wm-audit && cd /tmp/wm-audit`.
2. Créer `/tmp/wm-audit/.env` :
   ```
   PANEL_PIN=1234
   WIKI_DRY_RUN=1
   WIKI_ALLOW_WRITES=0
   ```
   (double verrou lu par `wiki_api.py` : aucune écriture DB possible même en cas de clic.)
3. Dans le navigateur, intercepter toutes les requêtes et **avorter** POST/PUT/PATCH/DELETE sauf `/api/login` :
   ```python
   BLOCK = {"POST", "PUT", "PATCH", "DELETE"}
   def route(route, request):
       if request.method in BLOCK and not request.url.endswith("/api/login"):
           route.abort()
       else:
           route.continue_()
   page.route("**/*", route)
   ```
4. Ne jamais cliquer sur un bouton d'action (Accepter, Express, Non, Annuler, ▶⏹↻). Navigation et lecture seulement.

## 1. Navigateur headless sans sudo (le gros du travail)

### 1.1 Playwright
```bash
pip install --user playwright pillow
python3 -m playwright install chromium
```

### 1.2 Libs système manquantes
Chromium meurt faute de `.so` et sudo est absent. Télécharger les `.deb` sans les installer :
```bash
mkdir -p /tmp/apt /tmp/lists /tmp/debs /tmp/libs
cat > /tmp/apt/sources.list <<'EOF'
deb http://deb.debian.org/debian trixie main
deb http://deb.debian.org/debian-security trixie-security main
EOF
apt-get -o Dir::Etc::sourcelist=/tmp/apt/sources.list \
        -o Dir::State::lists=/tmp/lists download -o=dir::cache=/tmp/debs <PAQUET>
dpkg -x /tmp/debs/<fichier>.deb /tmp/libs/
```
Paquets chromium sous trixie (⚠ variants `t64` obligatoires, noms renommés) :
`libglib2.0-0t64, libnss3, libnspr4, libatk1.0-0t64, libatk-bridge2.0-0t64, libcups2t64, libdrm2,
libxkbcommon0, libxcomposite1, libxdamage1, libxfixes3, libxrandr2, libgbm1, libasound2t64,
libelf1t64, libatspi2.0-0t64, libxi6, libxcb-render0, libxcb-shm0, libpango-1.0-0, libcairo2`.
Boucle : lancer → lire `ldd chrome-headless-shell | grep "not found"` → télécharger le paquet → recommencer.

### 1.3 Polices (piège n° 1)
Sans polices : tout le texte en tofu (carrés), captures inexploitables.
```bash
apt-get -o Dir::Etc::sourcelist=/tmp/apt/sources.list \
        -o Dir::State::lists=/tmp/lists download -o=dir::cache=/tmp/debs \
        fonts-dejavu-core fonts-liberation
dpkg -x /tmp/debs/fonts-*.deb /tmp/libs/   # → /tmp/libs/usr/share/fonts
```
⚠ `FONTCONFIG_FILE`/`FONTCONFIG_PATH` ne servent à **rien** : chromium embarque son fontconfig.
La seule solution qui marche : user namespace + mount :
```bash
cat > /tmp/run_in_ns.sh <<'EOF'
#!/bin/bash
unshare --user --map-root-user --mount bash -c '
  mount -t tmpfs tmpfs /usr/share
  mkdir -p /usr/share/fonts
  mount --bind /tmp/libs/usr/share/fonts /usr/share/fonts
  unset FONTCONFIG_FILE FONTCONFIG_PATH
  export LD_LIBRARY_PATH=/tmp/libs/usr/lib/x86_64-linux-gnu:/tmp/libs/lib/x86_64-linux-gnu
  exec "$@"' bash "$@"
EOF
chmod +x /tmp/run_in_ns.sh
```
Tout (serveur ET script d'audit) se lance via `/tmp/run_in_ns.sh`.

### 1.4 Piège n° 2 : data URLs
`page.goto("data:text/html,...#fff")` → page **vide** : le `#` hex est pris pour un fragment.
Remplacer par `page.set_content(html)`.

### 1.5 Ne jamais faire confiance à un PNG
Vérifier chaque capture (outil d'analyse d'image : texte lisible, contenu attendu) et contre-vérifier
par comptage de pixels PIL (ex. présence de la couleur d'accent `#31c46f`).

## 2. Lancer le serveur sous test
```bash
cd /tmp/wm-audit
/tmp/run_in_ns.sh python3 panneau.py &
ss -tlnp | grep 8765    # doit montrer 127.0.0.1:8765, jamais 0.0.0.0 (panneau.py:1342)
```
État complet reconstruit en arrière-plan toutes les 15–20 s ; données servies depuis ce cache.

## 3. Données de test
- **Base vide** : copie fraîche sans `bot.db` → teste les états vides.
- **Données réalistes** : seed dans `bot.db` (schéma `docs/schema_bot_db.sql`) : 9 cartes,
  `collection_value_history` sur 30 jours, 11 propositions (5 pending, 2 accepted, 2 sold, 1 refusee, 1 expiree), 2 listings actifs,
  24 lignes `sales_cache`, `price_history` en buckets **jour** (c'est ce qui révèle le bug
  d'agrégation hebdo de la fiche), `ventes_site`, `flux_wb`, `log.jsonl` (~10 types d'événements),
  fichiers `.log` robots avec mtimes frais.

## 4. Script d'audit visuel (par phase A|B et PIN en argv)
Pour 6 onglets (port, val, acc, ventes, logs, sante) × 2 viewports :
- **Desktop** 1440×900 ; **Mobile** 390×844 avec `is_mobile=True, has_touch=True`, UA iPhone.
- Par onglet, collecter :
  - DOM : `h2`, sections, tableaux (en-têtes + lignes), boutons (texte/disabled/visible),
    canvas (dimensions), états vides, bannières, `scrollWidth > innerWidth` (débordement) ;
  - console : `page.on("console")` filtré type `error` ;
  - réseau : `page.on("response")` status ≥ 400 + log des mutations bloquées ;
  - styles calculés : body bg/font, nav width, padding main, tailles h2/h3, couleur d'accent.
- Captures nommées `X_<viewport>_<onglet>.png` + résultats dans `X_results.json`.
- Critère : **0 erreur console, 0 échec HTTP, 0 mutation non bloquée** sur les 24 combinaisons.

## 5. Tests visuels d'incidents
1. **PIN erroné** → capture du message d'échec.
2. **Serveur coupé** → tuer le processus, recharger → mode dégradé / message affiché.
3. **Bannière captcha** : injecter dans `log.jsonl` un événement `human_verification_required`
   **sans** reprise, attendre la reconstruction (≤ 20 s) → bannière cause + action + effacement auto
   + 2 boutons (ne pas cliquer). Cas inverse (reprise présente) → pas de bannière.
4. **Sparkline au resize** : afficher un graphe, `page.set_viewport_size(...)`, capturer → canvas figé
   (seule écoute `resize` en `panneau.py:1312` ; `drawSpark`/`spark` en `1100-1126`).
5. **Écran blanc d'état de repli** : injecter côté client `{"auth": true, "balance": null, "generated_at": null}`
   (repli après 20 s, `panneau.py:429`) → `TypeError ... reading 'length'` en `panneau.py:1147`
   (`S.pending.length`) → blanc permanent sans message.
6. **Dashboard legacy** : `python3 -c "import dashboard; dashboard.generer()"`, ouvrir `dashboard.html`
   en `file://` → vérifier KPIs, couleurs/légende, 0 erreur JS, débordement horizontal à 390 px.
7. **Fiche carte** : ouvrir depuis un tableau, onglet Marché → comparer compteurs affichés aux
   données seedées (bug « Ventes 0 » avec ventes réelles, buckets `weekly` vs `day`, `panneau.py:1238-1242`).

## 6. Récap des pièges rencontrés
| Symptôme | Fix |
|---|---|
| Chromium ne démarre pas (libs absentes, pas de sudo) | `apt-get download` + `dpkg -x` + `LD_LIBRARY_PATH` |
| Paquets introuvables | variants `t64` de trixie |
| Texte en tofu | namespace + bind-mount polices (`run_in_ns.sh`), pas les env vars fontconfig |
| Page data: vide | `set_content()` au lieu de `goto("data:...")` |
| Capture trompeuse | vérif image + comptage pixels PIL |
| Écriture accidentelle | route() navigateur + `.env` dry-run + zéro clic |

Nettoyage : tuer le serveur en fin de session (scan `/proc/*/cmdline` pour `panneau.py`,
en évitant de matcher son propre shell), vérifier `git status` propre sur le dépôt original.
