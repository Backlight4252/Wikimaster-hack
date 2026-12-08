"""Dashboard HTML WikiMasters v4 : page fixe + valeurs rafraichies toutes les 5 s
via JSONP (aucun rechargement de page, scroll conserve). Sections expliquees,
snipes calcules en direct, flux notifications. Lecture seule. S'arrete apres
12 h ou si stop.txt existe."""
import json
import os
import subprocess
import time
from datetime import datetime, timezone

from wiki_api import connect_db, estimate_card, gain_realise, lire_solde

DOSSIER = os.path.dirname(os.path.abspath(__file__))
# PAS de os.chdir a l'import : il remettait le cwd du processus importateur
# (suite de tests) sur ce dossier et faisait ecrire ses fichiers relatifs
# dans la production (blacklist.txt supprime 2 fois le 07/12/2026). Le chdir
# utile au runtime est fait dans main(), uniquement quand on est vraiment
# le dashboard lance.
ROBOTS = ("analyse_marche.py", "packs_auto.py", "ventes_auto.py", "sniper.py", "tresorie.py")
NOMS = {"analyse_marche.py": "Analyse marche", "packs_auto.py": "Packs",
        "ventes_auto.py": "Ventes", "sniper.py": "Sniper (veille par défaut)",
        "tresorie.py": "Trésorerie (observation par défaut)"}
MAX_VIE = 12 * 3600

CSS = """
:root{--bg:#10161b;--surface:#172026;--surface-2:#1d272e;--line:rgba(159,178,172,.13);--line-2:rgba(159,178,172,.24);
--txt:#e9edeb;--mut:#9fb2ac;--faint:#6d807a;--or:#e6b551;--or-soft:rgba(230,181,81,.12);--link:#7fb3ff;
--up:#31c46f;--up-soft:rgba(49,196,111,.13);--dn:#ef6a6a;--dn-soft:rgba(239,106,106,.12);
--serif:Georgia,'Times New Roman',serif;--sans:'Segoe UI',system-ui,-apple-system,'Helvetica Neue',sans-serif;
--mono:'Cascadia Mono','Cascadia Code',ui-monospace,'SF Mono',Consolas,monospace}
*{box-sizing:border-box;margin:0;padding:0}
html{color-scheme:dark;scrollbar-color:#2e3c42 #10161b}
body{background:var(--bg);color:var(--txt);font-family:var(--sans);font-size:14px;padding:26px 18px;font-variant-numeric:tabular-nums}
:focus-visible{outline:2px solid var(--link);outline-offset:2px;border-radius:4px}
button{touch-action:manipulation}
@media(prefers-reduced-motion:reduce){*{animation-duration:1ms!important;animation-iteration-count:1!important;transition-duration:1ms!important}}
.wrap{max-width:1080px;margin:0 auto}
h1{font-family:var(--serif);font-size:24px;font-weight:700;letter-spacing:.2px}
h1 .w{color:var(--or);font-style:italic}
.sub{color:var(--mut);font-size:12.5px;margin-top:4px}
.pill{display:inline-flex;align-items:center;gap:8px;padding:7px 16px;border-radius:999px;font-weight:600;font-size:13px}
.pill.ok{background:var(--up-soft);color:var(--up);border:1px solid rgba(49,196,111,.4)}
.pill.bad{background:var(--dn-soft);color:var(--dn);border:1px solid rgba(239,106,106,.4)}
.pill b{width:9px;height:9px;border-radius:50%;background:currentColor;animation:pulse 1.6s infinite}
@keyframes pulse{0%{box-shadow:0 0 0 0 currentColor}70%{box-shadow:0 0 0 9px transparent}100%{box-shadow:0 0 0 0 transparent}}
.card{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:16px 18px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:13px;margin-top:16px}
.kpi .v{font-family:var(--serif);font-size:26px;font-weight:700;color:var(--or)}
.kpi .l{color:var(--mut);font-size:11px;text-transform:uppercase;letter-spacing:1.2px;margin-bottom:6px}
.kpi .d{color:var(--mut);font-size:12px;margin-top:5px;line-height:1.45}
h2{display:flex;align-items:baseline;gap:10px;font-family:var(--serif);font-size:17px;font-weight:600;margin:30px 0 4px}
h2::after{content:'';flex:1;border-bottom:1px solid var(--line);transform:translateY(-4px)}
.exp{color:var(--faint);font-size:12px;margin-bottom:10px;line-height:1.5;max-width:76ch}
.robot{display:flex;align-items:center;gap:13px;background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:11px 15px;margin-bottom:9px}
.robot .dot{width:10px;height:10px;border-radius:50%;animation:pulse 1.8s infinite;flex-shrink:0}
.robot .nm{font-weight:600;min-width:140px}.robot .st{font-size:12px;min-width:170px;color:var(--mut)}
.robot .lg{color:var(--mut);font-size:12px;font-family:var(--mono);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:1;min-width:0}
.twrap{overflow-x:auto;-webkit-overflow-scrolling:touch}
table{width:100%;border-collapse:collapse;background:var(--surface);border-radius:12px;overflow:hidden}
th{text-align:left;color:var(--faint);font-size:10.5px;text-transform:uppercase;letter-spacing:1px;padding:10px 12px;border-bottom:1px solid var(--line-2)}
td{padding:9px 12px;border-bottom:1px solid var(--line);font-size:13.5px}
tr:last-child td{border-bottom:none}
td.num{text-align:right;font-family:var(--mono)}
code{background:var(--surface-2);border:1px solid var(--line);border-radius:5px;padding:2px 7px;color:var(--or);font-family:var(--mono)}
.badge{display:inline-block;padding:2px 9px;border-radius:6px;font-size:11px;font-weight:700}
.r-C{background:rgba(154,165,160,.16);color:#b8c2bd}.r-PC{background:rgba(88,166,255,.15);color:#7cb8ff}
.r-R{background:rgba(63,214,140,.14);color:#8fe9bc}.r-SR{background:rgba(176,108,255,.17);color:#c9a0ff}
.r-UR{background:rgba(255,140,66,.16);color:#ffa76b}.r-L{background:linear-gradient(135deg,rgba(230,181,81,.26),rgba(230,181,81,.08));color:#f0c66b}
.bar{height:18px;background:linear-gradient(90deg,#b98a2e,var(--or));border-radius:5px;min-width:3px}
.barrow{display:flex;align-items:center;gap:10px;margin-bottom:7px;font-size:12.5px}
.barrow .d{color:var(--mut);min-width:74px}.barrow .n{min-width:64px;text-align:right;font-weight:600;font-family:var(--mono)}
.console{background:var(--surface-2);border:1px solid var(--line);border-radius:12px;padding:12px 14px;font-family:var(--mono);font-size:12px;color:#d8cdb0}
.console div{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.snipe{display:flex;flex-wrap:wrap;gap:12px;align-items:center;background:var(--or-soft);border:1px solid rgba(230,181,81,.35);border-radius:12px;padding:10px 15px;margin-bottom:8px;font-size:13.5px}
.legend{display:flex;flex-wrap:wrap;gap:14px;margin-top:8px}
.legend span{font-size:11.5px;color:var(--mut)}
.legend i{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:5px}
.leg2{display:flex;flex-wrap:wrap;gap:8px;margin-top:6px}
.empty{background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:22px 18px;text-align:center;color:var(--mut);font-size:13px;line-height:1.6}
.foot{color:var(--faint);font-size:11.5px;margin-top:26px;text-align:center;line-height:1.6;border-top:1px solid var(--line);padding-top:14px}
@media(max-width:480px){.robot{flex-wrap:wrap}.robot .nm,.robot .st{min-width:0}}"""

JS = """
var RAR = {C:'r-C', PC:'r-PC', R:'r-R', SR:'r-SR', L:'r-L', UR:'r-UR'};
function e(t){return String(t === null || t === undefined ? '' : t)
  .replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}
function badge(r){return '<span class="badge ' + (RAR[r] || 'r-C') + '">' + e(r) + '</span>';}
function vide(msg){return '<div class="empty">' + msg + '</div>';}
function maj(d){
  document.getElementById('gen').textContent =
    'Généré le ' + d.gen + ' · rafraîchi toutes les 5 s · 100% local · heures des robots en UTC';
  var p = document.getElementById('pill');
  p.className = 'pill ' + (d.ok ? 'ok' : 'bad');
  p.innerHTML = '<b></b> ' + (d.ok ? 'Lanceur EN MARCHE' : 'Lanceur ARRÊTÉ');
  document.getElementById('etat').textContent = d.etat;
  var k = document.getElementById('kpis'); k.innerHTML = '';
  d.kpis.forEach(function(x){
    k.innerHTML += '<div class="card kpi"><div class="l">' + e(x.l) +
      '</div><div class="v">' + e(x.v) + '</div><div class="d">' + e(x.d) + '</div></div>';});
  var ev = document.getElementById('ever');
  if (!d.ever){
    ev.innerHTML = vide('Pas encore de snapshot — la chaîne écrira le premier à son prochain passage (ou lance python stats_ever.py).');
  } else {
    var x = d.ever;
    ev.innerHTML = '<div class="grid">' +
      '<div class="card kpi"><div class="l">🃏 Cartes tirées</div><div class="v">' + e(x.tirees) +
      '</div><div class="d">depuis le début (packs)</div></div>' +
      '<div class="card kpi"><div class="l">🏷️ Cartes vendues</div><div class="v">' + e(x.vendues) +
      '</div><div class="d">confirmées serveur</div></div>' +
      '<div class="card kpi"><div class="l">💰 Gain net</div><div class="v">' + (x.gain_net > 0 ? '+' : '') + e(x.gain_net) +
      ' wb</div><div class="d">wb gagnés − wb dépensés</div></div>' +
      '<div class="card kpi"><div class="l">💎 Patrimoine</div><div class="v">' + e(x.patrimoine) +
      ' wb</div><div class="d">collection estimée — sans bot : 100 wb</div></div></div>' +
      '<div class="sub" style="margin-top:6px">Snapshot du ' + e(x.jour) + ' · solde actuel ' + e(x.solde) +
      ' wb · gain net = ×' + (x.gain_net / 100).toFixed(1) + ' le solde de départ sans bot</div>';
  }
  document.getElementById('robots').innerHTML = d.robots.length ? d.robots.map(function(r){
    return '<div class="robot"><span class="dot" style="background:' + r.dot +
      ';color:' + r.dot + '"></span><span class="nm">' + e(r.nm) +
      '</span><span class="st">' + e(r.st) + ' · il y a ' + e(r.age) +
      ' min</span><span class="lg">' + e(r.lg) + '</span></div>';}).join('')
    : vide('Aucun robot configuré.');
  var s = document.getElementById('snipes');
  s.innerHTML = d.snipes.length ? d.snipes.map(function(x){
    return '<div class="snipe"><span class="badge ' + (RAR[x.rarity] || 'r-C') + '">' + e(x.rarity) +
      '</span><b>' + e(x.titre) + '</b><span>prix <b>' + e(x.prix) +
      '</b> wb</span><span>est <b>' + e(x.est) + '</b> wb</span><span>fin dans <b>' + e(x.reste) +
      ' min</b></span><span style="color:var(--mut)">' + e(x.source) + '</span></div>';}).join('')
    : vide('Aucune cible en ce moment — c’est rare, et le V2 n’achète pas encore : c’est une veille, rien ne s’achète tout seul.');
  var pr = document.getElementById('props');
  if (d.props.length){
    var rows = d.props.map(function(x){
      return '<tr><td>' + e(x.titre) + '</td><td>' + badge(x.rar) + '</td><td class="num">' + e(x.est) +
        '</td><td class="num">' + e(x.conf) + '</td><td class="num"><b>' + e(x.prix) + ' wb</b></td><td class="num">' + e(x.dur) +
        ' min</td><td class="num">' + e(x.score) + '</td><td><code>ok ' + e(x.prefix) + '</code></td></tr>';}).join('');
    pr.innerHTML = '<div class="twrap"><table><thead><tr><th scope="col">Carte</th><th scope="col">Rareté</th><th scope="col" class="num">Estimation</th><th scope="col" class="num">Confiance</th>' +
      '<th scope="col" class="num">Prix départ</th><th scope="col" class="num">Durée</th><th scope="col" class="num">Score</th><th scope="col">Action</th></tr></thead><tbody>' + rows + '</tbody></table></div>' +
      (d.histst ? '<div class="sub" style="margin-top:6px">Historique : ' + e(d.histst) + '</div>' : '');
  } else {
    pr.innerHTML = vide('Aucune proposition en attente — la file se remplit seule ' +
      'quand une carte atteint assez de confiance (conf ≥ 0.4).' +
      (d.histst ? ' Historique : ' + e(d.histst) : ''));
  }
  document.getElementById('notifs').innerHTML = d.notifs.length
    ? '<div class="console">' + d.notifs.map(function(l){return '<div>' + e(l) + '</div>';}).join('') + '</div>'
    : vide('Aucune notification récente.');
  var c = document.getElementById('chart');
  if (d.valhist.length){
    var mx = Math.max.apply(null, d.valhist.map(function(v){return v.t;})) || 1;
    c.innerHTML = '<div class="card">' + d.valhist.map(function(v){
      return '<div class="barrow"><span class="d">' + e(v.d) + '</span><div class="bar" style="width:' +
        Math.max(1, Math.round(96 * v.t / mx)) + '%"></div><span class="n">' + e(v.t) + ' wb</span></div>';}).join('') + '</div>';
  } else { c.innerHTML = vide('Pas encore d’historique — un point est enregistré à chaque scan de collection.'); }
  document.getElementById('watch').innerHTML = d.watch.length
    ? '<div class="leg2">' + d.watch.map(function(x){
        return '<span class="badge ' + (RAR[x.rar] || 'r-C') +
          '" style="margin:3px;padding:6px 11px;font-size:12px">' + e(x.titre) + ' · ' + e(x.est) + ' wb</span>';}).join('') + '</div>'
    : vide('Aucune carte proche du seuil.');
  document.getElementById('top').innerHTML = d.top.length
    ? '<div class="twrap"><table><thead><tr><th scope="col">Carte</th><th scope="col">Rareté</th><th scope="col" class="num">Estimation</th></tr></thead><tbody>' + d.top.map(function(x){
      return '<tr><td>' + e(x.titre) + '</td><td>' + badge(x.rar) + '</td><td class="num"><b>' + e(x.est) + ' wb</b></td></tr>';}).join('') + '</tbody></table></div>'
    : vide('Aucune carte analysée pour l’instant.');
  document.getElementById('log').innerHTML = d.log.map(function(l){return '<div>' + e(l) + '</div>';}).join('');
}
function charger(){
  var s = document.createElement('script');
  s.src = 'dashboard_data.js?x=' + Date.now();
  document.body.appendChild(s);
  setTimeout(function(){ if (s.parentNode) s.parentNode.removeChild(s); }, 4500);
}
charger();
setInterval(charger, 5000);"""


def vivant(pid):
    try:
        out = subprocess.run(["tasklist", "/FI", "PID eq " + str(pid)],
                             capture_output=True, text=True,
                             creationflags=subprocess.CREATE_NO_WINDOW).stdout.lower()
        return "python" in out
    except Exception:
        return True


def etat_lanceur():
    try:
        with open("demarre.lock") as f:
            pid = int(f.read().strip())
    except Exception:
        return "ARRETE — double-clic sur le raccourci WikiMasters pour relancer", False
    if vivant(pid):
        return "EN MARCHE (pid " + str(pid) + ")", True
    return "MORT (pid " + str(pid) + " obsolete) — relance via le raccourci WikiMasters", False


def tail(fichier, n):
    try:
        lignes = open(fichier, encoding="utf-8", errors="replace").read().strip().splitlines()
        return lignes[-n:] if lignes else []
    except FileNotFoundError:
        return []


def collecter():
    etat, ok = etat_lanceur()
    robots = []
    for r in ROBOTS:
        log = r.replace(".py", ".log")
        try:
            age = (time.time() - os.path.getmtime(log)) / 60.0
        except OSError:
            age = 9999.0
        if age < 10:
            dot, st = "#31c46f", "actif"
        elif age < 60:
            dot, st = "#ffb02e", "au repos (pause normale)"
        else:
            dot, st = "#ff5d5d", "silencieux — verifier lanceur.log"
        lignes = tail(log, 1)
        robots.append({"nm": NOMS[r], "dot": dot, "st": st, "age": "{:.0f}".format(age),
                       "lg": lignes[0][:105] if lignes else "-"})
    pend, props, valhist, watch, top = 0, [], [], [], []
    ventes = ncart = pv_n = 0
    histst = ""
    snipes = []
    solde = {"val": None, "ts": None}
    gain = 0.0
    try:
        db = connect_db()
        solde = lire_solde(db)      # solde reel persiste par le panneau (ecrire_solde)
        gain = gain_realise(db)     # gain realise FIFO, calcul partage avec le panneau
        pend = db.execute("SELECT COUNT(*) FROM proposals WHERE status='pending'").fetchone()[0]
        props = db.execute("SELECT card_id, title, rarity, est, conf, base_price, duration_min, score "
                           "FROM proposals WHERE status='pending' ORDER BY score DESC LIMIT 8").fetchall()
        histst = ", ".join(s + "=" + str(n) for s, n in
                           db.execute("SELECT status, COUNT(*) FROM proposals GROUP BY status"))
        valhist = db.execute("SELECT snapshot_date, total, n_cards FROM collection_value_history "
                             "ORDER BY snapshot_date DESC LIMIT 7").fetchall()[::-1]
        watch = db.execute("SELECT title, rarity, est_now FROM collection_analytics "
                           "WHERE recommendation IN ('watch','sell') ORDER BY est_now DESC LIMIT 10").fetchall()
        top = db.execute("SELECT title, rarity, est_now FROM collection_analytics "
                         "ORDER BY est_now*copies DESC LIMIT 5").fetchall()
        ventes = db.execute("SELECT COUNT(*) FROM sales_cache").fetchone()[0]
        ncart = db.execute("SELECT COUNT(*) FROM collection_analytics").fetchone()[0]
        try:
            pv_n = db.execute("SELECT COUNT(*) FROM pageviews_history").fetchone()[0]
        except Exception:
            pv_n = 0
        now = datetime.now(timezone.utc)
        rows = db.execute("""SELECT card_id, rarity, is_shiny, base_amount, last_bid, end_at
            FROM auctions_seen WHERE status='active' AND end_at IS NOT NULL""").fetchall()
        for cid, rarity, shiny, base, last, end_at in rows:
            try:
                end = datetime.fromisoformat(str(end_at).replace("Z", "+00:00"))
            except Exception:
                continue
            reste = (end - now).total_seconds() / 60.0
            if not (0 < reste <= 15):
                continue
            ref = last or base or 0
            if ref <= 0:
                continue
            est = estimate_card(db, cid, rarity, bool(shiny))
            if est["source"] == "floor" or est["source"].startswith("market"):
                continue
            if est["confidence"] < 0.35:
                continue
            if ref < 0.5 * est["estimate"]:
                row = db.execute("SELECT title FROM collection_analytics WHERE card_id=?", (cid,)).fetchone()
                snipes.append({"rarity": rarity, "titre": (row[0] if row else cid[:8]),
                               "prix": ref, "est": est["estimate"],
                               "reste": "{:.1f}".format(reste), "source": est["source"]})
        snipes.sort(key=lambda x: float(x["reste"]))
        try:
            ever = db.execute("SELECT jour, tirees, vendues, wb_ventes, wb_achats,"
                              " gain_net, solde, patrimoine FROM stats_ever"
                              " ORDER BY jour DESC LIMIT 1").fetchone()
        except Exception:
            ever = None
        db.close()
    except Exception as ex:
        histst = type(ex).__name__ + " " + str(ex)[:60]
    notifs = [l.split("] ", 1)[-1] for l in tail("ventes_auto.log", 40) if "notification id=" in l]
    total = valhist[-1][1] if valhist else 0.0
    return {
        "gen": datetime.now().strftime("%d/%m/%Y %H:%M:%S"), "ok": ok, "etat": etat,
        "kpis": [
            {"e": "💰", "l": "Valeur collection (wb)", "v": total,
             "d": "Valeur estimée de la collection (ventes réelles + hedonique + marché)"},
            {"e": "🪙", "l": "Solde réel (wb)", "v": (solde["val"] if solde["val"] is not None else "—"),
             "d": "wb disponibles en jeu, persistés par le panneau"
                  + (" au " + solde["ts"][11:16] + " UTC" if solde["ts"] else "")
                  + " — distinct de la valeur collection"},
            {"e": "📈", "l": "Gain réalisé (wb)", "v": gain,
             "d": "Ventes FIFO moins coût d'acquisition ; les cartes de paquet (sans achat) comptent entières"},
            {"e": "🧾", "l": "Ventes en cache", "v": ventes,
             "d": "Ventes réelles observées sur le jeu — la matière première des estimations"},
            {"e": "📋", "l": "Propositions en attente", "v": pend,
             "d": "Ventes calculées par le robot : RIEN ne se liste avant ton ok"},
            {"e": "📈", "l": "Points pageviews", "v": pv_n,
             "d": "Historique de popularité Wikipédia — servira au modèle de prix v2"}],
        "robots": robots, "snipes": snipes,
        "props": [{"titre": p[1], "rar": p[2], "est": p[3], "conf": p[4], "prix": p[5],
                   "dur": p[6], "score": p[7], "prefix": p[0][:6]} for p in props],
        "histst": histst, "notifs": notifs[-6:],
        "valhist": [{"d": d[8:] + "/" + d[5:7], "t": t} for d, t, n in valhist],
        "watch": [{"titre": w[0], "rar": w[1], "est": w[2]} for w in watch],
        "top": [{"titre": t[0], "rar": t[1], "est": t[2]} for t in top],
        "ever": ({"jour": ever[0], "tirees": ever[1], "vendues": ever[2],
                  "wb_ventes": ever[3], "wb_achats": ever[4], "gain_net": ever[5],
                  "solde": ever[6], "patrimoine": ever[7]} if ever else None),
        "log": tail("lanceur.log", 6),
    }


SHELL = """<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>WikiMasters — Dashboard</title><style>__CSS__</style></head><body>
<div class="wrap">
<h1><span class="w">Wiki</span>Masters — tableau de bord</h1>
<div id="gen" class="sub"></div>
<div style="margin-top:12px"><span id="pill" class="pill bad"><b></b> …</span>
<span id="etat" class="sub"></span></div>
<div id="kpis" class="grid"></div>
<h2>Depuis toujours <span class="sub">(stats_ever.py — snapshot quotidien)</span></h2>
<div class="exp">Cumuls depuis le 1<sup>er</sup> lancement : cartes tirées des packs, cartes vendues,
gain net = wb gagnés − wb dépensés (confirmés serveur). Comparaison : sans bot, le solde resterait
figé à 100 wb et la collection ne grandirait pas. Le patrimoine inclut les cartes gardées.</div>
<div id="ever"></div>
<h2>Robots</h2>
<div class="exp">Pastille verte = a écrit il y a moins de 10 min (actif). Orange = pause normale
(attente de régénération des packs, boucle lente). Rouge = aucune écriture depuis 1 h : regarde
le journal du lanceur en bas de page. La ligne grise est la dernière action de chaque robot.</div>
<div class="legend"><span><i style="background:var(--up)"></i>actif &lt; 10 min</span>
<span><i style="background:var(--or)"></i>repos &lt; 1 h</span>
<span><i style="background:var(--dn)"></i>silencieux &gt; 1 h</span></div>
<div id="robots"></div>
<h2>Snipes en cours <span class="sub">(enchères finissant &lt; 15 min)</span></h2>
<div class="exp">Enchères sur le point de se terminer dont le prix actuel est sous 50% de
l'estimation fiable (ventes réelles ou modèle, jamais les médianes de rareté). Ce sont les
cibles du futur auto-bid V2 — le robot n'achète rien, c'est une veille. Vide = normal.</div>
<div id="snipes"></div>
<h2>Propositions de vente</h2>
<div class="exp">Le robot calcule prix de départ (min(estimation, meilleure offre du marché × 0.95))
et durée (selon la saturation du marché) pour chaque carte dont l'estimation est assez sûre (conf ≥ 0.4).
Pour lister une vente : copie le préfixe puis <code>python ventes_auto.py ok PRÉFIXE</code>.
Refuser : <code>non PRÉFIXE</code>. Rien ne part sans toi.</div>
<div id="props"></div>
<h2>Notifications récentes</h2>
<div class="exp">Événements du jeu : surenchères, ventes, etc. Détectées à chaque tick du robot ventes.</div>
<div id="notifs"></div>
<h2>Portefeuille <span class="sub">(7 derniers points)</span></h2>
<div class="exp">Valeur totale estimée jour par jour — la pente te dit si ta collection monte.</div>
<div id="chart"></div>
<h2>À surveiller</h2>
<div class="exp">Cartes sans proposition pour l'instant (confiance insuffisante) — elles entreront en file si leurs ventes se confirment.</div>
<div id="watch"></div>
<h2>Top 5 valeur</h2>
<div id="top"></div>
<h2>Journal du lanceur</h2>
<div class="exp">Démarrages, relances automatiques, arrêts, rotation des logs.</div>
<div id="log" class="console"></div>
<div class="foot">Auto-bid V2 : après la première vente réelle · bypass captcha : JAMAIS
(arrêt propre + vérification manuelle Firefox) · aucun POST sans ton ok<br>
Raccourcis : WikiMasters = tout lancer · Arret = tout couper · Redemarrer = après édition de script</div>
</div>
<script>__JS__</script>
</body></html>"""


def generer():
    payload = collecter()
    with open("dashboard_data.js", "w", encoding="utf-8") as f:
        f.write("maj(" + json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c") + ")")
    html = SHELL.replace("__CSS__", CSS).replace("__JS__", JS)
    with open("dashboard.html", "w", encoding="utf-8") as f:
        f.write(html)


def deja_lance():
    try:
        with open("dashboard.lock") as f:
            pid = int(f.read().strip())
    except Exception:
        return False
    return vivant(pid)


def tuer_precedent():
    try:
        with open("dashboard.lock") as f:
            pid = int(f.read().strip())
    except Exception:
        return
    try:
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    except Exception:
        pass
    try:
        os.remove("dashboard.lock")
    except OSError:
        pass


def main():
    os.chdir(DOSSIER)   # generer() ecrit dashboard_data.js/dashboard.html relatifs
    tuer_precedent()
    if deja_lance():
        generer()
        return
    with open("dashboard.lock", "w") as f:
        f.write(str(os.getpid()))
    t0 = time.time()
    try:
        while time.time() - t0 < MAX_VIE and not os.path.exists("stop.txt"):
            try:
                generer()
            except Exception:
                pass
            time.sleep(5)
    finally:
        try:
            os.remove("dashboard.lock")
        except OSError:
            pass


# Garde d'import obligatoire : sans elle, importer dashboard (suite de tests,
# outils) tue le dashboard de production via tuer_precedent() et bloque sur la
# boucle de main() (arrive le 07/12/2026 : suite de tests -> dashboard mort).
if __name__ == "__main__":
    main()
