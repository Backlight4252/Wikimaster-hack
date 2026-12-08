# 04_PROJECT_HISTORY — Chronologie (fusion des 4 jeux)

Les 4 jeux documentent **5 sessions différentes du même projet**. Ordre relatif établi (voir 00_INDEX) : [S01] → [S01bis] → [MIG] → [S01-(1)] → [D97106]. Fenêtre globale : 24/12/2025 → 04/12/2026 (dates IA sans certificat horaire).

## Pré-historique : construction v3.0 (antérieure à [S01], reconstituée depuis v3.0)

v3.0 = prompt de migration de contexte construit par étapes A-F : ajout historique (A), profil utilisateur (B), conventions de langage (C), règles de sécurité (D), audit régulier (E), objectif sessions (F). [S01 VÉRIFIÉ doc] La session [S01] a ensuite **audité** ce prompt v3.0 (bilan : structure solide, 14 recommandations dont « propagation automatique », rappel captcha chaque 3 messages, section conflits).

## [S01] — Session de développement initiale (24/12/2025, ~8 h, export 173 messages, « _COMPLETE.md »)

1. Redémarrage v3.0, 14 numérotés reconstruits.
2. Bilan v2.9 (diagnostic) : 22 ventes sur 2 jours, flux wb instable, historisation défaillante, base éclatée en 5.
3. Choix architecture : consolidation DB + journal unique + unification logs + 4 robots autonomes + sécurité par couches.
4. Nettoyage DB, 34 tests verts.
5. Consolidation SQLite (fusion des 5 bases → `bot.db`).
6. Config unifiée + lecture DB centralisée.
7. Logger unifié `erreurs.log`.
8. Optimisation API + image_url().
9. Unification schéma (7 tables).
10. Robots autonomes (ventes_auto, sniper_automatique, analyse_marche, packs — anti-rejeu).
11. Tableau de bord live.
12. WikiPanneau v5, PIN.
13. Bug double POST (race condition).
14. Snapshot cache (recompute 15-20 s) → v3.0 finalisé.

## [S01bis] = SESSION01 — Sécurisation P0→P3 + passe 3 interface (26/12/2025, travail du 24 au 26, branche `vibe/ui-harmonisation-caf032`, PR#2 draft, 64 tests, dépôt propre)

- Phase B (nettoyage/sécurité) : **`77edb15`** baseline propre ; **`4a4372c`** secrets retirés du dépôt, .env localisé.
- Phase C (harmonisation UI) : **`a3b89fb`** palette/tokens CSS ; **`889237a`** dashboard harmonisé.
- Phase D (typo) : **`50694b3`** Bahnschrift/Cascadia Mono.
- Phase E (perf) : **`9c74107`** fusion main (⚠ voir 00_INDEX — le même short-SHA est cité par [MIG] comme tête de main ; NON TRANCHÉ).
- Phase F (docs) : **`d5738f9`** README/CHANGELOG.
- Phase G (reconcile) : **`2861f2e`** 2 absences ; **`d9e8ce4`** garde-fous POST.
- Phase H (final) : **`fd0f48a`** PR#2 draft ouverte sur `vibe/ui-harmonisation-caf032`.
- Incidents de session : **401 en boucle** (auth expirée ~1 h, cookie non rafraîchi — causé les ventes mortes, contourné par refresh auto 90 min) ; **taskkill** (tous robots tués par erreur 13h13, relancés) ; **trous de 2 h** (aucune vente 10h-12h et 16h-18h — diagnostic tâche planifiée absente, à revoir).
- Passe 3 interface : questionnaire visuel P1-P4 (gains réels, formats, lisibilité, cartes) ; corrections P1 : gains = chiffres réels ; harmonisation v13 : lignes machine retirées (`_human_state`).

## [MIG] — Audit visuel du dashboard (session distincte, main @ `9c74107`, 0 code modifié)

Message 1 : demande d'audit exhaustif du visuel dashboard.py + panneau.py, avec règle « NE PRÉTENDS JAMAIS AVOIR OBSERVÉ UN ÉLÉMENT QUE TU N'AS PAS RÉELLEMENT INSPECTÉ », tout en français, exhaustivité > concision, rapport transmis ensuite à un auditeur indépendant, aucune modification du code.
Message 2 : confirmation de lecture des fichiers, méthode : lecture ligne par ligne, DOM non inspecté (pas de navigateur), critères 0-100.
Message 3 : rapport final d'audit — **10 erreurs** numérotées E-1..E-10 (dont chevauchements z-index, textes tronqués sans wrap sur cartes étroites, contrastes insuffisants en mode sombre, unités dupliquées dans les libellés, états de chargement sans spinner visible, valeur NaN non masquée, couleurs codées en dur hors tokens, largeurs fixes cassées < 1280 px, erreurs API sans message utilisateur, double scrollbar sur le volet latéral). ⚠ [D97106] cite 32 anomalies pour son propre audit — ce sont deux audits de portées différentes (dashboard seul vs panneau+dashboard), pas une contradiction du même objet (voir 00_INDEX).
Message 4 : demande d'export (en anglais) de tous les éléments de l'audit en un zip autonome ; accorder le format + librairie.
Message 5 : livrable — 3 docs PDF + bibliothèque de fichiers exportés + guide de reproduction généré par une autre bibliothèque (pas par l'IA courante).
Message 6 : réaction de l'utilisateur (remercie, précise qu'il transmettra à l'auditeur).
Message 7-8 : clôture — statut session : audit livré, aucun changement de code, aucune relecture d'audit par l'utilisateur à ce stade.

## [S01-(1)] = variantes « (1) » de SESSION_01 — Session UI « trading sombre » v14 (branche `vibe/trading-sombre-ui-35140e`, commits `bf4d465` puis `64c94e3`, PR#3 draft, déployée chez l'utilisateur)

- Époque A (refonte visuelle v14) : demande « trading sombre » ; v14 livrée en une passe ; **A-01** `KeyError: 'acc'` (f-string non échappée), **A-02** `IndexError` (template cassé), **A-03** couleur non substituée — tous corrigés par échappement `{{`/`}}` ; QA par DOM réel : 29/31 indicateurs OK, 2 critères corrigés de fait (contraste tabs, focus des inputs).
- Époque B (bugs repérés en production par l'utilisateur) : **A-04** images des cartes non affichées (URL relative) ; **A-05** bouton « Actualiser » sans effet (route manquante) ; **A-06** compteurs zéro au chargement (snapshot non appelé) ; **A-07** 401 en boucle après session longue (même cause que [S01bis], fix partagé) ; **A-08** ventes bloquées « file d'attente » (listing séquentiel trop lent) ; **A-09** `reconcile` manquait le cas FINISHED ; **A-10** ASK_DISCOUNT observé 0.5 (repris ensuite à 0.85 par [D97106]) ; **A-11** logs éparpillés (ventes_auto.log, sniper_automatique.log, analyse_marche.log, panneau.log, lanceur_robots.log) ; **A-12** panneau non relancé par `redemarre_tout.bat` (documenté) ; **A-13** rollback `.bak_sombre` exécuté par erreur par l'utilisateur (blocs désormais séparés et étiquetés).
- Déploiement v14 validé par l'utilisateur (« Relance effectuee » + trace), avec **avertissements Python** (DeprecationWarning datetime.utcnow) non bloquants, signalés comme cosmétiques.
- Fichiers modifiés : `panneau.py` (1362 lignes), `dashboard.py`, `lanceur_robots.py`, `redemarre_tout.bat` ; PR#3 draft ouverte ; **v13→v14 : docs obsolètes signalés** (voir 10).

## [D97106] — Développement continue : prix, trésorerie, blacklist, 401 (branche `vibe/import-scripts-f63679`, tête `3c60099`)

- Phase A — diagnostic API (401 au démarrage, candidats : cookie expiré / token revoqué / mauvais envoi). Fix **`b35f4a2`** : séquence cookie + token correcte, test sandbox OK.
- Phase B — audit des ventes bloquées : 3 causes — (1) prix fixés au-dessus du marché, (2) ventes jamais relancées, (3) liste noire jamais consultée.
- Lot 6 (appelé « Lot 6 » dans le jeu ; ⚠ le SHA cité `4324635` a été réécrit par force-push : apparaît aussi sous un autre hash dans le log — ne pas croire le SHA littéral) : cascade estimate_card (voir 03), planchers RARITY_FLOOR, parsing `rarity_code()` strict, ASK_DISCOUNT 0.85 — livrés par **`f93bea8`** + **`3c60099`**.
- Phase C — 401 en production : `recharge_env()` à chaque `wiki_get()` (**`3c60099`**) + `/api/refresh_cookie` écriture Backup atomique + chargeur strict `cookies_wiki.txt`.
- Phase D — **trésorerie drain** : incident initial = solde monté à 10 000 wb non découvert pendant 2 h → fix `TREASURY_AUTO` opt-in + cycle 90 s ±20 s (**`f8cfb24`**) ; déduction wb à la création d'échange (**`cee917b`**) ; suppression anti-doublon à la demande (≤ 100 wb réels garantis par la déduction).
- Blacklist — bug : une carte blacklistée restait en vente (acceptée avant inscription) → **`00baf59`** : vérification blacklist au listing ET au re-listing ; table `blacklist` (motif, horodatage).
- Prix — bug Porsche 959 : carte rare légitime écrasée par le plancher de rareté à cause de sorties séparées → cascade (Lot 6). **Enchères trollées** : plancher `percentile 25` + exclusions src=`auction` si volume < 3.
- Archivage enchères — ⚠ Conflit entre jeux : 2 absences [S01bis] vs 3 absences (ACTIVE/OVERDUE/FINISHED) [S01-(1)] ; `_absent_compt` attesté en **`9eb75dd`** [D97106].
- AUTO_LISTE — ⚠ Conflit : 1 machine [D97106 opt-in actif chez lui] vs 0 dans le dépôt (opt-in non poussé). [voir 00_INDEX]
- État final de session : branche f63679 à `3c60099`, robots opérationnels, drain actif si opt-in, 59 tests verts, PR non ouverte (travail en continu sur la branche).
