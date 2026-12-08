# Audit WikiPanneau — 3 décembre 2026

Documents de cette bibliothèque :

- **audit_wikipanneau_rapport_complet.pdf** — rapport d'audit consolidé (méthode,
  transparence, 10 sections de pages, catalogue de 10 erreurs avec causes/impacts/
  solutions/messages de remplacement, points forts vérifiés, 10 améliorations
  prioritaires, limites) **+ les 36 captures d'écran du rendu réel en annexes**.
- **Rapport_Audit_WikiMasters.md** — le même rapport en texte brut, sans captures
  (pratique pour chercher/citer, et pour transmission à un auditeur indépendant).
- **A_results.json** / **B_results.json** — données brutes mesurées par onglet et par
  viewport (Phase A = base vide, Phase B = données réalistes) : DOM, erreurs console,
  échecs HTTP, mutations bloquées, styles calculés.
- **audit_browser.py** — script d'audit réutilisable (blocage POST/PUT/PATCH/DELETE
  sauf /api/login, login PIN, parcours des 6 onglets en 1440×900 et 390×844,
  collecte DOM/console/réseau/styles, captures).

Captures incluses dans le PDF (annexes) : `A_*` (Phase A), `B_*` (Phase B + fiche),
`T_*` (incidents : PIN erroné, serveur coupé, mode dégradé, bannière captcha),
`BUG_spark_apres_resize.png` (preuve Erreur n° 1), `OLD_dashboard*.png` (dashboard
legacy), `zoom_spark.png`.

Aucun fichier du dépôt n'a été modifié ; aucune requête d'écriture n'a été envoyée au
serveur (interception navigateur + WIKI_DRY_RUN=1 / WIKI_ALLOW_WRITES=0).
