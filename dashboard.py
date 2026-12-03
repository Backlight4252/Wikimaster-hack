"""Dashboard HTML WikiMasters v3 : page fixe + valeurs rafraichies toutes les 5 s
via JSONP (aucun rechargement de page, scroll conserve). Sections expliquees,
snipes calcules en direct, flux notifications. Lecture seule. S'arrete apres
12 h ou si stop.txt existe."""
import json
import os
import subprocess
import time
from datetime import datetime, timezone

from wiki_api import connect_db, estimate_card, gain_realise, libelle_source, lire_solde

DOSSIER = os.path.dirname(os.path.abspath(__file__))
os.chdir(DOSSIER)
ROBOTS = ("analyse_marche.py", "packs_auto.py", "ventes_auto.py", "sniper.py", "tresorie.py")
NOMS = {"analyse_marche.py": "Analyse marche", "packs_auto.py": "Packs",
        "ventes_auto.py": "Ventes", "sniper.py": "Sniper (veille par défaut)",
        "tresorie.py": "Trésorerie (observation par défaut)"}
MAX_VIE = 12 * 3600

CSS = """
:root{--bg:#0b1220;--card:rgba(19,28,46,.75);--line:rgba(120,150,200,.18);--txt:#e6edf7;--mut:#8ba0bd;--acc:#31c46f;--ok:#31c46f;--warn:#f5a524;--bad:#ff5d5d}
*{box-sizing:border-box;margin:0;padding:0}
body{background:radial-gradient(1200px 600px at 80% -10%,rgba(123,92,255,.18),transparent),
     radial-gradient(900px 500px at -10% 110%,rgba(76,201,240,.14),transparent),#0b1220;
     color:var(--txt);font-family:'Segoe UI',system-ui,sans-serif;padding:26px 18px}
.wrap{max-width:1060px;margin:0 auto}
h1{font-size:27px;background:linear-gradient(90deg,#e6edf7,#7ce8a8,#31c46f);-webkit-background-clip:text;background-clip:text;color:transparent}
.sub{color:var(--mut);font-size:12.5px;margin-top:4px}
.pill{display:inline-flex;align-items:center;gap:8px;padding:7px 16px;border-radius:999px;font-weight:600;font-size:13px}
.pill.ok{background:rgba(46,207,127,.12);color:var(--ok);border:1px solid rgba(46,207,127,.4)}
.pill.bad{background:rgba(255,93,93,.12);color:var(--bad);border:1px solid rgba(255,93,93,.4)}
.pill b{width:9px;height:9px;border-radius:50%;background:currentColor;animation:pulse 1.6s infinite}
@keyframes pulse{0%{box-shadow:0 0 0 0 currentColor}70%{box-shadow:0 0 0 9px transparent}100%{box-shadow:0 0 0 0 transparent}}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:14px;margin-top:16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:16px 18px;backdrop-filter:blur(6px);transition:transform .15s,box-shadow .15s}
.card:hover{transform:translateY(-2px);box-shadow:0 8px 24px rgba(0,0,0,.35)}
.kpi .v{font-size:27px;font-weight:800}.kpi .l{color:var(--mut);font-size:11px;text-transform:uppercase;letter-spacing:1.2px;margin-bottom:6px}.kpi .d{color:var(--mut);font-size:12px;margin-top:5px;line-height:1.45}
h2{font-size:14px;text-transform:uppercase;letter-spacing:1.6px;color:var(--mut);margin:26px 0 4px}
.exp{color:var(--mut);font-size:12px;margin-bottom:10px;line-height:1.5}
.robot{display:flex;align-items:center;gap:13px;background:var(--card);border:1px solid var(--line);border-radius:13px;padding:11px 15px;margin-bottom:9px}
.robot .dot{width:10px;height:10px;border-radius:50%;animation:pulse 1.8s infinite;flex-shrink:0}
.robot .nm{font-weight:600;min-width:140px}.robot .st{font-size:12px;min-width:170px;color:var(--mut)}
.robot .lg{color:var(--mut);font-size:12.5px;font-family:Consolas,monospace;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:1}
table{width:100%;border-collapse:collapse;background:var(--card);border-radius:13px;overflow:hidden;backdrop-filter:blur(6px)}
th{text-align:left;color:var(--mut);font-size:11px;text-transform:uppercase;letter-spacing:1px;padding:10px 12px;border-bottom:1px solid var(--line)}
td{padding:9px 12px;border-bottom:1px solid rgba(120,150,200,.1);font-size:13.5px}
tr:last-child td{border-bottom:none}
code{background:#070d18;border:1px solid var(--line);border-radius:5px;padding:2px 7px;color:var(--acc)}
.badge{display:inline-block;padding:2px 9px;border-radius:6px;font-size:11px;font-weight:700}
.r-C{background:#2f3b52;color:#aebdd6}.r-PC{background:#1e3a5f;color:#7cc4ff}.r-R{background:#1e4632;color:#7ce8a8}.r-SR{background:#3b2a63;color:#c9a6ff}.r-UR{background:#4a2c14;color:#ffa76b}.r-L{background:#5f4a10;color:#ffd700}
.bar{height:20px;background:linear-gradient(90deg,#31c46f,#7ce8a8);border-radius:6px;min-width:3px;box-shadow:0 2px 10px rgba(49,196,111,.3)}
.barrow{display:flex;align-items:center;gap:10px;margin-bottom:7px;font-size:12.5px}
.barrow .d{color:var(--mut);min-width:74px}.barrow .n{min-width:64px;text-align:right;font-weight:600}
.console{background:#070d18;border:1px solid var(--line);border-radius:13px;padding:12px 14px;font-family:Consolas,monospace;font-size:12.5px;color:#9fd6a8}
.console div{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.snipe{display:flex;gap:12px;align-items:center;background:rgba(245,165,36,.06);border:1px solid rgba(245,165,36,.3);border-radius:13px;padding:10px 15px;margin-bottom:8px;font-size:13.5px}
.legend{display:flex;flex-wrap:wrap;gap:14px;margin-top:8px}
.legend span{font-size:11.5px;color:var(--mut)}
.legend i{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:5px}
.leg2{display:flex;flex-wrap:wrap;gap:8px;margin-top:6px}
.foot{color:var(--mut);font-size:11.5px;margin-top:24px;text-align:center;line-height:1.6}
"""

JS = """
var RAR = {C:'r-C', PC:'r-PC', R:'r-R', SR:'r-SR', L:'r-L', UR:'r-UR'};
function e(t){return String(t === null || t === undefined ? '' : t)
  .replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}
function n(x){return(x===null||x===undefined)?'—':Number(x).toLocaleString('fr-FR');}
function badge(r){return '<span class="badge ' + (RAR[r] || 'r-C') + '">' + e(r) + '</span>';}
function maj(d){
  document.getElementById('gen').textContent =
    'Généré le ' + d.gen + ' · rafraîchi toutes les 5 s · 100% local · heures des robots en UTC';
  var p = document.getElementById('pill');
  p.className = 'pill ' + (d.ok ? 'ok' : 'bad');
  p.innerHTML = '<b></b> ' + (d.ok ? 'Lanceur EN MARCHE' : 'Lanceur ARRÊTÉ');
  document.getElementById('etat').textContent = d.etat;
  var k = document.getElementById('kpis'); k.innerHTML = '';
  d.kpis.forEach(function(x){
    k.innerHTML += '<div class="card kpi"><div class="l">' + e(x.e) + ' ' + e(x.l) +
      '</div><div class="v">' + n(x.v) + '</div><div class="d">' + e(x.d) + '</div></div>';});
  document.getElementById('robots').innerHTML = d.robots.map(function(r){
    return '<div class="robot"><span class="dot" style="background:' + r.dot +
      ';color:' + r.dot + '"></span><span class="nm">' + e(r.nm) +
      '</span><span class="st">' + e(r.st) + ' · il y a ' + e(r.age) +
      ' min</span><span class="lg">' + e(r.lg) + '</span></div>';}).join('');
  var s = document.getElementById('snipes');
  s.innerHTML = d.snipes.length ? d.snipes.map(function(x){
    return '<div class="snipe"><span class="badge ' + (RAR[x.rarity] || 'r-C') + '">' + e(x.rarity) +
      '</span><b>' + e(x.titre) + '</b><span>prix <b>' + n(x.prix) +
      '</b> wb</span><span>est <b>' + n(x.est) + '</b> wb</span><span>fin dans <b>' + x.reste +
      ' min</b></span><span style="color:var(--mut)">' + e(x.source) + '</span></div>';}).join('')
    : '<div class="card sub">Aucune cible en ce moment — le sniper en veille surveille les enchères et n’achète rien sans ton opt-in explicite.</div>';
  var pr = document.getElementById('props');
  if (d.props.length){
    var rows = d.props.map(function(x){
      return '<tr><td>' + e(x.titre) + '</td><td>' + badge(x.rar) + '</td><td>' + n(x.est) +
        '</td><td>' + e(x.conf) + '</td><td><b>' + n(x.prix) + ' wb</b></td><td>' + e(x.dur) +
        ' min</td><td>' + e(x.score) + '</td><td><code>ok ' + e(x.prefix) + '</code></td></tr>';}).join('');
    pr.innerHTML = '<table><tr><th>Carte</th><th>Rareté</th><th>Estimation</th><th>Confiance</th>' +
      '<th>Prix départ</th><th>Durée</th><th>Score</th><th>Action</th></tr>' + rows + '</table>' +
      (d.histst ? '<div class="sub" style="margin-top:6px">Historique : ' + e(d.histst) + '</div>' : '');
  } else {
    pr.innerHTML = '<div class="card sub">Aucune proposition en attente — la file se remplit seule ' +
      'quand une carte atteint assez de confiance (conf ≥ 0.4).' +
      (d.histst ? ' Historique : ' + e(d.histst) : '') + '</div>';
  }
  document.getElementById('notifs').innerHTML = d.notifs.length
    ? '<div class="console">' + d.notifs.map(function(l){return '<div>' + e(l) + '</div>';}).join('') + '</div>'
    : '<div class="card sub">Aucune notification récente.</div>';
  var c = document.getElementById('chart');
  if (d.valhist.length){
    var mx = Math.max.apply(null, d.valhist.map(function(v){return v.t;})) || 1;
    c.innerHTML = d.valhist.map(function(v){
      return '<div class="barrow"><span class="d">' + e(v.d) + '</span><div class="bar" style="width:' +
        Math.max(3, Math.round(430 * v.t / mx)) + 'px"></div><span class="n">' + n(v.t) + ' wb</span></div>';}).join('');
  } else { c.innerHTML = '<div class="card sub">Pas encore d\\'historique.</div>'; }
  document.getElementById('watch').innerHTML = d.watch.length
    ? '<div class="leg2">' + d.watch.map(function(x){
        return '<span class="badge ' + (RAR[x.rar] || 'r-C') +
          '" style="margin:3px;padding:6px 11px;font-size:12px">' + e(x.titre) + ' · ' + n(x.est) + ' wb</span>';}).join('') + '</div>'
    : '<div class="card sub">Aucune carte proche du seuil.</div>';
  document.getElementById('top').innerHTML =
    '<table><tr><th>Carte</th><th>Rareté</th><th>Estimation</th></tr>' + d.top.map(function(x){
      return '<tr><td>' + e(x.titre) + '</td><td>' + badge(x.rar) + '</td><td><b>' + n(x.est) + ' wb</b></td></tr>';}).join('') + '</table>';
  document.getElementById('log').innerHTML = d.log.map(function(l){return '<div>' + e(l) + '</div>';}).join('');
}
function charger(){
  var s = document.createElement('script');
  s.src = 'dashboard_data.js?x=' + Date.now();
  document.body.appendChild(s);
  setTimeout(function(){ if (s.parentNode) s.parentNode.removeChild(s); }, 4500);
}
charger();
setInterval(charger, 5000);
"""


def vivant(pid):
    try:
        out = subprocess.run(["tasklist", "/FI", "PID eq " + str(pid)],
                             capture_output=True, text=True).stdout.lower()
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
        age = max(0.0, age)
        if age < 10:
            dot, st = "#2ecf7f", "actif"
        elif age < 60:
            dot, st = "#f5a524", "au repos (pause normale)"
        else:
            dot, st = "#ff5d5d", "silencieux — voir le journal du lanceur"
        lignes = tail(log, 1)
        robots.append({"nm": NOMS[r], "dot": dot, "st": st, "age": "{:.0f}".format(age),
                       "lg": lignes[0][:105] if lignes else "-"})
    pend, props, valhist, watch, top = 0, [], [], [], []
    solde, gain = None, 0.0
    ventes = ncart = pv_n = 0
    histst = ""
    snipes = []
    try:
        db = connect_db()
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
                               "reste": "{:.1f}".format(reste), "source": libelle_source(est["source"])})
        snipes.sort(key=lambda x: float(x["reste"]))
        solde = lire_solde(db)
        gain = gain_realise(db)
        db.close()
    except Exception as ex:
        histst = type(ex).__name__ + " " + str(ex)[:60]
    notifs = [l.split("] ", 1)[-1] for l in tail("ventes_auto.log", 40) if "notification id=" in l]
    total = valhist[-1][1] if valhist else 0.0
    return {
        "gen": datetime.now().strftime("%d/%m/%Y %H:%M:%S"), "ok": ok, "etat": etat,
        "kpis": [
            {"e": "💰", "l": "Solde réel (wb)", "v": (solde or {}).get("val"),
             "d": "Wikibidous réels de ton compte — dernier relevé du panneau"},
            {"e": "🎴", "l": "Valeur collection (est.)", "v": total,
             "d": "Valeur estimée de la collection (ventes réelles + modèle + marché)"},
            {"e": "📈", "l": "Gain réalisé (wb)", "v": gain,
             "d": "Reventes − achats ; cartes de paquets comptent au prix de vente entier"},
            {"e": "🧾", "l": "Ventes en cache", "v": ventes,
             "d": "Ventes réelles observées sur le jeu — la matière première des estimations"},
            {"e": "📋", "l": "Propositions en attente", "v": pend,
             "d": "Ventes calculées par le robot : RIEN ne se liste avant ton ok"},
            {"e": "📈", "l": "Points pageviews", "v": pv_n,
             "d": "Historique de popularité Wikipédia — matière première du futur modèle v2"}],
        "robots": robots, "snipes": snipes,
        "props": [{"titre": p[1], "rar": p[2], "est": p[3], "conf": p[4], "prix": p[5],
                   "dur": p[6], "score": p[7], "prefix": p[0][:6]} for p in props],
        "histst": histst, "notifs": notifs[-6:],
        "valhist": [{"d": d[8:] + "/" + d[5:7], "t": t} for d, t, n in valhist],
        "watch": [{"titre": w[0], "rar": w[1], "est": w[2]} for w in watch],
        "top": [{"titre": t[0], "rar": t[1], "est": t[2]} for t in top],
        "log": tail("lanceur.log", 6),
    }


SHELL = """<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>WikiMasters — Dashboard</title><style>__CSS__</style></head><body>
<div class="wrap">
<h1>🎴 WikiMasters — tableau de bord</h1>
<div id="gen" class="sub"></div>
<div style="margin-top:12px"><span id="pill" class="pill bad"><b></b> …</span>
<span id="etat" class="sub"></span></div>
<div id="kpis" class="grid"></div>
<h2>🤖 Robots</h2>
<div class="exp">Pastille verte = a écrit il y a moins de 10 min (actif). Orange = pause normale
(attente de régénération des packs, boucle lente). Rouge = aucune écriture depuis 1 h : regarde
le journal du lanceur en bas de page. La ligne grise est la dernière action de chaque robot.</div>
<div class="legend"><span><i style="background:#2ecf7f"></i>actif &lt; 10 min</span>
<span><i style="background:#f5a524"></i>repos &lt; 1 h</span>
<span><i style="background:#ff5d5d"></i>silencieux &gt; 1 h</span></div>
<div id="robots"></div>
<h2>🎯 Snipes en cours (enchères finissant &lt; 15 min)</h2>
<div class="exp">Enchères finissant dans moins de 15 min dont le prix actuel est sous 50 % de l’estimation fiable (ventes réelles ou modèle, jamais les médianes de rareté). Le sniper n’agit qu’avec son opt-in dans .env : sans lui, simple veille. Vide = normal.</div>
<div id="snipes"></div>
<h2>📋 Propositions de vente</h2>
<div class="exp">Le robot calcule prix de départ (min(estimation, meilleure offre du marché × 0.95))
et durée (selon la saturation du marché) pour chaque carte dont l'estimation est assez sûre (conf ≥ 0.4).
Pour lister une vente : copie le préfixe puis <code>python ventes_auto.py ok PRÉFIXE</code>.
Refuser : <code>non PRÉFIXE</code>. Rien ne part sans toi.</div>
<div id="props"></div>
<h2>🔔 Notifications récentes</h2>
<div class="exp">Événements du jeu : surenchères, ventes, etc. Détectées à chaque tick du robot ventes.</div>
<div id="notifs"></div>
<h2>💰 Portefeuille (7 derniers points)</h2>
<div class="exp">Valeur totale estimée jour par jour — la pente te dit si ta collection monte.</div>
<div id="chart"></div>
<h2>👀 À surveiller</h2>
<div class="exp">Cartes sans proposition pour l'instant (confiance insuffisante) — elles entreront en file si leurs ventes se confirment.</div>
<div id="watch"></div>
<h2>⭐ Top 5 valeur</h2>
<div class="exp">Les cartes dont estimation × copies pèse le plus lourd dans la valeur totale de la collection.</div>
<div id="top"></div>
<h2>🖥️ Journal du lanceur</h2>
<div class="exp">Démarrages, relances automatiques, arrêts, rotation des logs.</div>
<div id="log" class="console"></div>
<div class="foot">Sniper et trésorerie : opt-in requis dans .env · captcha : JAMAIS contourné (arrêt propre + vérification manuelle) · aucun POST sans double verrou + ton ok<br>
Raccourcis : WikiMasters = tout lancer · Arret = tout couper · Redemarrer = après édition de script</div>
</div>
<script>__JS__</script>
</body></html>
"""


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
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
    except Exception:
        pass
    try:
        os.remove("dashboard.lock")
    except OSError:
        pass


def main():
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


if __name__ == "__main__":
    main()
