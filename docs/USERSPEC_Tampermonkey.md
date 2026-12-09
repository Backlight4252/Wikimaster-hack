# Userscript « garde-session, captcha & déblocage paquet » (v2.9)

Fichier : `docs/wikimasters_garde_session.user.js` (v2.9, 09/12/2026).
Tests de régression : `node outils/test_userscript.js docs/wikimasters_garde_session.user.js`
(harnais navigateur simulé, 15 checks S1-S7, aucun réseau) et
`python outils/test_chaine_cookie.py` (chaîne complète en isolé, voir plus bas).

## Principe (garde-session)

Le cookie de session du navigateur meurt la nuit quand le site n'est plus
visité — cause des vagues `session_failed` chez les robots. L'userscript vit
DANS un onglet ouvert sur wiki-masters.com (à laisser ouvert, épinglé) et :

1. **Garde la session chaude** : ping 15 min ; dès que la session est morte
   (401 confirmé au ping, 2 vérifications, ou message « expirée » dans une
   modale), la page est **rechargée** (le reload ré-authentifie via le cookie
   Supabase). Anti-boucle : 90 s minimum entre deux reloads, 4 max par 15 min,
   notification à chaque fois.
2. **Envoie automatiquement le cookie de session aux robots** (v2.7, la partie
   réparée — détail dans « Comportement »).
3. **Alerte captcha** : toutes les 60 s, l'état est demandé à l'écouteur local
   (`recoit_cookie.py`, port 8766). Dès qu'un captcha « packs » ou « vente »
   est en pause côté robots : **bip + notification Windows + titre d'onglet** 🤖.
4. **Captcha « packs » / « vente »** : flux packs/open retiré en v2.9 (blocage
   anti-bot 08-09/12) ; le userscript ne fait plus qu'alerter (bip+notification)
   et fournir le cookie. Le captcha se résout à la main : le POST
   `/api/packs/open` ne part que du bouton du site, jamais du script.
5. **Capture des POST de l'API** (v2.5, diagnostic) : les POST du site sont
   wrappés et poussés à l'écouteur → `xhr_captures.jsonl`. Fichier accessoire,
   la réception de cookie n'en dépend pas.

## Ce que ça ne fait PAS (volontairement)

- Aucune résolution automatique de captcha / vérification humaine : quand le
  widget apparaît, c'est TOI qui le résous.
- Aucune mise en vente automatisée (domaine « vente » : alerte seulement).
- Le cookie n'est envoyé qu'à `127.0.0.1:8766` (ton PC), jamais ailleurs.

## Installation / mise à jour (~3 min)

1. Installer l'extension **Tampermonkey** dans Firefox ou Chrome.
2. Icône Tampermonkey → ouvrir le script « garde-session » existant ou
   **Créer un nouveau script**.
3. Remplacer TOUT le contenu par le fichier
   `docs/wikimasters_garde_session.user.js` (**v2.8** — vérifier la ligne
   `// @version 2.8` en tête du fichier), puis **Ctrl+S**. Tampermonkey
   demandera d'autoriser l'accès à `127.0.0.1` et `www.wiki-masters.com` :
   accepter.
4. Ouvrir un onglet https://www.wiki-masters.com/ et **le laisser ouvert**
   (l'épingler). Accepter les notifications quand le navigateur le demande.
5. Vérification immédiate : console (F12) →
   `[WM-garde] cookie envoyé (document.cookie, N morceau(x)) → 200 …`
   dans les **3 secondes** suivant le chargement de la page.

## Comportement (v2.8 — capture immédiate packs/human-check)

v2.8 (09/12/2026) : les POST `/api/packs/open` et `/api/human-check` capturés partent
IMMÉDIATEMENT vers l écouteur (avant : tampon vidé seulement à 8 entrées ou 10 s après
chargement — le diagnostic captcha mourait en mémoire) + vidage périodique toutes les 20 s.
Toujours vrai en v2.9 ; le flux packs/open automatique, lui, est retiré (voir Principe §4).

**Cause du bug (v2.2-v2.6)** : le cookie n'était tiré QUE des en-têtes
Set-Cookie d'une réponse du site — le serveur ne renvoie Set-Cookie que dans
l'étroite fenêtre où il rafraîchit lui-même la session, tout le reste du temps
la réponse n'en contient pas → return silencieux → zéro POST /cookie pendant
des journées entières (constat 07-08/12/2026).

**Le fix v2.7** :

- Le cookie est lu **EN DIRECT dans `document.cookie`** (cookies `sb-*`,
  non-httpOnly vérifié côté site le 08/12/2026) — c'est le client Supabase de
  la page qui le réécrit à chaque refresh, il est donc toujours à jour.
- Envoi **3 s après chaque chargement de page** + **toutes les 15 min**.
- Fallback si un jour le cookie redevient httpOnly : GET de la page via
  Tampermonkey puis Set-Cookie des en-têtes de la réponse.
- Le throttle (10 min minimum entre deux envois) **n'est armé que par un vrai
  envoi** : un essai qui ne trouve rien ne bloque pas l'essai suivant.
- Payload **inchangé** : `POST http://127.0.0.1:8766/cookie` avec
  `{"cookies":[{"name","value"},…]}`. `recoit_cookie.py` est **non modifié**.

**Côté écouteur** (`recoit_cookie.py`, lancé par `demarre_tout.py`) :

- Le cookie est **validé par un vrai appel au site** (valeur brute puis
  décodée) **avant toute écriture** ; `.env` mis à jour en écriture atomique
  seulement si le site l'accepte → event `cookie_from_navigateur` dans
  `log.jsonl`.
- **Cookie refusé par le site → JAMAIS écrit** : event `cookie_refuse` +
  réponse 400 « cookie refuse par le site (401/403 ?) ».
- Token identique à celui en place → 200 `deja_a_jour`, **silencieux**
  (aucune trace = normal).

## Dépannage

Console du navigateur (F12), filtre `[WM-garde]` :

| Message | Sens | Action |
|---|---|---|
| `[WM-garde] cookie envoyé (document.cookie, …) → 200` | Chaîne OK (la réponse dit `env_mis_a_jour` ou `deja_a_jour`) | Rien |
| `[WM-garde] écouteur local injoignable` | `recoit_cookie.py` ne tourne pas | `python verifie_site.py rapide` → ligne « écouteur cookie (userscript -> .env) » ; l'écouteur est relancé par `demarre_tout.py` |
| `[WM-garde] aucun cookie lisible (document.cookie vide, pas de Set-Cookie dans la page) : pas d envoi` | Tu es déconnecté du site | Reconnexion manuelle sur le site ; le cookie frais repart seul au prochain chargement/tick 15 min |
| `[WM-garde] site injoignable pour le fallback cookie` | Site ou réseau injoignable | Réessayer plus tard |

Côté PC :

- `log.jsonl` : event **`cookie_from_navigateur`** = succès (« valide par le
  site, .env mis a jour ») ; event **`cookie_refuse`** = cookie rejeté par le
  site, `.env` inchangé. `deja_a_jour` n'apparaît pas (silencieux).
- **Session morte / déconnecté** : reconnecte-toi sur le site ; dès le
  prochain chargement de page (ou le tick de 15 min) le cookie frais repart
  tout seul vers l'écouteur. `refresh_cookie.py` reste utile en secours
  (démarrage complet, Firefox fermé).
- Régression après toute modification de l'userscript :
  `node outils/test_userscript.js docs/wikimasters_garde_session.user.js`
  (contrat : un cookie frais part tout seul vers `/cookie`, fallback compris)
  puis `python outils/test_chaine_cookie.py` (copie de `recoit_cookie.py` sur
  **port 8767** + `.env` de TEST, `_valide` stub — le vrai `.env` et la prod
  ne sont jamais touchés).

## Menu Tampermonkey

- **WM : voir les logs de la nuit (captcha/session)** — résumé des alertes.

(L'entrée « WM : tester le flux paquet maintenant » est retirée en v2.9 avec
le flux packs/open.)
