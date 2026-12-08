// ==UserScript==
// @name         WikiMasters — garde-session, captcha & déblocage paquet
// @namespace    wikimasters
// @version      2.7
// @description  1) Garde la session chaude (ping 15 min) et RECHARGE la page dès que la session est morte — signal dur : 401 confirmé au ping (2 vérifications), ou message « expirée » dans une modale (v2.6 ; anti-boucle conservé). 2) CAPTURE les POST de l'API du site (fetch + XHR wrappés) et les envoie à l'écouteur local (127.0.0.1:8766/xhr → xhr_captures.jsonl) pour étudier le flux captcha/paquet — un « __boot__ » est envoyé 10 s après le chargement pour prouver que la chaîne marche. 3) Demande à l'écouteur l'état captcha/session et alerte (son + notification). 4) Sur captcha "packs" : ouvre UN paquet ; si vérification humaine demandée, CLIQUE le vrai bouton du site pour faire apparaître le widget Turnstile — TU le résous, le script détecte le succès (capture du POST 200 OU modale paquet ouverte) puis clique la flèche, Continuer. 5) Envoie AUTOMATIQUEMENT le cookie de session aux robots (v2.7) : lu EN DIRECT dans document.cookie (non-httpOnly, vérifié le 08/12/2026) au chargement de la page ET toutes les 15 min — l'ancienne voie « Set-Cookie des réponses du site » ne sortait quasiment jamais de cookie ; fallback Set-Cookie par GET de page si un jour le cookie devient httpOnly. N'automatise JAMAIS la vérification humaine elle-même.
// @match        https://www.wiki-masters.com/*
// @grant        GM_xmlhttpRequest
// @grant        GM_registerMenuCommand
// @connect      127.0.0.1
// @connect      www.wiki-masters.com
// @run-at       document-start
// ==/UserScript==

/*
 * PRINCIPE
 * 1. Le cookie de session du navigateur meurt la nuit quand le site n'est plus
 *    visité (cause des vagues session_failed). Ce script le garde chaud.
 * 2. CAPTURE (v2.5) : les POST du site vers /api/* et supabase /rest/v1/rpc/*
 *    sont wrappés (fetch + XMLHttpRequest), loggués en console ([WM-capture])
 *    et poussés par lots à l'écouteur local POST /xhr → xhr_captures.jsonl.
 *    Sert à étudier le flux réel captcha/paquet. Jamais de header intercepté,
 *    le cookie n'est pas capturé — uniquement corps + statut, tronqués.
 * 3. Les robots écrivent leurs captcha/session dans log.jsonl ; l'écouteur local
 *    recoit_cookie.py (lancé par demarre_tout) les expose sur GET /etat.
 *    Dès qu'un captcha "packs" ou "vente" est actif : BIP + notification + titre.
 *    C'est TOI qui résous le captcha — le script ne le fait pas.
 * 4. Sur captcha "packs" UNIQUEMENT (une seule fois par épisode) : POST
 *    /api/packs/open. Si le site répond « vérification humaine requise »
 *    (403 constaté le 08/12/2026 20:01), un POST aveugle ne fait JAMAIS
 *    apparaître le widget : v2.5 clique donc le VRAI bouton du site
 *    (« ouvrir un paquet ») pour que le site initie son flow Turnstile —
 *    le widget apparaît, TU le résous, le site enchaîne POST /api/human-check
 *    puis /api/packs/open (vu dans la capture du 08/12 20:11). La capture
 *    détecte ce POST 200 → le script fait défiler les cartes (flèche),
 *    clique Continuer, envoie le cookie frais. Repli : si rien n'arrive,
 *    il retente son propre POST (le captcha résolu débloque l'API).
 *    Domaine "vente" : alerte seulement (mise en vente = trop sensible à
 *    automatiser).
 * 5. « Session expirée » affichée par le site (v2.4) : la page est
 *    RECHARGÉE automatiquement (le reload ré-authentifie via le cookie
 *    Supabase). Anti-boucle : 90 s minimum entre deux reloads, 4 max par
 *    15 min — au-delà, notification seulement.
 * 6. Envoi de cookie (v2.7) : le cookie session est lu EN DIRECT dans
 *    document.cookie — vérifié NON-httpOnly côté site (moz_cookies isHttpOnly=0
 *    le 08/12/2026), donc lisible, et toujours à jour (le client Supabase de
 *    la page l'efface/le réécrit à chaque refresh de session). L'ancienne voie
 *    v2.2-v2.6 (Set-Cookie des réponses du site) ne sortait quasiment JAMAIS de
 *    cookie : le serveur ne renvoie Set-Cookie que dans l'étroite fenêtre où il
 *    rafraîchit lui-même la session → zéro POST /cookie pendant des journées
 *    entières (constat 07-08/12). Fallback si un jour le cookie devient
 *    httpOnly : GET de la page via GM_xmlhttpRequest (le SEUL moyen de lire
 *    Set-Cookie ; fetch/XHR ne l'exposent jamais à JavaScript) → en-têtes
 *    parsés. Le cookie part vers 127.0.0.1:8766 qui le VALIDE par un vrai
 *    appel au site avant d'écrire .env. Cookie invalide = refusé, jamais écrit.
 * Prérequis : recoit_cookie.py tourne (relancé par demarre_tout comme les robots),
 * et l'onglet wiki-masters reste ouvert — le script vit DANS la page.
 */

(function () {
  'use strict';

  // --- capture des POST du site (v2.5) — installé en premier ---------------
  var fileCapture = [];                 // entrées en attente d'envoi
  var dernierPackSucces = null;         // ts du dernier POST /api/packs/open 200
  var URL_CAPTURE = /wiki-masters\.com\/api\/|\/rest\/v1\/rpc\//;

  function capturePost(url, st, req, rep) {
    try {
      var entree = { ts: new Date().toISOString(), url: String(url).slice(0, 300),
                     st: st, req: String(req || '').slice(0, 800),
                     rep: String(rep || '').slice(0, 800) };
      fileCapture.push(entree);
      console.info('[WM-capture]', st, entree.url,
        (entree.rep || '').slice(0, 120));
      if (/\/api\/packs\/open/.test(entree.url) && st === 200
          && /"cards"/.test(entree.rep)) {
        dernierPackSucces = Date.now();
      }
      if (fileCapture.length >= 8) viderCapture();
    } catch (e) { /* jamais casser le site */ }
  }

  function viderCapture() {
    if (!fileCapture.length) return;
    var lot = fileCapture.splice(0, fileCapture.length);
    GM_xmlhttpRequest({
      method: 'POST', url: 'http://127.0.0.1:8766/xhr', timeout: 8000,
      headers: { 'Content-Type': 'application/json' },
      data: JSON.stringify({ entrees: lot }),
      onerror: function () {
        // écouteur absent : on garde le lot (écrêté) pour la prochaine passe
        fileCapture = lot.slice(-12).concat(fileCapture);
      }
    });
  }

  var _fetchOriginal = window.fetch;
  if (_fetchOriginal) {
    window.fetch = function (input, init) {
      var p = _fetchOriginal.apply(this, arguments);
      try {
        var url = (typeof input === 'string') ? input
                : (input && input.url) || '';
        var methode = ((init && init.method) || (input && input.method) || 'GET')
          .toUpperCase();
        if (methode === 'POST' && URL_CAPTURE.test(url)) {
          var corps = null;
          if (init && typeof init.body === 'string') corps = init.body;
          else if (input && typeof input.body === 'string') corps = input.body;
          p.then(function (r) {
            try {
              r.clone().text().then(function (txt) {
                capturePost(url, r.status, corps, txt);
              }).catch(function () {});
            } catch (e) { /* clone impossible */ }
          }).catch(function (e) {
            capturePost(url, 0, corps, 'ERREUR ' + e);
          });
        }
      } catch (e) { /* jamais casser le site */ }
      return p;
    };
  }

  var _xhrOpen = XMLHttpRequest.prototype.open;
  var _xhrSend = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.open = function (m, u) {
    try {
      this.__wmPost = { m: String(m || '').toUpperCase(), u: String(u || '') };
    } catch (e) { /* ignore */ }
    return _xhrOpen.apply(this, arguments);
  };
  XMLHttpRequest.prototype.send = function (corps) {
    var x = this;
    try {
      if (x.__wmPost && x.__wmPost.m === 'POST' && URL_CAPTURE.test(x.__wmPost.u)) {
        x.addEventListener('load', function () {
          var rep = '';
          try {
            if (!x.responseType || x.responseType === 'text') rep = x.responseText;
            else if (x.responseType === 'json' && x.response) rep = JSON.stringify(x.response);
          } catch (e) { /* réponse opaque : tant pis */ }
          capturePost(x.__wmPost.u, x.status,
            (typeof corps === 'string' ? corps : null), rep);
        });
      }
    } catch (e) { /* jamais casser le site */ }
    return _xhrSend.apply(this, arguments);
  };
  setInterval(viderCapture, 10000);
  // --- fin capture ----------------------------------------------------------
  var PING_MIN = 15;                    // ping de garde-session (min)
  var POLL_S = 60;                      // interrogation /etat (s)
  var SEND_MIN = 10;                    // min entre deux envois de cookie
  var HEURE_MIN = 15;                   // périodicité de l'envoi préventif (min) :
                                        // tokens vécus 40-60 min (refresh_cookie 45 min) ;
                                        // token inchangé = deja_a_jour silencieux côté écouteur
  var ENVOI_CHARGEMENT_S = 3;           // envoi au chargement : laisse Supabase
                                        // restaurer/rafraîchir la session d'abord
  var RETRY_PACK_MAX = 8;
  var ATTENTE_CAPTCHA_S = 360;          // attente max de ta résolution du captcha (s)
  var RELOAD_MIN_S = 90;                // min entre deux rechargements « expirée »
  var RELOAD_MAX = 4;                   // max rechargements par fenêtre de 15 min
  var URL_PING = '/api/wikibidous';     // endpoint le plus léger (solde)
  var URL_PACK = '/api/packs/open';     // même appel que le bouton du site
  var LOCAL = 'http://127.0.0.1:8766';
  var PREFIX_CAPTCHA = '🤖 CAPTCHA REQUIS — ';
  var PREFIX_SESSION = '⚠ SESSION EXPIRÉE — ';
  var titreNormal = null;
  var dernierEnvoi = 0;
  var dernierRechargement = 0;          // anti-boucle reload « expirée »
  var rechargementsRecents = [];        // timestamps des reloads (fenêtre 15 min)
  var dernierCapPacks = null;           // timestamp de l'épisode captcha déjà traité
  var fluxEnCours = false;

  // --- alertes ---------------------------------------------------------------
  function bip() {
    try {
      var ctx = new (window.AudioContext || window.webkitAudioContext)();
      [0, 0.25].forEach(function (t) {
        var o = ctx.createOscillator(), g = ctx.createGain();
        o.connect(g); g.connect(ctx.destination);
        o.frequency.value = 880; g.gain.value = 0.15;
        o.start(ctx.currentTime + t); o.stop(ctx.currentTime + t + 0.12);
      });
    } catch (e) { /* audio indisponible : le titre + la notification suffisent */ }
  }

  function notification(titre, corps) {
    try {
      if (typeof Notification !== 'undefined' && Notification.permission !== 'denied') {
        Notification.requestPermission().then(function (p) {
          if (p === 'granted') new Notification(titre, { body: corps });
        });
      }
    } catch (e) { /* notifications indisponibles */ }
  }

  function titre(prefixe) {
    if (titreNormal === null) titreNormal = document.title;
    if (document.title.indexOf(prefixe) !== 0) document.title = prefixe + titreNormal;
  }

  // --- flux paquet (captcha packs) --------------------------------------------
  function fluxPaquet(tsCap) {
    if (fluxEnCours) return;
    fluxEnCours = true;
    console.info('[WM-garde] captcha packs : ouverture d un paquet pour déclencher la vérification');
    bip();
    notification('WikiMasters — captcha packs',
      'Ouverture d un paquet : si une vérification apparaît à l écran, résous-la.');
    ouvrirPaquet(1);
  }

  function ouvrirPaquet(essai) {
    fetch(URL_PACK, { method: 'POST', credentials: 'include',
        headers: { 'Accept': 'application/json' } })
      .then(function (r) { return r.text().then(function (txt) { return { st: r.status, txt: txt }; }); })
      .then(function (rep) {
        var j = null;
        try { j = JSON.parse(rep.txt); } catch (e) { /* corps non JSON */ }
        // 1) cartes reçues = succès (testé AVANT la recherche "human" : un titre
        //    de carte peut contenir ce mot sans qu'il s agisse d un captcha)
        if (j && j.cards && j.cards.length) {
          console.info('[WM-garde] paquet ouvert (' + j.cards.length + ' cartes) : attente 10 s');
          setTimeout(defilerEtContinuer, 10000);
          return;
        }
        // 2) vérification humaine demandée : un POST aveugle ne fait JAMAIS
        //    apparaître le widget (constaté 08/12 : le site n'initie son flow
        //    Turnstile que via son propre bouton). v2.5 clique donc le vrai
        //    bouton du site, TU résous le widget, et la capture détecte le
        //    POST /api/packs/open 200 fait par le site → reprise du flux.
        if (/human|captcha|anti-bot/i.test(rep.txt || '')) {
          if (essai >= RETRY_PACK_MAX) {
            console.warn('[WM-garde] captcha toujours requis après ' + essai + ' essais : j abandonne');
            bip();
            notification('WikiMasters — captcha packs',
              'Toujours bloqué après plusieurs essais : résous-le à la main sur le site.');
            fluxEnCours = false;
            return;
          }
          bip();
          notification('WikiMasters — captcha requis',
            'Résous la vérification à l écran : j attends (je reprends dès que c est bon).');
          cliquerBoutonPaquetSite();
          attendreSuccesPack(function () {
            ouvrirPaquet(essai + 1);
          });
          return;
        }
        // 3) rejet normal (plus de paquets disponibles, etc.) : pas mon rôle d insister
        var msg = (j && (j.error || j.message)) || ('statut ' + rep.st);
        console.warn('[WM-garde] paquet non ouvert : ' + msg);
        notification('WikiMasters — paquet non ouvert', String(msg).slice(0, 90));
        fluxEnCours = false;
      })
      .catch(function (e) {
        console.warn('[WM-garde] ouverture paquet échouée', e);
        fluxEnCours = false;
      });
  }

  // Attente ACTIVE de la résolution : la capture voit le POST /api/packs/open
  // 200 (fait par le site après ta résolution, ou par nous en repli).
  // Sortie anticipée si le widget n'apparaît jamais (403 transient) après
  // 30 s + 3 vérifications invisibles consécutives. Timeout global :
  // ATTENTE_CAPTCHA_S, puis nouvelle tentative (le POST dira la vérité).
  function captchaVisible() {
    var w = document.querySelectorAll(
      'iframe[src*="challenges.cloudflare.com"], iframe[src*="turnstile"],'
      + ' [class*="turnstile"], [class*="cf-turnstile"], [data-sitekey], [class*="cf-"]');
    for (var i = 0; i < w.length; i++) {
      if (w[i].offsetParent !== null) return true;   // visible à l'écran
    }
    return false;
  }

  // Double signal de succès (v2.6) : la capture du POST 200 OU la modale du
  // paquet ouverte dans le DOM (flèche ou Continuer visibles). La capture peut
  // être indisponible (écouteur éteint, script pas (ré)installé) : le DOM
  // sauve le flux après ta résolution du captcha.
  function paquetOuvertDom() {
    return trouverFleche() !== null || trouverBoutonContinuer() !== null;
  }

  function cliquerBoutonPaquetSite() {
    var candidats = document.querySelectorAll('button, [role=button], a');
    for (var i = 0; i < candidats.length; i++) {
      var el = candidats[i];
      if (el.offsetParent === null) continue;         // invisible
      var txt = (el.innerText || '').trim();
      if (/ouvrir\s+un|ouvrir\s.*(paquet|pack)|(paquet|pack).{0,12}ouvrir/i.test(txt)) {
        el.click();
        console.info('[WM-garde] bouton du site cliqué (« ' + txt.slice(0, 40)
          + ' ») : le widget de vérification devrait apparaître');
        return true;
      }
    }
    console.info('[WM-garde] bouton « ouvrir un paquet » introuvable sur cette page'
      + ' : résous la vérification, je détecterai le POST réussi');
    return false;
  }

  function attendreSuccesPack(quandEchec) {
    var debut = Date.now();
    var invisibles = 0;
    var t = setInterval(function () {
      if ((dernierPackSucces && dernierPackSucces > debut) || paquetOuvertDom()) {
        clearInterval(t);
        console.info('[WM-garde] paquet ouvert ('
          + (dernierPackSucces && dernierPackSucces > debut ? 'POST 200 capturé' : 'modale détectée')
          + ') : attente 10 s puis défilement');
        notification('WikiMasters — captcha résolu', 'Je fais défiler les cartes du paquet.');
        setTimeout(defilerEtContinuer, 10000);
        return;
      }
      invisibles = captchaVisible() ? 0 : invisibles + 1;
      if (invisibles >= 3 && Date.now() - debut > 30000) {
        clearInterval(t);
        console.info('[WM-garde] widget jamais apparu : nouvelle tentative du POST');
        quandEchec();
        return;
      }
      if (Date.now() - debut > ATTENTE_CAPTCHA_S * 1000) {
        clearInterval(t);
        console.warn('[WM-garde] captcha toujours là après ' + ATTENTE_CAPTCHA_S + ' s : je retente quand même');
        quandEchec();
      }
    }, 3000);
  }

  function defilerEtContinuer() {
    var pas = 0;
    var t = setInterval(function () {
      window.scrollBy(0, 300);
      if (++pas >= 3) clearInterval(t);
    }, 500);
    // fait défiler TOUTES les cartes via la flèche, puis Continuer
    var cycles = 0;
    var u = setInterval(function () {
      cycles++;
      var btn = trouverBoutonContinuer();
      if (btn) {
        clearInterval(u);
        btn.click();
        console.info('[WM-garde] Continuer cliqué (après ' + cycles + ' étapes de défilement)');
        dernierEnvoi = 0;
        envoyeCookie();
        fluxEnCours = false;
        return;
      }
      var fleche = trouverFleche();
      if (fleche) {
        fleche.click();
        console.info('[WM-garde] flèche cliquée (carte ' + cycles + ')');
      } else if (cycles > 4) {
        // pas de flèche repérable : on tente le clic Continuer au cas où
        var b2 = trouverBoutonContinuer(true);
        clearInterval(u);
        if (b2) { b2.click(); console.info('[WM-garde] Continuer cliqué (recherche élargie)'); }
        else console.info('[WM-garde] fin du défilement, pas de bouton trouvé');
        dernierEnvoi = 0;
        envoyeCookie();
        fluxEnCours = false;
        return;
      }
      if (cycles >= 40) {   // garde-fou : on ne tourne pas indéfiniment
        clearInterval(u);
        console.warn('[WM-garde] 40 flèches cliquées sans Continuer : j abandonne le défilement');
        dernierEnvoi = 0;
        envoyeCookie();
        fluxEnCours = false;
      }
    }, 600);
  }

  function trouverBoutonContinuer(large) {
    var boutons = document.querySelectorAll('button, [role=button], a');
    for (var i = 0; i < boutons.length; i++) {
      if (/continuer/i.test((boutons[i].innerText || '').trim())
          && boutons[i].offsetParent !== null) { return boutons[i]; }
    }
    if (!large) return null;
    // recherche élargie : boutons proches/valides d une modale (terminer, valider, ok)
    for (var j = 0; j < boutons.length; j++) {
      var txt = (boutons[j].innerText || '').trim().toLowerCase();
      if (/^(terminer|valider|ok|fermer)$/.test(txt) && boutons[j].offsetParent !== null) {
        return boutons[j];
      }
    }
    return null;
  }

  function trouverFleche() {
    var candidats = document.querySelectorAll(
      'button, [role=button], a, [aria-label], [class*="arrow"], [class*="chevron"], [class*="next"]');
    for (var i = 0; i < candidats.length; i++) {
      var el = candidats[i];
      if (el.offsetParent === null) continue;                    // invisible
      // la flèche vit dans la modale d ouverture de paquet : on ignore le reste
      if (!el.closest('[role=dialog], [class*="modal"], [class*="pack"], [class*="overlay"], dialog')) continue;
      var label = ((el.getAttribute('aria-label') || '') + ' ' + (el.className || '')).toLowerCase();
      var txt = (el.innerText || '').trim();
      if (/next|suivant|chevron|arrow|fl[èe]che|droite/.test(label)) return el;
      if (!txt && el.querySelector('svg')) return el;            // bouton icône
    }
    return null;
  }

  // --- rechargement auto « session expirée » (v2.4, durci v2.6) ---------------
  // Rechargement centralisé : garde-fous anti-boucle (90 s min entre deux
  // reloads, 4 max par 15 min — au-delà : notification seulement).
  function rechargerPage(motif) {
    var t = Date.now();
    if (t - dernierRechargement < RELOAD_MIN_S * 1000) return false;
    rechargementsRecents = rechargementsRecents.filter(function (x) {
      return t - x < 15 * 60 * 1000;
    });
    if (rechargementsRecents.length >= RELOAD_MAX) return false;   // boucle : on stoppe
    rechargementsRecents.push(t);
    dernierRechargement = t;
    console.warn('[WM-garde] rechargement de la page : ' + motif);
    notification('WikiMasters — page expirée', 'Rechargement automatique (relance la session).');
    dernierEnvoi = 0;
    envoyeCookie();          // pousse le cookie actuel aux robots avant de recharger
    setTimeout(function () { location.reload(); }, 1500);
    return true;
  }

  function surveilleExpiree() {
    if (!document.body) return;
    // 1) texte page entière (regex large : « Votre session a expiré » passe)
    var hit = /session\s*(a\s+)?expir|connexion\s*(a\s+)?expir/i.test(document.body.innerText || '');
    // 2) sinon : message dans une modale seulement (les listings affichent des
    //    « enchère expirée » dans des tableaux : on ne recharge PAS pour ça)
    if (!hit) {
      var modales = document.querySelectorAll(
        '[role=dialog], dialog, [class*="modal"], [class*="overlay"]');
      for (var i = 0; i < modales.length; i++) {
        if (modales[i].offsetParent === null) continue;
        if (/expir/i.test(modales[i].innerText || '')) { hit = true; break; }
      }
    }
    if (!hit) return;
    rechargerPage('« expirée » affiché à l écran');
  }

  // --- état local (captcha / session) ---------------------------------------
  function surveille() {
    GM_xmlhttpRequest({
      method: 'GET', url: LOCAL + '/etat', timeout: 5000,
      onload: function (r) {
        var etat;
        try { etat = JSON.parse(r.responseText); } catch (e) { return; }
        var capP = etat.captcha && etat.captcha.packs;
        var capV = etat.captcha && etat.captcha.vente;
        if (capP || capV) {
          titre(PREFIX_CAPTCHA);
          bip();
          notification('WikiMasters — captcha requis',
            (capP ? 'Ouverture de packs' : 'Mise en vente') +
            ' en pause : résous la vérification sur le site, les robots repartent seuls.');
          if (capP && capP !== dernierCapPacks) {
            dernierCapPacks = capP;       // un seul flux paquet par épisode
            fluxPaquet(capP);
          } else {
            envoyeCookie();
          }
        } else if (etat.session && etat.session.ko) {
          titre(PREFIX_SESSION);
          notification('WikiMasters — session expirée',
            'Les robots voient un 401. Reconnecte-toi sur le site ; le cookie partira seul.');
          envoyeCookie();
        }
      },
      onerror: function () { /* écouteur absent : demarre_tout pas lancé ? */ },
      ontimeout: function () { /* idem : silencieux */ }
    });
  }

  // --- envoi du cookie frais (v2.7) --------------------------------------------
  // Cause racine du bug constaté 07-08/12 (zéro POST /cookie pendant des
  // journées) : l'ancienne version ne tirait le cookie QUE des en-têtes
  // Set-Cookie d'une réponse du site — or le serveur ne renvoie Set-Cookie que
  // dans l'étroite fenêtre où il rafraîchit lui-même la session ; tout le reste
  // du temps la réponse n'en contient pas → return silencieux → jamais d'envoi.
  // FIX : le cookie session est lu EN DIRECT dans document.cookie (vérifié
  // non-httpOnly côté site le 08/12/2026, moz_cookies isHttpOnly=0) — c'est le
  // client Supabase de la page qui le réécrit à chaque refresh, il est à jour.
  function lireCookiesDocument() {
    var out = [];
    try {
      var morceaux = String(document.cookie || '').split(';');
      for (var i = 0; i < morceaux.length; i++) {
        var item = morceaux[i];
        if (!item) continue;
        var pos = item.indexOf('=');
        if (pos <= 0) continue;
        var nom = item.slice(0, pos).trim();
        var valeur = item.slice(pos + 1).trim();
        if (nom.indexOf('sb-') === 0 && valeur) out.push({ name: nom, value: valeur });
      }
    } catch (e) { /* document.cookie indisponible : le fallback fera le travail */ }
    return out;
  }

  function cookiesDepuisHeaders(headers) {
    return (headers || '')
      .split(/\r?\n/)
      .filter(function (l) { return /^set-cookie:/i.test(l); })
      .map(function (l) {
        var paire = l.replace(/^set-cookie:\s*/i, '').split(';')[0].split('=');
        return { name: paire.shift().trim(), value: paire.join('=') };
      })
      .filter(function (c) { return c.name.indexOf('sb-') === 0 && c.value; });
  }

  function posteCookie(cookies, source) {
    dernierEnvoi = Date.now();       // le throttle n'est armé que par un VRAI envoi
    GM_xmlhttpRequest({
      method: 'POST', url: LOCAL + '/cookie', timeout: 30000,
      headers: { 'Content-Type': 'application/json' },
      data: JSON.stringify({ cookies: cookies }),
      onload: function (r2) {
        console.info('[WM-garde] cookie envoyé (' + source + ', ' + cookies.length
          + ' morceau(x)) →', r2.status, r2.responseText.slice(0, 80));
      },
      onerror: function () { console.warn('[WM-garde] écouteur local injoignable'); }
    });
  }

  function envoyeCookie() {
    var maintenant = Date.now();
    if (maintenant - dernierEnvoi < SEND_MIN * 60 * 1000) return;
    // 1) source principale : document.cookie (à jour, non-httpOnly vérifié)
    var cookies = lireCookiesDocument();
    if (cookies.length) { posteCookie(cookies, 'document.cookie'); return; }
    // 2) fallback (cookie httpOnly un jour) : GET de la page courante via GM
    //    puis Set-Cookie de la réponse. dernierEnvoi n'est PAS écrit ici : un
    //    essai qui ne trouve rien ne doit pas bloquer l'essai suivant.
    GM_xmlhttpRequest({
      method: 'GET', url: location.origin + '/', timeout: 15000,
      onload: function (r) {
        var viaHeaders = cookiesDepuisHeaders(r.responseHeaders);
        if (!viaHeaders.length) {
          console.info('[WM-garde] aucun cookie lisible (document.cookie vide,'
            + ' pas de Set-Cookie dans la page) : pas d envoi');
          return;
        }
        posteCookie(viaHeaders, 'Set-Cookie (page)');
      },
      onerror: function () { console.warn('[WM-garde] site injoignable pour le fallback cookie'); }
    });
  }

  // --- garde-session (v1 conservée, durci v2.6) -------------------------------
  function ping() {
    fetch(URL_PING, { credentials: 'include', headers: { 'Accept': 'application/json' } })
      .then(function (r) {
        if (r.status === 401 || r.status === 403) {
          titre(PREFIX_SESSION);
          notification('WikiMasters — session expirée',
            'Cookie refusé (' + r.status + '). Reconnecte-toi sur le site.');
          // signal dur : re-vérification immédiate, puis RECHARGEMENT si confirmé
          // (le reload ré-authentifie via le cookie Supabase ; un 401 isolé
          // peut être transitoire, on ne recharge pas sur un seul)
          setTimeout(function () {
            fetch(URL_PING, { credentials: 'include', headers: { 'Accept': 'application/json' } })
              .then(function (r2) {
                if (r2.status === 401 || r2.status === 403) {
                  rechargerPage('401 confirmé au ping');
                }
              }).catch(function () { /* réseau : pas une session morte */ });
          }, 4000);
          envoyeCookie();
        }
        // les autres statuts (5xx, etc.) ne sont pas une session morte
      })
      .catch(function () { /* réseau coupé : pas une session expirée */ });
  }

  setInterval(ping, PING_MIN * 60 * 1000);
  ping();
  setInterval(surveille, POLL_S * 1000);
  surveille();
  setTimeout(envoyeCookie, ENVOI_CHARGEMENT_S * 1000);   // envoi au chargement (v2.7)
  setInterval(envoyeCookie, HEURE_MIN * 60 * 1000);   // envoi préventif toutes les 15 min
  setInterval(surveilleExpiree, 12000);               // « expirée » → reload (v2.6)
  surveilleExpiree();
  // diagnostic capture (v2.7) : 10 s après le chargement, une entrée « __boot__ »
  // part vers l écouteur. xhr_captures.jsonl la contient = la chaîne
  // userscript→écouteur marche. Absente = v2.7 pas installée ou écouteur éteint.
  setTimeout(function () {
    fileCapture.push({ ts: new Date().toISOString(), url: '__boot__', st: 0,
                       req: 'v2.7 page chargée', rep: String(location.pathname).slice(0, 100) });
    viderCapture();
  }, 10000);

  // --- panneau des logs de la nuit -------------------------------------------
  function voirLogs() {
    GM_xmlhttpRequest({
      method: 'GET', url: LOCAL + '/logs?heures=12', timeout: 8000,
      onload: function (r) {
        var evts;
        try { evts = JSON.parse(r.responseText); } catch (e) { return; }
        var old = document.getElementById('wm-garde-logs');
        if (old) old.remove();
        var div = document.createElement('div');
        div.id = 'wm-garde-logs';
        div.style.cssText = 'position:fixed;top:12px;right:12px;z-index:99999;'
          + 'max-width:440px;max-height:70vh;overflow:auto;background:#111;color:#eee;'
          + 'font:12px/1.6 monospace;padding:10px 12px;border-radius:8px;'
          + 'box-shadow:0 4px 16px rgba(0,0,0,.5)';
        var h = document.createElement('div');
        h.innerHTML = '<b>Événements 12 h — captcha / session / paquets</b> '
          + '(plus récent en haut) — <a href="#" id="wm-garde-fermer" style="color:#8cf">fermer</a>';
        div.appendChild(h);
        if (!evts.length) {
          div.appendChild(document.createTextNode('Aucun événement sur la période : nuit calme.'));
        }
        evts.forEach(function (e) {
          var l = document.createElement('div');
          var d = new Date(e.ts);
          l.textContent = d.toLocaleTimeString() + ' — ' + e.event
            + (e.detail ? ' — ' + e.detail : '');
          div.appendChild(l);
        });
        document.body.appendChild(div);
        document.getElementById('wm-garde-fermer').onclick = function (ev) {
          ev.preventDefault(); div.remove();
        };
      },
      onerror: function () {
        notification('WikiMasters — logs', 'Écouteur local injoignable (recoit_cookie.py éteint ?)');
      }
    });
  }

  // test manuel : icône Tampermonkey → "WM : tester le flux paquet"
  // (ouvre un VRAI paquet, ~coût normal d un paquet, sans captcha préalable)
  try {
    GM_registerMenuCommand('WM : tester le flux paquet maintenant', function () {
      dernierCapPacks = null;
      fluxPaquet('test-manuel');
    });
    GM_registerMenuCommand('WM : voir les logs de la nuit (captcha/session)', voirLogs);
  } catch (e) { /* menu indisponible : le flux automatique reste actif */ }
})();
