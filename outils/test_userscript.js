/*
 * Harnais de régression de l'userscript Tampermonkey « garde-session » —
 * simule le navigateur (document, GM_xmlhttpRequest, fetch, XMLHttpRequest,
 * horloge, timers) et vérifie le CONTRAT « le cookie frais part tout seul
 * vers l'écouteur local 127.0.0.1:8766/cookie ».
 *
 * Usage : node outils/test_userscript.js docs/wikimasters_garde_session.user.js
 * Sortie : un point par assertion, code retour 1 si au moins un échec.
 * Aucun réseau réel : GM_xmlhttpRequest est un stub, les valeurs de cookie
 * sont factices (le vrai .env n'est jamais lu).
 *
 * Contrat testé (constat 07-08/12/2026 : zéro POST /cookie en 24 h) :
 *  S1  au chargement d'une page, avec un cookie frais dans document.cookie et
 *      AUCUN Set-Cookie renvoyé par le site → 1 POST /cookie part ;
 *  S2  périodiquement (tick préventif), un POST /cookie repart ;
 *  S3  si document.cookie ne donne rien (cookie httpOnly un jour), le script
 *      récupère les cookies via Set-Cookie d'un GET de page (GM) et POSTe ;
 *  S4  le payload est {"cookies":[{name,value},...]} : uniquement les sb-*
 *      (bruts, non décodés) ;
 *  S5  401 confirmé au ping → tentative d'envoi (chemin rechargerPage) ;
 *  S6  aucun envoi raté n'arme le throttle : dès qu'une source réapparaît,
 *      le POST part (pas de blocage 10 min par un essai vide).
 *  S7  (v2.9) le userscript ne POSTe JAMAIS /api/packs/open lui-même, même
 *      quand captcha.packs change dans /etat (flux re-POST retiré : blocage
 *      anti-bot 08-09/12 auto-entretenu) ; l'alerte captcha et le flux
 *      cookie restent.
 */
'use strict';
const fs = require('fs');

const fichier = process.argv[2];
if (!fichier) {
  console.error('usage : node outils/test_userscript.js <chemin userscript>');
  process.exit(2);
}
const code = fs.readFileSync(fichier, 'utf8');
const version = (code.match(/@version\s+(\S+)/) || [null, '?'])[1];
console.log('userscript testé : ' + fichier + ' (v' + version + ')\n');

// --- monde simulé : valeurs factices mais au format réel --------------------
const NOM0 = 'sb-cyrxjeppjqsxxjayfrur-auth-token.0';
const NOM1 = 'sb-cyrxjeppjqsxxjayfrur-auth-token.1';
const VAL0 = 'base64-eyJpc3MiOiJ0ZXN0Iiwic3VjIjpmYWxzZSwiYWNjZXNzX3Rva2VuIjoi' + 'A'.repeat(240);
const VAL1 = 'B'.repeat(240) + 'Lg==';
const COOKIE_DOC = NOM0 + '=' + VAL0 + '; ' + NOM1 + '=' + VAL1 + '; theme=clair';
const SET_COOKIE_PAGE =
  'Set-Cookie: ' + NOM0 + '=CHUNK_PAGE_0; Path=/; Secure; HttpOnly\r\n' +
  'Set-Cookie: ' + NOM1 + '=CHUNK_PAGE_1; Path=/; Secure; HttpOnly';

const reelSetTimeout = globalThis.setTimeout;   // pour attendre les microtâches
let dernierPayloadCookie = null;                // fixture pour le test de chaîne

let echecs = 0;
function check(ok, msg) {
  if (ok) console.log('  ✓ ' + msg);
  else { echecs++; console.log('  ✗ ' + msg); }
}
async function videMicrotaches() { await new Promise(r => reelSetTimeout(r, 0)); }

// Laisse une éventuelle boucle de retry « attendreSuccesPack → ouvrirPaquet »
// se manifester : on tick jusqu'à 12 fois le premier intervalle de 3 s actif
// (≈ 36 s simulées — seuil où l'ancien code relançait son POST packs/open).
// Après le fix v2.9 cet intervalle n'existe plus : le drain ne fait rien.
async function drainerBoucleRetry(h) {
  const ivl = h.intervalles.filter(x => x.ms === 3000 && x.actif !== false)[0];
  if (!ivl) return;
  for (let k = 0; k < 12; k++) {
    if (ivl.actif === false) return;
    await h.iv.tick({ ms: 3000, fn: ivl.fn });
  }
}

// Un scénario = un monde neuf (stubs + horloge simulée + éval du script).
async function scenario(titre, opts, fn) {
  console.log(titre);
  const timeouts = [];      // {fn, ms}
  const intervalles = [];   // {fn, ms}
  const appelsGM = [];      // tous les appels GM_xmlhttpRequest
  const postsCookie = [];   // ceux vers /cookie
  let simNow = 1750000000000;

  const VraiDate = Date;
  globalThis.Date = class extends VraiDate {
    static now() { return simNow; }
    constructor(...a) { a.length ? super(...a) : super(simNow); }
  };
  globalThis.setTimeout = (fn2, ms) => { timeouts.push({ fn: fn2, ms: ms || 0 }); return timeouts.length; };
  globalThis.clearTimeout = () => {};
  globalThis.setInterval = (fn2, ms) => { intervalles.push({ fn: fn2, ms: ms, actif: true }); return intervalles.length; };
  globalThis.clearInterval = (id) => {  // réaliste : l'intervalle clearé ne tick plus
    const x = intervalles[id - 1];
    if (x) x.actif = false;
  };
  globalThis.Notification = undefined;          // notifications indispo : silencieux
  globalThis.document = {
    title: 'WikiMasters', body: null,           // body null : surveilleExpiree() sort
    cookie: opts.cookieDoc !== undefined ? opts.cookieDoc : COOKIE_DOC,
    querySelectorAll: () => [], createElement: () => ({ style: {} }),
    getElementById: () => null,
  };
  globalThis.location = {
    origin: 'https://www.wiki-masters.com', pathname: '/marketplace', reload() {},
  };
  globalThis.window = { scrollBy() {} };
  globalThis.XMLHttpRequest = function () {};
  globalThis.XMLHttpRequest.prototype = { open() {}, send() {}, addEventListener() {} };
  globalThis.fetch = opts.fetchImpl || function () {
    const st = opts.statutFetch || 200;
    return Promise.resolve({ status: st, ok: st < 400,
      text: () => Promise.resolve('{}'), clone() { return this; } });
  };
  globalThis.GM_registerMenuCommand = () => {};
  globalThis.GM_xmlhttpRequest = function (opt) {
    const url = String(opt.url);
    appelsGM.push({ method: opt.method, url: url, data: opt.data });
    if (url.indexOf('127.0.0.1:8766/cookie') !== -1) {
      postsCookie.push(appelsGM[appelsGM.length - 1]);
      dernierPayloadCookie = opt.data;
      if (opt.onload) opt.onload({ status: 200, responseText: '{"ok":true,"note":"env_mis_a_jour"}', responseHeaders: '' });
    } else if (url.indexOf('127.0.0.1:8766/xhr') !== -1) {
      if (opt.onload) opt.onload({ status: 200, responseText: '{"ok":true,"notees":1}', responseHeaders: '' });
    } else if (url.indexOf('127.0.0.1:8766/') !== -1) {
      // réponse /etat paramétrable (S7) : fonction évaluée à CHAQUE appel
      const reponseEtat = (typeof opts.etatReponse === 'function')
        ? opts.etatReponse(url)
        : (opts.etatReponse || '{"captcha":{"packs":null,"vente":null},"session":{"ko":false},"now":"x"}');
      if (opt.onload) opt.onload({ status: 200, responseText: reponseEtat, responseHeaders: '' });
    } else if (url === 'https://www.wiki-masters.com/') {
      if (opt.onload) opt.onload({ status: 200, responseText: '<html></html>', responseHeaders: opts.setCookiePage || '' });
    } else if (url.indexOf('/api/wikibidous') !== -1) {
      if (opt.onload) opt.onload({ status: 200, responseText: '{"solde":0}', responseHeaders: opts.setCookiePing || '' });
    } else {
      if (opt.onload) opt.onload({ status: 200, responseText: '', responseHeaders: '' });
    }
  };

  // eslint-disable-next-line no-eval
  eval(code);                       // le script s'installe (IIFE)
  await videMicrotaches();
  const iv = {
    parNom: (n) => intervalles.find(x => x.fn && x.fn.name === n),
    tick: async function (x) { if (x) { simNow += x.ms; x.fn(); } await videMicrotaches(); },
  };
  const harnais = {
    timeouts, intervalles, appelsGM, postsCookie,
    get simNow() { return simNow; },
    avance(v) { simNow += v; },
    timeoutsJusquA(maxMs) {
      const dues = [], restantes = [];
      timeouts.forEach(t => (t.ms <= maxMs ? dues : restantes).push(t));
      timeouts.length = 0; restantes.forEach(t => timeouts.push(t));
      dues.forEach(t => { simNow += t.ms; t.fn(); });
    },
    iv,
  };
  await fn(harnais);
  console.log('');
}

async function main() {
  // S1 — envoi au chargement (document.cookie frais, aucun Set-Cookie du site)
  await scenario('S1 — chargement de page : cookie lu dans document.cookie', {}, async (h) => {
    h.timeoutsJusquA(15000);          // 3 s = envoi au chargement ; 10 s = __boot__
    await videMicrotaches();
    check(h.postsCookie.length === 1,
      'un POST http://127.0.0.1:8766/cookie part au chargement (trouvé : ' + h.postsCookie.length + ')');
  });

  // S2 — périodicité : le tick préventif reposte (throttle 10 min respecté)
  await scenario('S2 — périodicité : repost périodique (throttle respecté)', {}, async (h) => {
    h.timeoutsJusquA(15000); await videMicrotaches();
    const n1 = h.postsCookie.length;
    await h.iv.tick(h.iv.parNom('envoyeCookie'));
    check(h.postsCookie.length === n1 + 1,
      'le tick préventif reposte le cookie (avant tick : ' + n1 + ', après : ' + h.postsCookie.length + ')');
  });

  // S3 — fallback httpOnly : Set-Cookie d'un GET de page exploité
  await scenario('S3 — fallback httpOnly : Set-Cookie du GET de page',
    { cookieDoc: '', setCookiePage: SET_COOKIE_PAGE }, async (h) => {
    h.timeoutsJusquA(15000); await videMicrotaches();
    check(h.postsCookie.length === 1,
      'sans document.cookie, le POST part quand même via Set-Cookie (trouvé : ' + h.postsCookie.length + ')');
    let data = null;
    try { data = JSON.parse(h.postsCookie[0].data || '{}'); } catch (e) { /* payload absent */ }
    const c = data && data.cookies;
    check(!!c && c.length === 2 && c[0].name === NOM0 && c[0].value === 'CHUNK_PAGE_0'
      && c[1].name === NOM1 && c[1].value === 'CHUNK_PAGE_1',
      'payload = valeurs Set-Cookie brutes, noms sb-* exacts');
  });

  // S4 — payload exact : uniquement les sb-*, valeurs brutes
  await scenario('S4 — payload exact (sb-* uniquement, valeurs brutes)', {}, async (h) => {
    h.timeoutsJusquA(15000); await videMicrotaches();
    let data = null;
    try { data = JSON.parse(h.postsCookie[0].data || '{}'); } catch (e) { /* payload absent */ }
    const c = data && data.cookies;
    check(!!c && c.length === 2
      && c[0].name === NOM0 && c[0].value === VAL0
      && c[1].name === NOM1 && c[1].value === VAL1,
      'les 2 morceaux sb-* partent avec leur valeur EXACTE de document.cookie');
    check(!c || c.every(x => String(x.name).indexOf('sb-') === 0),
      'aucun cookie non-sb- (theme exclu)');
  });

  // S5 — 401 confirmé au ping → tentative d'envoi (chemin rechargerPage)
  await scenario('S5 — 401 confirmé au ping → envoi tenté', { statutFetch: 401 }, async (h) => {
    h.timeoutsJusquA(15000); await videMicrotaches();
    check(h.postsCookie.length >= 1,
      'au moins un POST /cookie lors du 401 confirmé (trouvé : ' + h.postsCookie.length + ')');
  });

  // S6 — un essai sans source n'arme pas le throttle
  await scenario('S6 — essai sans source, puis cookie qui apparaît', { cookieDoc: '' }, async (h) => {
    h.timeoutsJusquA(15000); await videMicrotaches();
    check(h.postsCookie.length === 0,
      'aucune source de cookie → aucun POST (trouvé : ' + h.postsCookie.length + ')');
    globalThis.document.cookie = COOKIE_DOC;    // la session vient d'être restaurée
    await h.iv.tick(h.iv.parNom('envoyeCookie'));
    check(h.postsCookie.length === 1,
      'dès que le cookie existe, le POST suivant part (trouvé : ' + h.postsCookie.length + ')');
  });

  // S7 — v2.9 : le userscript ne POSTe JAMAIS /api/packs/open lui-même.
  // Bug caractérisé (08-09/12/2026) : le site est en blocage anti-bot
  // (403 human_verification_required) ; chaque 403 (robots OU clics manuels)
  // change captcha.packs dans GET /etat → l'ancien fluxPaquet re-POSTait
  // /api/packs/open 60 s plus tard (jusqu'à 8 retries) → le blocage
  // s'auto-entretenait et le widget Turnstile ne pouvait jamais aboutir.
  let packsEtat = null;                // état captcha.packs servi par /etat
  let postsPackOpen = 0;               // POST /api/packs/open émis par le script
  await scenario('S7 — captcha.packs change : AUCUN POST /api/packs/open (flux retiré v2.9)', {
    etatReponse: () => JSON.stringify({ captcha: { packs: packsEtat, vente: null },
      session: { ko: false }, now: 'x' }),
    fetchImpl: function (url) {
      if (String(url).indexOf('/api/packs/open') !== -1) {
        postsPackOpen++;
        return Promise.resolve({ status: 403, ok: false,
          text: () => Promise.resolve('{"error":"human_verification_required"}'),
          clone() { return this; } });
      }
      return Promise.resolve({ status: 200, ok: true,
        text: () => Promise.resolve('{}'), clone() { return this; } });
    },
  }, async (h) => {
    const ivSurveille = h.iv.parNom('surveille');
    check(!!ivSurveille, "l'intervalle surveille (/etat) existe toujours");
    await h.iv.tick(ivSurveille);            // état initial : packs null
    check(postsPackOpen === 0,
      'sans captcha.packs : aucun POST packs/open (trouvé : ' + postsPackOpen + ')');
    check(h.postsCookie.length === 0,
      'sans captcha.packs : aucun POST /cookie (trouvé : ' + h.postsCookie.length + ')');
    // épisode 1 : la stack enregistre un 403 (robots) → captcha.packs change
    packsEtat = '2026-12-08T22:47:00Z';
    await h.iv.tick(ivSurveille);
    await drainerBoucleRetry(h);             // laisse la vieille boucle se manifester
    check(postsPackOpen === 0,
      'captcha.packs change : AUCUN POST /api/packs/open (trouvé : ' + postsPackOpen + ')');
    check(h.postsCookie.length >= 1,
      'le flux cookie reste vivant pendant l épisode captcha (POST /cookie : '
      + h.postsCookie.length + ')');
    // épisode 2 : un nouveau 403 (robot ou clic manuel) → nouveau captcha.packs
    packsEtat = '2026-12-08T22:48:30Z';
    await h.iv.tick(ivSurveille);
    await drainerBoucleRetry(h);
    check(postsPackOpen === 0,
      'nouveau captcha.packs : toujours AUCUN POST /api/packs/open (trouvé : '
      + postsPackOpen + ')');
  });

  // fixture pour le test de chaîne python (POST réel vers la copie 8767)
  if (dernierPayloadCookie) {
    fs.writeFileSync(__dirname + '/_payload_fix_tmp.json', dernierPayloadCookie);
  }

  console.log('=== ' + (echecs ? echecs + ' ÉCHEC(S)' : 'TOUS LES CHECKS PASSENT') + ' (v' + version + ') ===');
  process.exit(echecs ? 1 : 0);
}

main().catch(e => { console.error(e); process.exit(2); });
