/* WikiPanneau — logique front. Aucune dépendance, un seul fetch d'état /5 s,
   rendu conditionnel (ne redessine que si les données ont changé). */
'use strict';

let tok = sessionStorage.tok || '', S = null, tab = 'port', brut = false, openLog = null;
let INFLIGHT = false, NETERR = 0, lastHash = null, initDit = false;

const $ = q => document.querySelector(q);
const TITRE = {port:'Portefeuille', val:'À valider', acc:'Acceptées — en file', ventes:'Ventes', logs:'Logs', sante:'Santé des robots'};
const RCOL = {C:'C', PC:'PC', R:'R', SR:'SR', UR:'UR', L:'L'};
const SEV = {sale_settled:'g', post_done:'g', pack_opened:'g', proposal_queued:'o', reprice_due:'o', waiting_regen:'o',
  listing_rejected:'r', human_verification_required:'r', drain_stopped_human_check:'r', session_failed:'r', session_expired:'r',
  http_error:'r', post_error:'r', pack_open_uncertain:'r', pack_open_bad_response:'r', dry_run_blocked_write:'o'};
const STATUT_CHIP = {refusee:'chip rd', expiree:'', error:'chip or', sold:'chip gr', listed:'chip or'};

/* ---------- outils ---------- */
function h(t){return String(t ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&#39;')}
function safeUrl(u){u = String(u ?? ''); return u.startsWith('https://') ? u : ''}
function n(x){return (x == null) ? '—' : Number(x).toLocaleString('fr-FR')}
function hdate(s){s = String(s ?? ''); return s.length >= 16 ? s.slice(8, 10) + '/' + s.slice(5, 7) + ' ' + s.slice(11, 16) : (s || '—')}
function rt(r){return '<span class="rt r-' + h(RCOL[r] || 'C') + '">' + h(r || '?') + '</span>'}
function ecart(){if (!S || !S.vu_at) return null; let ms = Date.now() - new Date(S.vu_at), m = Math.floor(ms / 6e4);
  if (m < 1) return 'à l’instant'; if (m < 60) return 'il y a ' + m + ' min';
  let hh = Math.floor(m / 60); if (hh < 24) return 'il y a ' + hh + ' h'; return 'il y a ' + Math.floor(hh / 24) + ' j'}
function deltaPort(){if (!S || !S.vu_total || !S.portfolio.total) return null; return S.portfolio.total - S.vu_total}

function toast(msg, kind, sub){
  let d = document.createElement('div');
  d.className = 'toast' + (kind ? ' ' + kind : '');
  d.innerHTML = msg + (sub ? '<div class="sub">' + h(sub) + '</div>' : '');
  $('#toasts').appendChild(d);
  setTimeout(() => d.remove(), 5200);
}

/* ---------- réseau ---------- */
async function post(p, b){
  let r = await fetch(p, {method:'POST', headers:{'X-Auth':tok, 'Content-Type':'application/json'}, body:JSON.stringify(b || {})});
  if (r.status == 401){out(); return {}}
  return r.json();
}
function out(){sessionStorage.clear(); location.reload()}

async function load(){
  if (INFLIGHT) return; INFLIGHT = true;
  try{
    let r = await fetch('/api/state', {headers:{'X-Auth':tok}});
    if (r.status == 401){out(); return}
    S = await r.json(); NETERR = 0;
    if (S.etat_initial){          // premier build apres redemarrage : ne pas
      if (!initDit){              // afficher des onglets a 0 comme si tout etait vide
        initDit = true;
        toast('⏳ Initialisation du panneau : première analyse en cours (~30 s). Les données arrivent.', 'ok');
      }
      return;
    }
    if (hash(S) !== lastHash){lastHash = hash(S); render()}
    else tick();
    restaureLog();
  }catch(e){
    if (!NETERR) NETERR = Math.floor(Date.now() / 1000);
    if (S) tick();
  }finally{INFLIGHT = false}
}
function hash(s){const c = {...s}; delete c.state_age_seconds; delete c.generated_at; return JSON.stringify(c)}

/* ---------- confirmation en deux clics ---------- */
function arm(btn, fn){
  let old = btn.textContent;
  if (btn.dataset.armed){
    btn.dataset.armed = ''; btn.classList.remove('armed'); btn.disabled = true;
    Promise.resolve(fn()).then(() => load());
  }else{
    btn.dataset.armed = '1'; btn.classList.add('armed'); btn.textContent = 'Confirmer ?';
    setTimeout(() => {btn.textContent = old; btn.classList.remove('armed'); delete btn.dataset.armed}, 2600);
  }
}
function busy(){return !!document.querySelector('.btn.armed,[data-armed="1"]')}

/* ---------- rendu ---------- */
function captchaBanner(){
  let hc = S.human_check || {};
  if (typeof hc === 'string') hc = {vente: hc};           // compat ancien format
  let url = safeUrl(S.captcha_url) || 'https://www.wiki-masters.com/marketplace';
  let b = '';
  if (hc.packs) {
    b += '<div class="banner captcha" role="alert" data-open="' + h(url) + '" title="Cliquer pour ouvrir le site">' +
      '<b>⚠ Vérification humaine — ouverture des packs</b>' +
      '<span>Détectée à ' + h(hc.packs) + ' — le robot ne peut plus ouvrir de paquets. Ouvre-en un toi-même sur le site ; la banderole s’efface dès qu’un paquet passe.</span>' +
      '<a class="btn gh" href="' + h(url) + '" target="_blank" data-stop>Ouvrir le site ↗</a></div>';
  }
  if (hc.vente) {
    b += '<div class="banner captcha" role="alert" data-open="' + h(url) + '" title="Cliquer pour ouvrir le site">' +
      '<b>⚠ Vérification humaine — mises en vente</b>' +
      '<span>Détectée à ' + h(hc.vente) + ' — les mises en vente sont en pause, tes propositions restent en file. Résous-la sur le site ; la banderole s’efface dès qu’une mise passe.</span>' +
      '<a class="btn gh" href="' + h(url) + '" target="_blank" data-stop>Résoudre maintenant ↗</a>' +
      '<button class="btn" data-captcha-ok>C’est résolu ✓</button></div>';
  }
  return b;
}
function sessionBanner(){
  if (!S.alerte_401 || S.alerte_401 < 20) return '';
  return '<div class="banner captcha" role="alert"><b>⚠ Session expirée — 401 × ' + S.alerte_401 + ' en 10 min</b>' +
    '<span>Le cookie a été refusé par le site. Rafraîchis le cookie (refresh_cookie.py) ou reconnecte-toi sur le site ; la banderole s’efface dès que ça remarche.</span>' +
    '<a class="btn gh" href="https://www.wiki-masters.com" target="_blank" data-stop>Ouvrir le site ↗</a>' +
    '<button class="btn" data-refresh-cookie>Relancer le refresh cookie</button></div>';
}
function timg(cid){let u = safeUrl((S.imgs || {})[cid]); return u ? '<img class="kpi-img" src="' + h(u) + '" loading="lazy" alt="">' : ''}
function fiab(conf){
  return conf >= 0.8 ? ['Excellente','gr',15] : conf >= 0.6 ? ['Bonne','gr',15]
       : conf >= 0.4 ? ['Moyenne','or',25] : ['Peu fiable','rd',25];
}

function topTable(rows, avecV){
  let thV = avecV
    ? '<th scope="col" class="num" title="Nombre de ventes réelles de cette carte sur les 14 derniers jours (source de confiance du prix)">Ventes 14 j</th>'
    : '<th scope="col" class="num" title="Potentiel /100 : 30% popularité Wikipédia + 20% qualité + 20% rareté + 20% liquidité + 10% tendance marché">Potentiel /100</th>';
  return '<div class="twrap"><table><thead><tr><th scope="col">Carte</th><th scope="col">Rareté</th><th scope="col" class="num">Est.</th><th scope="col" class="num">Copies</th>' + thV + '</tr></thead><tbody>' +
    rows.map(t => {
      let liq = (S.liq14 || {})[t[7]] || 0;
      let last = avecV
        ? '<td class="num"><span class="chip ' + (liq < 3 ? 'or' : 'gr') + '" title="ventes réelles en 14 jours : moins de 3 = estimation peu fiable">' + n(liq) + (liq < 3 ? ' ⚠' : '') + '</span></td>'
        : '<td class="num">' + n(t[5]) + '</td>';
      return '<tr><td>' + timg(t[7]) + '<b class="tclick" data-fiche="' + h(t[7]) + '">' + h(t[0]) + '</b>' + (t[2] ? ' <span class="shiny">✦</span>' : '') + '</td>' +
        '<td>' + rt(t[1]) + '</td><td class="num" style="color:var(--or)">' + n(t[3]) + '</td><td class="num">' + n(t[4]) + '</td>' + last + '</tr>';
    }).join('') + '</tbody></table></div>';
}

function hero(){
  let d = deltaPort();
  return '<div class="hero plate"><div><div class="lab">Valeur estimée du portefeuille</div>' +
    '<div class="big">' + n(S.portfolio.total) + ' <small>wb</small></div>' +
    (d == null ? '' : '<div class="delta ' + (d >= 0 ? 'up' : 'dn') + '">' + (d >= 0 ? '▲ +' : '▼ ') + n(Math.round(d)) +
      ' wb <span class="when">depuis ton dernier « marquer comme vu » (' + h(ecart()) + ')</span></div>') +
    '</div><div class="side"><button class="btn gh" data-act="vu">Marquer comme vu</button>' +
    '<div class="note">Fige la valeur actuelle : le delta mesure ensuite ton gain/perte depuis ce point.</div>' +
    '<div class="note" style="margin-top:4px">Gain réalisé (reventes − achats, pertes incluses ; cartes de paquets comptées au prix de vente entier) : <b style="color:' + (S.gain_realise >= 0 ? 'var(--up)' : 'var(--dn)') + '">' + (S.gain_realise >= 0 ? '+' : '') + n(S.gain_realise) + ' wb</b></div></div></div>';
}

function oppsStrip(){
  let o = S.opps || [];
  if (!o.length) return '';
  return '<div class="opps">' + o.map(x => {
    let flip = x.event == 'flip_opportunity';
    return '<div class="opp' + (flip ? ' flip' : '') + '"><b>' + (flip ? 'Flip' : 'Snipe') + '</b>' +
      '<span class="what" title="' + h(x.msg) + '">' + h(x.msg) + '</span></div>';
  }).join('') + '</div>';
}

function render(){
  if (!S) return;
  $('#nav').hidden = false; $('#main').hidden = false; $('#login').style.display = 'none';
  $('#bval').textContent = S.pending.length; $('#bacc').textContent = S.accepted.length; $('#bven').textContent = S.listings.length;
  $('#fwb').textContent = n(S.balance);
  document.title = (S.pending.length ? '(' + S.pending.length + ') ' : '') + 'WikiPanneau';
  document.querySelectorAll('nav a').forEach(a => {
    if (a.dataset.t === tab) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  });
  let m = $('#main');
  let top = '<div class="top"><div><h2>' + TITRE[tab] + '</h2>' +
    '<div class="sub">' + S.robots.filter(r => r.vivant).length + '/' + S.robots.length + ' robots actifs · maj auto 5 s</div>' +
    '<span class="note" id="fresh"></span></div>' +
    '<div class="pills"><div class="pill2"><div class="l">wb réels</div><div class="v">' + n(S.balance) + '</div></div>' +
    '<div class="pill2 or"><div class="l">estimé</div><div class="v">' + n(S.portfolio.total) + '</div></div>' +
    '<div class="pill2"><div class="l">cartes</div><div class="v">' + n(S.portfolio.n_cards) + '</div></div></div></div>';
  let human = captchaBanner() + sessionBanner();

  if (tab == 'port'){
    m.innerHTML = top + human + hero() + oppsStrip() +
      '<div class="sparkwrap"><div class="sparklab">Évolution (30 derniers jours)</div><canvas id="spark"></canvas></div>' +
      '<h3>Top valeurs <span class="hint">estimation × copies — prix fondé sur des ventes réelles, communes exclues ; chip orange = peu fiable (&lt; 3 ventes / 14 j)</span></h3>' +
      '<div class="panel">' + (S.top.length ? topTable(S.top, true) : '<div class="empty"><div class="sym">◇</div>Aucune carte avec une estimation basée sur des ventes réelles — le classement se remplira au fil des ventes.</div>') + '</div>' +
      '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:13px">' +
      '<div><h3>Top croissance <span class="hint">potentiel /100 le plus élevé — à garder</span></h3><div class="panel">' + (S.croissance.length ? topTable(S.croissance) : '<div class="empty">Pas encore assez de cartes liquides.</div>') + '</div></div>' +
      '<div><h3>À vendre en priorité <span class="hint">recommandation « vendre » du bot (potentiel &lt; 40, doublon, ou lot &lt; 10 wb)</span></h3><div class="panel">' + (S.essoufflees.length ? topTable(S.essoufflees) : '<div class="empty">Aucune carte recommandée à la vente — tout est conservé.</div>') + '</div></div>' +
      '<div><h3>À défausser <span class="hint">cartes sans intérêt (est ≤ 4 wb, rareté quasi invendable) — shiny et L/UR protégées ; défausse manuelle sur le site en attendant l\u2019automatisation</span></h3><div class="panel">' + (S.defaussables && S.defaussables.length ? topTable(S.defaussables) : '<div class="empty">Aucune carte à défausser.</div>') + '</div></div></div>' +
      '<div class="note"><b>Potentiel /100</b> = score du bot : 30 % popularité Wikipédia (vues 30 j) + 20 % qualité (Q-score) + 20 % rareté + 20 % liquidité + 10 % tendance du marché. Haut = garde, bas = vends.</div>';
    requestAnimationFrame(spark);
  }
  else if (tab == 'val'){
    m.innerHTML = top + human +
      '<div class="note" style="margin-bottom:14px">✓ <b>Accepter</b> = la carte rejoint la file, l’algo la listera au meilleur moment · ⚡ <b>Express</b> = mise en vente immédiate 10 min · ✗ <b>Non</b> = refus définitif (blacklist par ID, avec confirmation)</div>' +
      (S.pending.length ? '' : '<div class="empty panel" style="margin-top:14px"><div class="sym">✓</div>Rien à valider pour le moment.<br>Les nouvelles propositions arrivent ici automatiquement.</div>') +
      S.pending.map(p => { let f = fiab(p[5]); return '<div class="pcard"><div class="pc-h"><div class="ttl tclick" data-fiche="' + h(p[1]) + '">' + timg(p[1]) + h(p[2]) +
        ((p[3] == 'L' || (S.shiny_ids || {})[p[0]]) ? ' <span class="shiny">✦</span>' : '') + '</div>' +
        '<div class="det"><span class="rt r-' + h(RCOL[p[3]] || 'C') + '">' + h(p[3]) + '</span>' +
        '<span class="chip or">est ' + n(p[4]) + '</span>' +
        (p[10] ? '<span class="chip rd" title="Estimation peu fiable : moins de 5 ventes de référence sur 60 j ou prix trop dispersés — prix de départ abaissé de 10 %">⚠ peu fiable</span>' : '') +
        '<span class="chip ' + f[1] + '" title="Fiabilité de l\u2019estimation : volume de ventes × fraîcheur (7 j)">fiabilité ' + f[0] + '</span>' +
        '<span class="chip" title="Fourchette d\u2019estimation selon la fiabilité">fourchette ' + n(p[4] * (1 - f[2] / 100)) + '–' + n(p[4] * (1 + f[2] / 100)) + ' wb</span>' +
        '<span class="chip">départ ' + n(p[6]) + ' wb</span><span class="chip">durée ' + (p[7] ?? 60) + ' min</span>' +
        '<span class="chip gr">score ' + p[8] + '</span></div></div>' +
        '<div class="pc-a"><button class="btn pri" data-val="' + p[0] + '" data-act="ok" data-mode="defaut">✓ Accepter</button>' +
        '<button class="btn gh" data-val="' + p[0] + '" data-act="ok" data-mode="express">⚡ Express</button>' +
        '<button class="btn dg" data-val="' + p[0] + '" data-act="non">✗ Non</button></div></div>'; }).join('');
  }
  else if (tab == 'acc'){
    let rend = p => Math.round(((p[4] || 0) - p[6]) * 10) / 10;
    m.innerHTML = top + human +
      '<div class="note" style="margin-bottom:14px">Ordre de passage : <b>prio manuelle</b> (▲/▼) puis <b>gain prévu</b> (estimation − prix de départ ; pour les cartes tirées de paquets, valeur créée depuis l’acquisition). Drain : 3 cartes par tick (~6 min), max 5 enchères simultanées côté serveur.</div>' +
      '<div class="note" style="margin-bottom:10px"><span class="chip or" id="nxt">prochaine mise en vente au prochain tick (~6 min)</span></div>' +
      (S.accepted.length ? '' : '<div class="empty panel"><div class="sym">⏳</div>File vide — accepte des cartes dans « À valider ».</div>') +
      S.accepted.map((p, i) => { let f = fiab(p[5]); return '<div class="pcard queue"><div class="pc-h"><div class="ttl tclick" data-fiche="' + h(p[1]) + '">' + timg(p[1]) + h(p[2]) +
        ((p[3] == 'L' || (S.shiny_ids || {})[p[0]]) ? ' <span class="shiny">✦</span>' : '') + '</div>' +
        '<div class="det"><span class="chip" style="color:var(--up);font-weight:700">#' + (i + 1) + '</span>' +
        '<span class="rt r-' + h(RCOL[p[3]] || 'C') + '">' + h(p[3]) + '</span><span class="chip or">est ' + n(p[4]) + '</span>' +
        (p[11] ? '<span class="chip rd" title="Estimation peu fiable : moins de 5 ventes de référence sur 60 j ou prix trop dispersés — prix de départ abaissé de 10 %">⚠ peu fiable</span>' : '') +
        '<span class="chip ' + f[1] + '" title="Fiabilité de l\u2019estimation : volume de ventes × fraîcheur (7 j)">fiabilité ' + f[0] + '</span>' +
        '<span class="chip">départ ' + n(p[6]) + ' wb</span>' +
        '<span class="chip ' + (rend(p) >= 0 ? 'gr' : 'rd') + '">gain prévu ' + (rend(p) >= 0 ? '+' : '') + n(rend(p)) + ' wb</span>' +
        '<span class="chip">depuis ' + hdate(p[8]) + '</span>' +
        (p[9] > 0 ? '<span class="chip or">prio manuelle</span>' : '') + '</div></div>' +
        '<div class="pc-a"><button class="mini" data-ro="' + p[0] + '" data-dir="up" title="Passer en premier" aria-label="Monter la carte">▲</button>' +
        '<button class="mini" data-ro="' + p[0] + '" data-dir="down" title="Passer en dernier" aria-label="Descendre la carte">▼</button></div></div>'; }).join('');
  }
  else if (tab == 'ventes'){
    let b = S.bilan || [0, 0, 0];
    let eq = S.estim_qualite;
    let w7 = (eq && eq['7j']) ? Math.round(eq['7j'].wape * 100) : null;
    let w30 = (eq && eq['30j']) ? Math.round(eq['30j'].wape * 100) : null;
    m.innerHTML = top + human +
      '<div class="grid">' +
      '<div class="acard"><div class="l">Cartes vendues</div><p>' + b[0] + '</p><div class="note">enchères réglées (statut vendu)</div></div>' +
      '<div class="acard"><div class="l">Gain vs prix de départ</div><p style="color:' + (b[1] >= 0 ? 'var(--up)' : 'var(--dn)') + '">' + (b[1] >= 0 ? '+' : '') + n(Math.round(b[1] * 10) / 10) + ' wb</p><div class="note">ce que les ventes t’ont rapporté vs ton prix affiché</div></div>' +
      '<div class="acard"><div class="l">Gain vs estimation algo</div><p style="color:' + (b[2] >= 0 ? 'var(--up)' : 'var(--dn)') + '">' + (b[2] >= 0 ? '+' : '') + n(Math.round(b[2] * 10) / 10) + ' wb</p><div class="note">&gt; 0 : l’algo a sous-estimé, tu vends plus cher que prévu</div></div>' +
      '<div class="acard"><div class="l">Qualité de l’estimation</div><p>' + (w7 == null ? '—' : w7 + ' %') + '</p><div class="note">erreur moyenne (WAPE) estimation vs prix réel sur 7 j (' + ((eq && eq['7j']) ? eq['7j'].n : 0) + ' ventes) · 30 j : ' + (w30 == null ? '—' : w30 + ' %') + ' · bas = estimation fiable ; dès 25 ventes/30 j, le prix de départ se cale tout seul sur les ventes réelles (P35)</div></div></div>' +
      '<h3>Enchères en direct <span class="hint">image, prix de départ, prix actuel, début et fin — prix et offres rafraîchis toutes les ~20 s, compte à rebours à la seconde</span></h3>' +
      (S.auctions && S.auctions.length
        ? '<div class="panel"><div class="twrap"><table><thead><tr><th scope="col">Carte</th><th scope="col" class="num">Prix de départ</th><th scope="col" class="num">Prix actuel</th><th scope="col" class="num">Offres</th><th scope="col">Début</th><th scope="col">Fin</th><th scope="col"></th></tr></thead><tbody>' +
          S.auctions.map(a => {
            let end = a.end_at ? Math.round(Date.parse(a.end_at) / 1000) : null;
            let cur = (a.current_bid == null ? a.base_price : a.current_bid);
            let up = (a.current_bid != null && a.base_price != null && a.current_bid > a.base_price);
            let hist = (a.bids || []).slice().reverse().map(b =>
              '<div>' + hdate(b.ts) + ' — <b>' + (b.amt == null ? '?' : n(b.amt)) + ' wb</b> par ' + h(b.who) + '</div>').join('');
            return '<tr><td class="ttl tclick" data-fiche="' + h(a.card_id) + '">' + timg(a.card_id) + '<b>' + h(a.title || a.card_id) + '</b></td>' +
              '<td class="num">' + (a.base_price == null ? '—' : n(a.base_price) + ' wb') + '</td>' +
              '<td class="num"><b style="color:' + (up ? 'var(--up)' : 'inherit') + '">' + n(cur) + ' wb</b></td>' +
              '<td class="num">' + ((a.bids && a.bids.length)
                ? '<details class="bhist"><summary>' + a.bid_count + ' offre' + (a.bid_count > 1 ? 's' : '') + '</summary>' + hist + '</details>'
                : '0') + '</td>' +
              '<td>' + hdate(a.start_at) + '</td>' +
              '<td>' + hdate(a.end_at) + '<br><span class="cdown" data-end="' + (end ?? '') + '">—</span></td>' +
              '<td><button class="btn dg" data-sys="annuler" data-id="' + h(a.card_id) + '">Annuler</button> ' +
              '<button class="btn gh" data-sys="pas_vente" data-id="' + h(a.card_id) + '" data-aid="' + h(a.aid || '') + '" data-titre="' + h(a.title || '') + '" title="Suspend la vente : réversible, sans blacklist">⏸ Pause</button> ' +
              '<button class="btn dg" data-sys="jamais" data-id="' + h(a.card_id) + '" data-aid="' + h(a.aid || '') + '" data-titre="' + h(a.title || '') + '">🚫 Jamais</button></td></tr>';
          }).join('') + '</tbody></table></div></div>'
        : (S.listings.length
          ? '<div class="panel"><div class="twrap"><table><thead><tr><th scope="col">Carte</th><th scope="col" class="num">Estimation</th><th scope="col" class="num">Départ</th><th scope="col">Fin dans</th><th scope="col">Listée à</th><th scope="col"></th></tr></thead><tbody>' +
            S.listings.map(l => {
              let end = finEnchere(l);
              return '<tr><td class="ttl tclick" data-fiche="' + h(l[0]) + '">' + h(l[4]) + '</td>' +
                '<td class="num">' + (l[5] == null ? '—' : n(l[5]) + ' wb') + '</td><td class="num">' + n(l[1]) + ' wb</td>' +
                '<td class="num"><span class="cdown" data-end="' + (end ?? '') + '">—</span></td>' +
                '<td>' + hdate(l[3]) + '</td>' +
                '<td><button class="btn dg" data-sys="annuler" data-id="' + h(l[0]) + '">Annuler</button> ' +
                '<button class="btn gh" data-sys="pas_vente" data-id="' + h(l[0]) + '" data-titre="' + h(l[4]) + '" title="Suspend la vente : réversible, sans blacklist">⏸ Pause</button> ' +
                '<button class="btn dg" data-sys="jamais" data-id="' + h(l[0]) + '" data-titre="' + h(l[4]) + '">🚫 Jamais</button></td></tr>';
            }).join('') + '</tbody></table></div></div>'
          : '<div class="empty panel">Aucune enchère active — accepte des cartes dans « À valider », l’algo les liste dès qu’un slot se libère.</div>')) +
      (S.vente_stop && S.vente_stop.length
        ? '<h3>⏸ Vente suspendue <span class="hint">réversible — « ▶ Reprendre » remet la carte dans la liste de vente</span></h3>' +
          '<div class="panel"><div class="twrap"><table><thead><tr><th scope="col">Carte</th><th scope="col">Suspendue à</th><th scope="col"></th></tr></thead><tbody>' +
          S.vente_stop.map(v =>
            '<tr><td class="ttl">' + h(v[1] || v[0]) + '</td>' +
            '<td>' + hdate(v[2]) + '</td>' +
            '<td><button class="btn" data-sys="reprendre_vente" data-id="' + h(v[0]) + '">▶ Reprendre</button></td></tr>'
          ).join('') + '</tbody></table></div></div>'
        : '') +
      '<h3>Ventes terminées <span class="hint">25 dernières</span></h3>' +
      (S.vendues.length
        ? '<div class="panel"><div class="twrap"><table><thead><tr><th scope="col">Carte</th><th scope="col">Rareté</th><th scope="col" class="num">Départ</th><th scope="col" class="num">Vendu</th><th scope="col" class="num">Gain</th><th scope="col">À</th></tr></thead><tbody>' +
          S.vendues.map(v => {
            let g = (v[3] == null ? null : Math.round((v[4] - v[3]) * 10) / 10);
            return '<tr><td class="ttl tclick" data-fiche="' + h(v[0]) + '">' + h(v[1]) + '</td>' +
              '<td><span class="rt r-' + h(RCOL[v[2]] || 'C') + '">' + h(v[2]) + '</span></td>' +
              '<td class="num">' + (v[3] == null ? '—' : n(v[3]) + ' wb') + '</td><td class="num"><b>' + n(v[4]) + ' wb</b></td>' +
              '<td class="num" style="font-weight:700;color:' + (g == null ? 'var(--mut)' : (g >= 0 ? 'var(--up)' : 'var(--dn)')) + '">' + (g == null ? '—' : (g >= 0 ? '+' : '') + n(g)) + '</td>' +
              '<td>' + hdate(v[6]) + '</td></tr>';
          }).join('') + '</tbody></table></div></div>'
        : '<div class="empty panel">Aucune vente terminée pour l’instant — les enchères durent 10 à 30 min, le bilan se remplit dès la première vente.</div>') +
      notifsBlock() + decisionsBlock();
  }
  else if (tab == 'logs'){
    m.innerHTML = top + human +
      '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">' +
      '<span class="note">Chaque événement est traduit et expliqué.</span>' +
      '<div class="seg"><button class="' + (brut ? '' : 'on') + '" data-brut="0">Clair</button><button class="' + (brut ? 'on' : '') + '" data-brut="1">Brut</button></div></div>' +
      '<div class="panel">' + S.logs.map(l => brut
        ? '<div class="lg"><span class="t">' + l.ts + '</span><code>' + h(l.raw) + '</code></div>'
        : '<div class="lg"><span class="t">' + l.ts + '</span><span class="dot ' + (SEV[l.event] || '') + '"></span><span><b>' + h(l.trad) + '</b> <span class="evtag">(' + h(l.event) + ')</span>' + (l.det ? '<br><span class="evtag">' + h(l.det) + '</span>' : '') + '</span></div>').join('') + '</div>';
  }
  else if (tab == 'sante'){
    let grp = (titre, txt, liste) => '<h3>' + titre + ' <span class="hint">' + txt + '</span></h3>' +
      (liste.length ? '' : '<div class="empty panel">Aucun.</div>') +
      liste.map(r => '<div class="robot"><span class="pulse ' + (r.vivant ? 'ok' : 'ko') + '"></span><b>' + h(r.nom) + '</b>' +
        '<span class="chip">' + (r.type == 'continu' ? 'tourne en continu (tick ~6 min)' : (r.type == 'chaine' ? 'chaîne 6 h' : 'système')) + '</span>' +
        '<span style="color:var(--mut);font-size:12.5px">' + (r.age_min == null ? 'jamais lancé' : ('dernière activité il y a ' + r.age_min + ' min')) + (r.next_min != null ? (' · prochaine exécution dans ' + r.next_min + ' min') : '') + '</span>' +
        '<span style="margin-left:auto;display:flex;gap:6px;align-items:center">' +
        '<span style="font-size:12.5px;font-weight:700;color:' + (r.vivant ? 'var(--up)' : 'var(--dn)') + '">' + (r.vivant ? 'actif' : 'inactif') + '</span>' +
        '<button class="mini" data-robot="start" data-nom="' + h(r.nom) + '" title="Démarrer" aria-label="Démarrer ' + h(r.nom) + '">▶</button>' +
        '<button class="mini dg" data-robot="stop" data-nom="' + h(r.nom) + '" title="Arrêter (double clic = confirmer)" aria-label="Arrêter ' + h(r.nom) + '">⏹</button>' +
        '<button class="mini" data-robot="restart" data-nom="' + h(r.nom) + '" title="Redémarrer" aria-label="Redémarrer ' + h(r.nom) + '">↻</button>' +
        '<button class="mini" data-robot="log" data-nom="' + h(r.nom) + '" title="Voir le log" aria-label="Log de ' + h(r.nom) + '">📄 log</button></span>' +
        '<div class="rlog" id="rlog-' + h(r.nom) + '" hidden></div></div>').join('');
    m.innerHTML = top + human +
      '<div class="note" style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:2px 0 12px"><b>Actions globales :</b> ' +
      '<button class="btn gh" data-sys="relancer">▶ Tout allumer</button> <button class="btn dg" data-sys="stop">⏹ Tout arrêter</button> ' +
      '<button class="btn" data-sys="redemarrer">↻ Tout redémarrer</button> <button class="btn" data-sys="pack">Ouvrir un paquet</button>' +
      '<span class="hint" style="color:var(--faint);font-size:12px">arrêter = stop.txt, le panneau reste ouvert · redémarrer = tout relance, recharge la page après ~60 s</span></div>' +
      grp('Robots continus', 'tournent en permanence : analyse du marché, paquets, ventes', S.robots.filter(r => r.type == 'continu')) +
      grp('Chaîne 6 h', 'relancés toutes les 6 h par le lanceur : cookie, historique de prix, modèle, snipe', S.robots.filter(r => r.type == 'chaine')) +
      grp('Système', 'le lanceur supervise tout (watchdog ×3, rotation des logs)', S.robots.filter(r => r.type == 'systeme')) +
      '<div class="note">Pastille verte = activité il y a moins de 15 min — la chaîne 6 h est normale à « inactif » entre deux passages.</div>';
  }
  tick();
}

function notifsBlock(){
  let nn = S.notifs || [];
  return '<h3>Notifications du site <span class="hint">30 dernières — enchères gagnées, surenchéries, échanges…</span></h3>' +
    (nn.length
      ? '<div class="panel">' + nn.map(x => '<div class="lg"><span class="t">' + x.ts + '</span><span class="chip">' + h((x.type || '').split('_').slice(-2).join('_') || 'site') + '</span><span>' + h(x.msg) + '</span></div>').join('') + '</div>'
      : '<div class="empty panel">Aucune notification récente du site.</div>');
}
function decisionsBlock(){
  let d = S.decisions || [];
  return '<h3>Décisions récentes <span class="hint">refus, expirations, erreurs — traçabilité des propositions traitées</span></h3>' +
    (d.length
      ? '<div class="panel"><div class="twrap"><table><thead><tr><th scope="col">Carte</th><th scope="col">Statut</th><th scope="col" class="num">Prix départ</th><th scope="col">Décidé à</th></tr></thead><tbody>' +
        d.map(x => '<tr><td>' + h(x[0]) + '</td><td><span class="chip ' + (STATUT_CHIP[x[1]] || '') + '">' + h(x[1]) + '</span></td>' +
          '<td class="num">' + n(x[2]) + ' wb</td><td>' + hdate(x[3]) + '</td></tr>').join('') + '</tbody></table></div></div>'
      : '<div class="empty panel">Aucune décision enregistrée.</div>');
}

function finEnchere(l){
  try{
    let t0 = Date.parse(l[3]);
    if (isNaN(t0)) return null;
    return Math.round(t0 / 1000 + (l[2] || 10) * 60);
  }catch(e){return null}
}

/* ---------- tic 1 s : fraîcheur + comptes à rebours ---------- */
function tick(){
  let f = document.getElementById('fresh');
  if (f){
    if (NETERR) f.innerHTML = '<span style="color:var(--dn)">erreur réseau depuis ' + Math.floor(Date.now() / 1000 - NETERR) + ' s — données précédentes affichées' + (S && S.state_age_seconds != null ? ' (' + Math.round(S.state_age_seconds / 60) + ' min)' : '') + '</span>';
    else if (S && S.state_age_seconds != null){
      let age = S.state_age_seconds;
      let lbl = age < 5 ? 'à l’instant' : (age < 90 ? 'il y a ' + Math.round(age) + ' s' : 'il y a ' + Math.round(age / 60) + ' min');
      f.innerHTML = 'données du ' + hdate(S.generated_at) + ' UTC · ' + lbl + (age > 120 ? ' · <span style="color:var(--dn)">périmées</span>' : '');
    }
  }
  let e = document.getElementById('nxt');
  if (e && S){
    if (!S.next_free_epoch) e.textContent = 'prochaine mise en vente au prochain tick (~6 min)';
    else{
      let s = Math.max(0, Math.round(S.next_free_epoch - Date.now() / 1000));
      e.textContent = s > 0 ? ('prochaine mise en vente dans ' + Math.floor(s / 60) + ' min ' + String(s % 60).padStart(2, '0') + ' s') : 'au prochain tick (~6 min)';
    }
  }
  document.querySelectorAll('.cdown[data-end]').forEach(el => {
    let end = +el.dataset.end;
    if (!end){el.textContent = '—'; return}
    let s = end - Date.now() / 1000;
    if (s <= 0){el.textContent = 'terminée'; el.style.color = 'var(--faint)'; return}
    el.textContent = s >= 3600 ? Math.floor(s / 3600) + ' h ' + Math.floor(s % 3600 / 60) + ' min'
      : Math.floor(s / 60) + ':' + String(Math.floor(s % 60)).padStart(2, '0');
    el.style.color = s < 120 ? 'var(--dn)' : (s < 300 ? 'var(--or)' : '');
  });
}
setInterval(tick, 1000);

/* ---------- graphiques ---------- */
let SPK = null;
function drawSpark(hi){
  let c = document.getElementById('spark'); if (!c || !S) return;
  let dpr = window.devicePixelRatio || 1;
  let fl = t => t.length > 10 ? t.slice(8, 10) + '/' + t.slice(5, 7) + ' ' + t.slice(11, 16) : t.slice(5);
  let w = c.clientWidth, ht = 170;
  c.width = w * dpr; c.height = ht * dpr;
  let x = c.getContext('2d'); x.scale(dpr, dpr); x.clearRect(0, 0, w, ht);
  let pts = S.portfolio.hist.filter(p => p[1] != null).map(p => ({t:p[0], v:p[1]}));
  if (!pts.length){
    x.fillStyle = '#9fb2ac'; x.font = '12px Consolas,monospace';
    x.fillText('Pas encore de données : un point horaire est enregistré à chaque scan de collection.', 14, ht / 2); return;
  }
  let vs = pts.map(p => p.v), mn = Math.min(...vs), mx = Math.max(...vs), pad = (mx - mn) * 0.15 || 1; mn -= pad; mx += pad;
  let px = i => 34 + (w - 48) * i / Math.max(pts.length - 1, 1), py = v => ht - 24 - (ht - 40) * (v - mn) / (mx - mn);
  SPK = {pts, px, py};
  x.fillStyle = '#9fb2ac'; x.font = '10px Consolas,monospace';
  x.fillText(n(Math.round(mx - pad)) + ' wb', 4, 10); x.fillText(n(Math.round(mn + pad)) + ' wb', 4, ht - 14);
  x.fillText(fl(pts[0].t), px(0) - 8, ht - 6);
  if (pts.length > 1) x.fillText(fl(pts[pts.length - 1].t), w - 40, ht - 6);
  let gr = x.createLinearGradient(0, 0, 0, ht);
  gr.addColorStop(0, 'rgba(230,181,81,.26)'); gr.addColorStop(1, 'rgba(230,181,81,0)');
  if (pts.length > 1){
    x.beginPath(); x.moveTo(px(0), py(pts[0].v)); pts.forEach((p, i) => x.lineTo(px(i), py(p.v)));
    x.lineTo(px(pts.length - 1), ht - 20); x.lineTo(px(0), ht - 20); x.closePath(); x.fillStyle = gr; x.fill();
    x.beginPath(); pts.forEach((p, i) => i ? x.lineTo(px(i), py(p.v)) : x.moveTo(px(i), py(p.v)));
    x.strokeStyle = '#e6b551'; x.lineWidth = 2.2; x.lineJoin = 'round'; x.stroke();
  }
  pts.forEach((p, i) => {x.beginPath(); x.arc(px(i), py(p.v), 3.2, 0, 7); x.fillStyle = '#f0c66b'; x.fill()});
  if (hi != null && pts[hi]){
    let p = pts[hi], X = px(hi), Y = py(p.v);
    x.strokeStyle = 'rgba(255,255,255,.25)'; x.beginPath(); x.moveTo(X, 8); x.lineTo(X, ht - 22); x.stroke();
    x.beginPath(); x.arc(X, Y, 4.4, 0, 7); x.fillStyle = '#fff'; x.fill();
    let lbl = fl(p.t) + ' · ' + n(Math.round(p.v)) + ' wb'; x.font = '11px Consolas,monospace';
    let tw = x.measureText(lbl).width + 14, tx = Math.min(Math.max(X - tw / 2, 4), w - tw - 4);
    if (x.roundRect){
      x.fillStyle = 'rgba(13,18,22,.94)'; x.strokeStyle = 'rgba(159,178,172,.3)';
      x.beginPath(); x.roundRect(tx, 4, tw, 20, 6); x.fill(); x.stroke();
    }
    x.fillStyle = '#eef2ee'; x.fillText(lbl, tx + 7, 18);
  }
}
function spark(){
  drawSpark(null);
  let c = document.getElementById('spark'); if (!c) return;
  c.onmousemove = e => {
    if (!SPK) return;
    let r = c.getBoundingClientRect(), mx = e.clientX - r.left, best = 0, bd = 1e9;
    SPK.pts.forEach((p, i) => {let d = Math.abs(SPK.px(i) - mx); if (d < bd){bd = d; best = i}});
    drawSpark(best);
  };
  c.onmouseleave = () => drawSpark(null);
}
function fchart(c, sales){
  let cv = document.getElementById('fchart'); if (!cv) return;
  let dpr = window.devicePixelRatio || 1;
  let w = cv.clientWidth || 600, ht = 120;
  cv.width = w * dpr; cv.height = ht * dpr;
  let x = cv.getContext('2d'); x.scale(dpr, dpr); x.clearRect(0, 0, w, ht);
  let pts = (sales || []).map(s => ({t:new Date(s[1]).getTime(), p:s[0]})).filter(p => p.p != null && p.t).sort((a, b) => a.t - b.t);
  let hb = (c.hist || []).filter(r => r[0] == 'weekly' && r[2] != null).map(r => ({t:new Date(r[1]).getTime(), p:r[2]}));
  let all = pts.concat(hb);
  if (all.length < 2){
    x.fillStyle = '#9fb2ac'; x.font = '12px Consolas,monospace';
    x.fillText('Pas encore d’historique — la sonde price-history le remplira.', 12, ht / 2); return;
  }
  let mn = Math.min(...all.map(p => p.p)), mx = Math.max(...all.map(p => p.p)), pad = (mx - mn) * 0.15 || 1; mn -= pad; mx += pad;
  let t0 = all[0].t, t1 = all[all.length - 1].t || t0 + 1;
  let px = t => 12 + (w - 24) * (t - t0) / (t1 - t0), py = v => ht - 14 - (ht - 26) * (v - mn) / (mx - mn);
  if (hb.length > 1){
    x.beginPath(); hb.forEach((p, i) => i ? x.lineTo(px(p.t), py(p.p)) : x.moveTo(px(p.t), py(p.p)));
    x.strokeStyle = 'rgba(230,181,81,.5)'; x.lineWidth = 1.6; x.stroke();
  }
  if (pts.length){
    x.beginPath(); pts.forEach((p, i) => i ? x.lineTo(px(p.t), py(p.p)) : x.moveTo(px(p.t), py(p.p)));
    x.strokeStyle = '#e6b551'; x.lineWidth = 2.2; x.stroke();
    pts.forEach(p => {x.beginPath(); x.arc(px(p.t), py(p.p), 2.8, 0, 7); x.fillStyle = '#f0c66b'; x.fill()});
  }
  x.fillStyle = '#9fb2ac'; x.font = '10px Consolas,monospace';
  x.fillText(n(Math.round(mx - pad)) + ' wb', 4, 10); x.fillText(n(Math.round(mn + pad)) + ' wb', 4, ht - 2);
}

/* ---------- actions ---------- */
function captchaOk(ev){
  ev.stopPropagation();
  post('/api/action', {type:'captcha_ok'}).then(j => {if (j.err) toast(h(j.err), 'err'); else toast('Confirmé : les mises en vente reprennent au prochain tick du robot.', 'ok'); load()});
}
function sysAct(btn, type, id){
  arm(btn, () => post('/api/action', {type:type, id:id,
      aid: btn.dataset.aid || undefined, titre: btn.dataset.titre || undefined}).then(j => {
    if (j.err) toast(h(j.err), 'err');
    else if (j.ok && j.cartes) toast(h(j.ok), 'ok', j.cartes.join(' | '));
    else if (j.ok) toast(h(j.ok), 'ok');
  }));
}
function val(btn, id, action, mode){
  if (action == 'non'){
    arm(btn, () => post('/api/validate', {id:id, action:action, mode:mode}).then(j => {
      toast(j.err ? h(j.err) : 'Carte refusée et blacklistée définitivement.', j.err ? 'err' : 'ok');
    }));
    return;
  }
  btn.disabled = true;
  post('/api/validate', {id:id, action:action, mode:mode}).then(j => {
    if (j.err) toast(h(j.err) + (j.detail ? ' — ' + j.detail : ''), 'err');
    else toast(j.mode == 'express' ? 'Mise en vente express envoyée (10 min).' : 'Carte acceptée : mise en file.', 'ok');
    load();
  });
}

/* ---------- fiche carte ---------- */
async function fiche(id){
  let c;
  try{
    let r = await fetch('/api/card/' + id, {headers:{'X-Auth':tok}});
    if (r.status == 401){out(); return}
    c = await r.json();
  }catch(e){
    toast('Fiche indisponible : le serveur met à jour l’index des cartes (réessaie dans quelques secondes).', 'err');
    return;
  }
  if (c.err){toast(h(c.err), 'err'); return}
  let m = c.meta || {};
  let sum = '';
  try{
    if (m.wt){
      let wr = await fetch('https://fr.wikipedia.org/api/rest_v1/page/summary/' + encodeURIComponent(m.wt), {headers:{'Accept':'application/json'}});
      if (wr.ok){let wj = await wr.json(); sum = wj.extract || ''}
    }
  }catch(e){}
  m.img = safeUrl(m.img); m.wiki = safeUrl(m.wiki);
  let img = m.img ? '<img class="fimg" src="' + h(m.img) + '" alt="Image de la carte">' : '<div class="fimg ph">?</div>';
  function row(l, v){return v == null ? '' : '<div class="frow"><span>' + l + '</span><span>' + v + '</span></div>'}
  let det = '';
  det += row('Estimation actuelle', c.est == null ? '' : '<b style="color:var(--or)">' + n(c.est) + ' wb</b>');
  det += row('Potentiel de croissance', c.pot == null ? '' : n(c.pot) + '/100');
  det += row('Recommandation du bot', c.reco ? h(c.reco) : '—');
  det += row('Exemplaires en collection', n(c.copies));
  det += row('Vues Wikipédia (30 j)', n(c.pv ?? m.pv));
  det += row('Score de qualité (Q-Score)', n(c.q ?? m.q));
  if (m.atk != null || m.df != null) det += row('Attaque / Défense', (m.atk ?? '—') + ' / ' + (m.df ?? '—'));
  let wk = (c.hist || []).filter(x => x[0] == 'weekly' && x[2] != null);
  let last = wk[wk.length - 1], prev = wk[wk.length - 2];
  let varpct = (last && prev && prev[2]) ? Math.round((last[2] - prev[2]) / prev[2] * 1000) / 10 : null;
  let lo = wk.length ? Math.min.apply(null, wk.map(x => x[3])) : null;
  let hi = wk.length ? Math.max.apply(null, wk.map(x => x[4])) : null;
  let nv = wk.length ? wk.reduce((a, x) => a + (x[5] || 0), 0) : 0;
  let sales = (c.sales || []);
  let slist = sales.length
    ? '<div class="fsec">Dernières ventes réelles</div>' + sales.map(s =>
        '<div class="frow"><span>' + (s[1] || '').slice(0, 16).replace('T', ' ') + '</span><span style="color:var(--up)">' + n(s[0]) + ' wb' + (s[2] ? ' <span class="evtag">' + h(s[2]) + '</span>' : '') + '</span></div>').join('')
    : '<div class="note">Aucune vente enregistrée pour cette carte.</div>';
  let wiki = m.wiki ? '<a href="' + h(m.wiki) + '" target="_blank" rel="noopener">Article Wikipédia ↗</a>' : '';
  let old = document.querySelector('dialog.fbox'); if (old) old.remove();
  let d = document.createElement('dialog');
  d.className = 'fbox';
  d.innerHTML = '<div class="finner"><button class="fclose" data-close="1" aria-label="Fermer la fiche">✕</button>' +
    '<div class="fcolimg">' + img + ((m.atk != null || m.df != null) ? '<div class="fad"><span>ATK <b>' + n(m.atk) + '</b></span><span>DEF <b>' + n(m.df) + '</b></span></div>' : '') + '</div>' +
    '<div class="fbody"><h2>' + h(c.title) + (c.shiny ? ' <span class="shiny">✦ shiny</span>' : '') + '</h2>' + wiki +
    '<div class="ftabs"><button class="fbtn on" data-ftab="det">Détails</button><button class="fbtn" data-ftab="mar">Marché</button></div>' +
    '<div id="fpane-det"><div class="fstats">' + rt(c.rarity) + '<span class="chip">' + n(c.copies) + ' exemplaire' + (c.copies > 1 ? 's' : '') + '</span></div>' + det +
    (sum ? '<div class="fsum">' + h(sum) + '</div>' : '') + '</div>' +
    '<div id="fpane-mar" hidden><div class="fmar">' +
    '<div><div class="l">Moyenne semaine</div><div class="v" style="color:var(--or)">' + (last ? n(last[2]) + ' wb' : '—') + '</div></div>' +
    '<div><div class="l">Variation</div><div class="v" style="color:' + (varpct == null ? 'var(--mut)' : (varpct >= 0 ? 'var(--up)' : 'var(--dn)')) + '">' + (varpct == null ? '—' : (varpct >= 0 ? '+' : '') + varpct + ' %') + '</div></div>' +
    '<div><div class="l">Plus bas</div><div class="v">' + (lo == null ? '—' : n(lo)) + '</div></div>' +
    '<div><div class="l">Plus haut</div><div class="v">' + (hi == null ? '—' : n(hi)) + '</div></div>' +
    '<div><div class="l">Ventes</div><div class="v">' + n(nv) + '</div></div></div>' +
    '<div class="fsec">Évolution des prix</div><div class="sparkwrap" style="padding:10px"><canvas id="fchart"></canvas></div>' +
    slist + '</div></div></div>';
  d.addEventListener('click', e => {
    if (e.target === d || e.target.closest('[data-close]')){d.close(); return}
    let tb = e.target.closest('[data-ftab]');
    if (tb){
      d.querySelectorAll('[data-ftab]').forEach(b => b.classList.toggle('on', b === tb));
      d.querySelector('#fpane-det').hidden = tb.dataset.ftab != 'det';
      d.querySelector('#fpane-mar').hidden = tb.dataset.ftab != 'mar';
      if (tb.dataset.ftab == 'mar') fchart(c, sales);
    }
  });
  d.addEventListener('close', () => d.remove());
  document.body.appendChild(d);
  d.showModal();
  if (sum) fchart(c, sales);
}

/* ---------- log robot (restauration entre rendus) ---------- */
function restaureLog(){
  if (!openLog) return;
  let p = document.getElementById('rlog-' + openLog);
  if (!p){openLog = null; return}
  p.hidden = false;
  post('/api/action', {type:'robot_log', robot:openLog}).then(j => {
    p.textContent = (j.fichier ? j.fichier + '\n' : '') + ((j.lignes || []).join('\n') || '(vide)');
  });
}

/* ---------- événements ---------- */
document.querySelectorAll('nav a').forEach(a => a.addEventListener('click', e => {e.preventDefault(); tab = a.dataset.t; render()}));

document.addEventListener('click', function(e){
  let el;
  if ((el = e.target.closest('[data-fiche]'))){fiche(el.dataset.fiche); return}
  if (e.target.closest('[data-captcha-ok]')){captchaOk(e); return}
  if (e.target.closest('[data-refresh-cookie]')){
    let b = e.target.closest('[data-refresh-cookie]');
    b.disabled = true; b.textContent = 'Rafraîchissement…';
    post('/api/action', {type:'refresh_cookie'}).then(j => {
      if (j.err){
        b.disabled = false; b.textContent = 'Relancer le refresh cookie';
        toast(h(j.err), 'err');
      } else {
        b.textContent = '✓ Cookie rafraîchi';
        toast('Cookie rafraîchi — les robots le reprennent dans ~1 min, la banderole s’efface dès que les 401 s’arrêtent.', 'ok');
      }
    });
    return;
  }
  if ((el = e.target.closest('[data-brut]'))){brut = el.dataset.brut == '1'; render(); return}
  if ((el = e.target.closest('[data-act="vu"]'))){
    el.disabled = true;
    post('/api/action', {type:'vu'}).then(j => {toast(j.err ? h(j.err) : 'Valeur figée : le delta repart de ce point.', j.err ? 'err' : 'ok'); load()});
    return;
  }
  if ((el = e.target.closest('[data-ro]'))){
    el.disabled = true;
    post('/api/reorder', {id:+el.dataset.ro, dir:el.dataset.dir}).then(() => load()); return;
  }
  if ((el = e.target.closest('[data-robot]'))){
    let nom = el.dataset.nom, typ = el.dataset.robot;
    if (typ == 'log'){
      let p = document.getElementById('rlog-' + nom);
      openLog = p.hidden ? nom : null;
      if (p.hidden){p.hidden = false; p.textContent = 'chargement…';
        post('/api/action', {type:'robot_log', robot:nom}).then(j => {p.textContent = (j.fichier ? j.fichier + '\n' : '') + ((j.lignes || []).join('\n') || '(vide)')});
      }else p.hidden = true;
      return;
    }
    if (typ == 'start' || typ == 'restart'){
      el.disabled = true;
      post('/api/action', {type:'robot_' + typ, robot:nom}).then(j => {if (j.err) toast(h(j.err), 'err'); else toast(j.ok ? h(j.ok) : nom + ' relancé', 'ok'); load()});
      return;
    }
    arm(el, () => post('/api/action', {type:'robot_stop', robot:nom}));
    return;
  }
  if ((el = e.target.closest('[data-val]'))){val(el, +el.dataset.val, el.dataset.act, el.dataset.mode); return}
  if ((el = e.target.closest('[data-sys]'))){sysAct(el, el.dataset.sys, el.dataset.id); return}
  if ((el = e.target.closest('[data-open]')) && el.classList.contains('banner')){window.open(el.dataset.open, '_blank'); return}
});

document.addEventListener('visibilitychange', () => {if (document.visibilityState == 'visible') load()});
window.addEventListener('resize', () => {if (tab == 'port') spark()});

/* ---------- connexion ---------- */
$('#loginform').addEventListener('submit', async e => {
  e.preventDefault();
  let r = await fetch('/api/login', {method:'POST', body:JSON.stringify({pin:$('#pin').value})});
  let j = await r.json();
  if (j.ok){
    tok = j.tok; sessionStorage.tok = tok;
    if (j.pin_defaut){
      $('#lerr').textContent = 'PIN par défaut : mets PANEL_PIN dans .env';
      setTimeout(boot, 1800);
    }else boot();
  }else{
    $('#lerr').textContent = 'Mauvais PIN';
    $('#pin').value = ''; $('#pin').focus();
  }
});

function boot(){
  $('#login').style.display = 'none';
  $('#nav').hidden = false; $('#main').hidden = false;
  if (!S) $('#main').innerHTML = '<div class="empty panel">Chargement des données… le premier build peut prendre jusqu’à 40 s (le serveur interroge le site).</div>';
  load();
  setInterval(() => {if (!document.hidden && !busy()) load()}, 5000);
}
if (tok) boot();
