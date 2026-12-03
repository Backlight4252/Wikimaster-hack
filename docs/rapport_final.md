# Rapport final — Correction, sécurisation et fiabilisation de WikiMasters

Branche : `vibe/import-scripts-f63679` (PR draft #1) — commit `77edb15`.
Sauvegarde de l'état d'origine : copie indépendante conservée hors dépôt
(`/workspace/work/sauvegarde_originale`), base SQLite et `.env` jamais touchés.

## 1. État initial (bilan)

34 fichiers Python (~4 600 lignes), 5 robots en boucle (analyse_marche, packs_auto,
ventes_auto, sniper, tresorie), 1 panneau web intégré (panneau.py, port 8765),
1 dashboard généré (dashboard.py → dashboard.html), SQLite (bot.db, WAL).
L'audit indépendant listait 14 anomalies ; la branche contenait déjà des correctifs
post-audit (cache dashboard, database-locked, archivage enchères) : chaque anomalie
a donc été **revérifiée dans le code courant** avant correction.

## 2. Anomalies confirmées et corrigées, par phase

### Phase 1 — P0 sécurité (toutes confirmées)

| Anomalie | Cause | Correction |
|---|---|---|
| AUD-01 DELETE hors verrou | `session.delete()` direct dans le panneau | `api_delete()` unique, même `_write_guard` que POST, ident validé `[A-Za-z0-9_-]{1,80}` |
| AUD-02 rejeu pack incertain | `while True` autour du POST | `open_packs()` retourne `uncertain`, `drain_packs()` s'arrête, **jamais rejoué** |
| AUD-03 sniper actif par défaut | `SNIPER_BID_OK` inexistant | opt-in dédié, défaut `0` ; le verrou global seul ne suffit jamais |
| AUD-04 sniper : réserve ignorée, cible marquée vue trop tôt | INSERT avant le POST | `mise_max(solde)` = min(plafond, solde − réserve) ; marquage **après** résultat |
| AUD-06 injection PowerShell | nom de robot externe → `powershell -match` | liste blanche `ROBOTS_AUTORISES` avant toute commande |
| AUD-12 trésorerie sans opt-in | envoi auto dès ALLOW_WRITES | `TREASURY_AUTO=0` par défaut + trades en attente vérifiés **fail-closed** |
| AUD-14 429 récursif | `api_get` récursion infinie | boucle bornée (3 essais, attente ≤ 900 s, abandon loggé) |
| PIN 1234 silencieux | défaut documenté nulle part | avertissement affiché à la connexion |

### Phase 2 — P1 fiabilité (toutes confirmées)

- AUD-05/11 : ventes réelles vs agrégats hebdo (`source='price_history'`) séparés
  partout (estimate_card, compute_market_state, modele_prix2, entrainer_modele,
  ventes_auto) ; agrégats = source distincte `history_weekly`, confiance plafonnée 0.3.
- Shiny/normal : filtre `is_shiny=?` exact, repli explicite shiny→normal.
- AUD-10 : `stop.txt` lu par les 5 boucles (arrêt propre < 60 s).
- AUD-08 : `fetch_collection` retourne une **preuve de complétude** ; import partiel
  → aucun snapshot, aucune réécriture d'analytique.
- AUD-09 : archivage d'enchère seulement après **2 absences consécutives confirmées**,
  compteur réarmé si le serveur répond « active ».
- AUD-07 (partiel) : sniper réserve + trésorerie plafond renforcés (voir 4).

### Phase 3 bis — P2 restants de l'audit ( seconde passe)

Tous les points P2/P3 de l'audit (AUD-13 à AUD-32) ont ensuite été traités :

- **AUD-15** : `entrainer_modele` restructuré en fonctions + `main()` + garde
  `__main__` ; validation temporelle 80/20 (MdAPE en prix + baseline médiane) ;
  confiance **calibrée sur l'erreur mesurée** (0.5 − MdAPE, bornée), consommée
  par `_hedonic_estimate()` au lieu des constantes 0.2/0.35.
- **AUD-16** : `approve()` / `reject()` exigent une correspondance unique ; un
  préfixe ambigu ne touche aucune carte et liste les candidates.
- **AUD-17** (partiel, choix documenté) : registre complet PID/heartbeat non
  ajouté — les listes de santé complétées, la fraîcheur des données et les journaux
  couvrent l'essentiel ; un registre dédié serait une fonctionnalité phase 5.
- **AUD-18** : fait en phase 4 (libellés) + catégorie `watch` désormais réellement
  produite par `decide()` (watch-margin) → `watchlist` et rapport cohérents.
- **AUD-19** : `load()` du panneau avec verrou `inFlight` ; en cas d'erreur réseau,
  indicateur visible « erreur réseau depuis Xs — données précédentes affichées »
  au lieu du `catch(e){}` silencieux.
- **AUD-21** : `upsert_auction` en `ON CONFLICT DO UPDATE` — `first_seen` préservé.
- **AUD-22** : fait en phase 3 (commits groupés).
- **AUD-23** : `.env`, `bot.db`, `log.jsonl`, `stop.txt` ancrés au répertoire du
  script (`BASE_DIR`) — plus de base/logs parallèles selon le répertoire courant.
- **AUD-24** : `refresh_cookie` réécrit — API Backup SQLite (plus de copie manuelle
  des fichiers actifs), dossier temporaire unique, écriture `.env` atomique
  (tmp + fsync + `os.replace`) avec relecture de vérification.
- **AUD-25** : version unique `v13` (docstring, bandeau, log de démarrage).
- **AUD-26** : `meta viewport` dashboard, liens de navigation `<a href="#">`.
- **AUD-27** : docstring corrigée — la durée réelle vient de `pick_duration()`
  (10 min si rareté liquide, sinon 30) ; `DURATION_MIN` n'est qu'un repli.
- **AUD-29** : un `post_done` générique ne clôt plus une vérification humaine ;
  seuls les événements de reprise liés (paquet réellement ouvert, mise passée,
  captcha résolu) effacent la banderole.
- **AUD-30** (partiel, choix documenté) : rate-limit login + TTL session + PIN
  défaut signalé faits ; le refus de démarrer sans `PANEL_PIN` n'est pas retenu
  pour préserver l'installation existante (avertissement visible à la place).
- **AUD-31** : fait en phase 4 (`h()` échappe les guillemets, `safeUrl()` https-only).
- **AUD-32** : `cards_index` pagine jusqu'à preuve de fin (15 pages max, page
  courte ou `hasMore=False`) ; un index incomplet ne remplace plus le cache.

Restent volontairement non corrigés : **AUD-13** (rapprochement par titre —
nécessiterait un identifiant stable côté serveur ; mitigé par match unique),
**AUD-17** (registre complet de santé = fonctionnalité phase 5), **AUD-30**
(refus de démarrage sans PANEL_PIN — remplacé par un avertissement).

### Phase 3 — P2 architecture / performance

- `analyse_marche` : 1 commit par scan au lieu de 1 par ligne (fin des
  `database is locked` en rafale).
- `market_state` : TTL 14 jours — une médiane périmée ne sert plus de référence.
- Panneau : sessions token TTL 12 h, rate-limit login (5 essais / 30 s de blocage).
- Listes de santé robots complétées (sniper, tresorie, analyse_horaire).
- Découverts par les tests et corrigés au passage : `estimate_card` plantait sur une
  base neuve (tables `price_history` / `hedonic_model` absentes) → création dans
  `connect_db` + garde try/except.

### Phase 4 — P3 interfaces

- **Conservation des deux interfaces** (rôles distincts : panneau = pilotage/action,
  dashboard = lecture seule) : fusion non justifiée, coût de maintenance > bénéfice.
- `h()` échappe `<>&"'`, `safeUrl()` https-only pour toutes les URLs distantes.
- Colonne `<td>` en trop dans topTable supprimée ; badges shiny fiables (`shiny_ids`).
- **Fraîcheur des données** : `generated_at` + âge affiché, marquage « périmées »
  au-delà de 120 s — plus jamais une donnée ancienne présentée comme actuelle.
- Libellés corrigés : « conf ≥ 0.4 » (le faux « est ≥ 100 » a disparu), le dashboard
  ne s'annonce plus « temps réel ».

## 3. Tests exécutés (tous verts, rien de simulé comme réussi)

- `python3 -m compileall -q .` → OK (22 fichiers).
- `node --check` sur le JS extrait de panneau.py **et** dashboard.py → OK.
- `python3 tests/test_securite.py` → **58/58 OK** en ~0,3 s, zéro appel réseau :
  - verrou d'écriture : POST et DELETE bloqués par défaut, chemin autorisé testé sur faux HTTP ;
  - anti-rejeu packs (1 seul POST en cas d'incertain, arrêt human_check) ;
  - sniper : opt-in défaut, réserve, pas de 2e mise, stop.txt, enchère stale ;
  - trésorerie : défaut inactif, verrou global seul insuffisant, fail-closed, doublon, envoi optimal, stop ;
  - estimations : card_sales, séparation shiny/normal, agrégats distincts (conf 0.3),
    TTL marché périmé, exclusion des agrégats de compute_market_state, base neuve sans crash, entrainement filtré ;
  - collection : incomplet → aucun snapshot ; complet → snapshot écrit ;
  - ventes_auto : absence×2 avant archivage, réarmement ;
  - panneau : liste blanche (y c. `../../`, `<script>`), TTL de session ;
  - SQLite : 4 threads × 25 écritures concurrentes sans perte ; migrations idempotentes.
- Conformité mission : aucune action réelle, aucune écriture réseau, base de test en
  répertoire temporaire, `.env` de production intact.

## 4. Anomalies non corrigées (risques résiduels documentés)

- **AUD-13** : rapprochement ventes_site/proposals toujours par titre (mitigé :
  insertion à match unique + `OR IGNORE` sur nid) ; `approve()` reste en préfixe.
- `refresh_cookie.py` : écriture `.env` non atomique (théoriquement coupable en cas
  de coupure pendant l'écriture ; non modifié car format `.env` partagé avec l'utilisateur).
- `cards_index` : scan collection limité à 8 pages.
- `entrainer_modele.main()` : pas d'enveloppe try/except globale (relance par le lanceur).
- `reconcile` panneau : plusieurs `human_sleep` séquentiels (lent mais sûr).

## 5. Installation / mise à jour

```bash
git clone https://github.com/Backlight4252/Wikimaster-hack   # ou git pull
cd Wikimaster-hack
# .env : conserver le fichier existant ; pour activer une écriture il faut DEUX clés :
#   WIKI_DRY_RUN=0 ET WIKI_ALLOW_WRITES=1
# Opt-ins dédiés (désactivés par défaut) : SNIPER_BID_OK=1, TREASURY_AUTO=1, AUTO_LISTE=1
# Panel : PANEL_PIN=<pin personnel> (sinon avertissement PIN par défaut)
python3 tests/test_securite.py     # 49 tests, sans réseau
python demarre_tout.bat            # ou lanceur habituel
# Panneau : http://127.0.0.1:8765  ·  arrêt propre : stop.txt (bouton panneau)
```

## 6. Retour arrière

- **Git** : `git log --oneline` puis `git revert 77edb15` (ou `git checkout 654ba48 -- .`
  pour revenir à l'état d'avant correction, commit `654ba48`).
- **Fichiers** : restaurer depuis la copie de sauvegarde indépendante
  (`/workspace/work/sauvegarde_originale`), hors dépôt.
- **Base de données** : `bot.db` n'a été ni supprimée ni réécrite ; les migrations
  (`is_shiny`, `source`, `price_history`) sont additives et idempotentes — une base
  d'avant correction fonctionne telle quelle avec le nouveau code.

## 7. Passe 3 — Interface (harmonisation + corrections visuelles)

### Anomalies corrigées
| Ref | Interface | Problème | Correction |
|-----|-----------|----------|------------|
| D1 | dashboard | badge rareté UR sans style CSS (invisible) | classe `.r-UR` ajoutée |
| D2 | dashboard | KPI « Portefeuille » = valeur collection (trompeur) | KPI distincts : **Solde réel** (persisté par le panneau en `app_kv`, lu en base — zéro appel API), **Valeur collection (est.)**, **Gain réalisé** (même calcul FIFO que le panneau, mutualisé dans `wiki_api.gain_realise`) |
| D3 | dashboard | `<div id="cd">` jamais remplie (élément mort) | supprimée |
| D4 | dashboard | nombres bruts (`13679.9`) | formatage fr-FR via `n()` |
| D5 | dashboard | « Top 5 valeur » sans explication | ligne d'explication ajoutée |
| D6 | dashboard | âge robot pouvant afficher « il y a -1 min » | borné à 0 |
| D7 | dashboard | jargon interne (« le V2 n'achète pas encore ») | textes réécrits (snipes + explications + pied de page) |
| D8 | dashboard | sources d'estimation en anglais brut | `wiki_api.libelle_source()` : ventes réelles, marché, modèle, plancher… |
| P1 | panneau | faute « imédiat » | « immédiat » |
| P2 | panneau | fragment dupliqué dans la note de la file | phrase réécrite |
| P3 | panneau | chaîne 6 h décrite avec « snipe » (faux) | liste réelle : cookie, historique, ventes, modèle, flip, horaire |
| P4 | panneau | heures UTC sans mention | « heures en UTC » dans le bandeau de chaque page |
| — | dashboard | `dashboard.py` exécutait `main()` à l'import (pas de garde) | garde `if __name__ == "__main__"` ajoutée |

### Harmonisation
- Palette de raretés alignée sur le panneau (R vert, SR violet, UR orange, L or).
- Accents (titres, barres, code, pastilles) passés à la couleur verte du panneau (#31c46f) ; vocabulaire d'état aligné (actif / en pause / silencieux).
- Mise en page propre à chaque outil conservée (dashboard = aperçu lecture seule ; panneau = centre de contrôle).

### Tests
- 6 nouveaux tests (`TestAuditP3`) : gain FIFO + cartes de paquet, `flux_wb` absente, solde persisté/relu, libellés de source, harmonisation des deux sources (inspect).
- **64 tests OK** (0,3 s, réseau 100 % simulé). `node --check` : JS du dashboard et du panneau valides. Smoke test de génération (`dashboard.generer()`) sur copie de base : JSONP valide, KPIs corrects.
- `app_kv` : migration additive idempotente (CREATE TABLE IF NOT EXISTS) — aucune donnée touchée.
