"""Panneau v4 - serveur local (127.0.0.1) + interface web.
PIN dans .env (PANEL_PIN, defaut 1234). Aucune ecriture sans double confirmation cote UI.
Actions : valider/refuser propositions (✓ accepte -> l'algo liste au meilleur moment, express 10 min,
✗ refuse + blacklist definitive), stopper/relancer les robots, ouvrir un pack, annuler une enchere."""
import json
import os
import re
import subprocess
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from wiki_api import ALLOW_WRITES, BASE_URL, ENV, api_get, api_post, connect_db, log, make_session, now_iso
from ventes_auto import list_card

PORT = 8765
BASE = os.path.dirname(os.path.abspath(__file__))
STOP_FILE = os.path.join(BASE, "stop.txt")
VU_FILE = os.path.join(BASE, ".panneau_vu.json")

_tokens = set()
_balance = {"t": 0.0, "val": None}

TRAD = {
    "session_ok": "Session valide — le robot a bien authentifié.",
    "session_failed": "Session expirée (401) — refais un cookie frais (refresh_cookie.py).",
    "session_expired": "Session expirée — le robot s'arrête proprement.",
    "rate_limited": "Le site demande un ralentissement (429) — pause automatique.",
    "http_error": "Erreur réseau pendant une requête.",
    "http_unexpected": "Réponse inattendue du site (statut anormal).",
    "post_done": "Écriture envoyée au site avec succès.",
    "dry_run_blocked_write": "Écriture bloquée : mode lecture (double verrou).",
    "proposal_queued": "Nouvelle carte proposée à la vente (en attente de ta validation).",
    "manual_listing": "Mise en vente manuelle déclenchée.",
    "listing_rejected": "Le site a REFUSÉ une mise en vente (détail dans la ligne).",
    "sale_settled": "Vente terminée ! La carte a trouvé preneur.",
    "reprice_due": "Enchère sans offre à mi-durée — un reprice serait possible.",
    "notification": "Notification du site reçue.",
    "notification_keys": "Structure de notification découverte (debug).",
    "pack_opened": "Paquet ouvert avec succès.",
    "pack_open_dry_run": "Ouverture de paquet simulée (mode lecture).",
    "pack_none_available": "Aucun paquet disponible pour le moment.",
    "pack_open_uncertain": "Résultat d'ouverture incertain — jamais rejoué (sécurité).",
    "pack_open_bad_response": "Réponse anormale du site à l'ouverture d'un paquet.",
    "waiting_regen": "Attente de la régénération des paquets.",
    "drain_done": "Vidage des paquets disponibles terminé.",
    "drain_stopped_human_check": "ARRÊT : le site exige une vérification humaine (captcha).",
    "card_pulled": "Nouvelle carte tirée d'un paquet.",
    "market_scan": "Scan du marché terminé.",
    "ending_scan": "Scan des enchères bientôt terminées.",
    "collection_refresh": "Collection analysée et valeur recalculée.",
    "flip_opportunity": "Opportunité de flip détectée (achat-revente).",
    "snipe_candidate": "Candidat snipe : enchère finissant bientôt, prix très bas.",
    "human_verification_required": "Vérification humaine requise par le site.",
    "post_error": "Erreur pendant une écriture (résultat incertain).",
    "stopped": "Robot arrêté proprement.",
    "panneau_action": "Action déclenchée depuis le panneau.",
    "sales_tick": "Cycle de vente exécuté.",
}


def tail(path, n):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().splitlines()[-n:]
    except FileNotFoundError:
        return []


def get_balance():
    now = time.time()
    if _balance["val"] is None or now - _balance["t"] > 60:
        bal = api_get(make_session(), "/api/wikibidous")
        _balance["val"] = bal.get("balance") if isinstance(bal, dict) else None
        _balance["t"] = now
    return _balance["val"]


def trad_event(ev):
    return TRAD.get(ev, ev)


def _ensure(db):
    db.execute("CREATE TABLE IF NOT EXISTS proposals(id INTEGER PRIMARY KEY AUTOINCREMENT, card_id TEXT, title TEXT, rarity TEXT, est REAL, conf REAL, base_price REAL, duration_min INTEGER, score REAL, proposed_at TEXT, status TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS collection_value_history(snapshot_date TEXT PRIMARY KEY, total REAL, n_cards INTEGER)")
    db.execute("CREATE TABLE IF NOT EXISTS collection_analytics(card_id TEXT PRIMARY KEY, title TEXT, rarity TEXT, is_shiny INTEGER, q_score REAL, pageviews INTEGER, copies INTEGER, est_now REAL, potential REAL, recommendation TEXT)")
    db.commit()


def compute_state():
    db = connect_db()
    _ensure(db)
    st = {}
    st["auth"] = True
    st["balance"] = get_balance()
    st["allow_writes"] = ALLOW_WRITES
    hist = db.execute("SELECT snapshot_date, total, n_cards FROM collection_value_history "
                      "ORDER BY snapshot_date DESC LIMIT 30").fetchall()
    st["portfolio"] = {"hist": hist[::-1], "total": hist[0][1] if hist else None,
                       "n_cards": hist[0][2] if hist else None}
    st["top"] = db.execute("""SELECT title, rarity, is_shiny, est_now, copies, potential, recommendation
        FROM collection_analytics ORDER BY est_now*copies DESC LIMIT 8""").fetchall()
    st["pending"] = db.execute("""SELECT id, card_id, title, rarity, est, conf, base_price, duration_min,
        score, proposed_at FROM proposals WHERE status='pending' ORDER BY score DESC LIMIT 30""").fetchall()
    st["accepted"] = db.execute("""SELECT id, card_id, title, rarity, est, conf, base_price, duration_min,
        proposed_at FROM proposals WHERE status='accepted' ORDER BY proposed_at DESC LIMIT 20""").fetchall()
    st["decisions"] = db.execute("""SELECT title, status, base_price, proposed_at FROM proposals
        WHERE status NOT IN ('pending','accepted') ORDER BY proposed_at DESC LIMIT 30""").fetchall()
    st["listings"] = db.execute("""SELECT card_id, base_price, duration_min, listed_at FROM listings
        WHERE status='active'""").fetchall()
    db.close()
    logs = []
    for line in tail(os.path.join(BASE, "log.jsonl"), 300):
        try:
            e = json.loads(line)
        except Exception:
            continue
        logs.append(e)
    logs.reverse()
    st["logs"] = [{"ts": e.get("ts", "")[11:19], "event": e.get("event"),
                   "trad": trad_event(e.get("event", "")), "raw": line[:220]} for e in logs[:120]]
    st["notifs"] = [{"ts": e.get("ts", "")[11:19], "msg": str(e.get("msg", "")), "type": e.get("type", "")}
                    for e in logs if e.get("event") == "notification"][:30]
    st["opps"] = [{"event": e.get("event"), "msg": " ".join(str(v) for k, v in e.items()
                   if k not in ("ts", "event"))[:150]}
                  for e in logs if e.get("event") in ("snipe_candidate", "flip_opportunity")][:10]
    import glob
    robots = []
    for f in sorted(glob.glob(os.path.join(BASE, "*.log"))):
        age = time.time() - os.path.getmtime(f)
        robots.append({"nom": os.path.basename(f), "age_min": round(age / 60, 1),
                       "vivant": age < 900})
    st["robots"] = robots
    vu = {}
    try:
        vu = json.load(open(VU_FILE, encoding="utf-8"))
    except Exception:
        pass
    st["vu_at"] = vu.get("closed_at")
    st["human_check"] = any("human" in str(e.get("event", "")) or
                            "human" in str(e.get("msg", "")) for e in logs[:60])
    return st


def do_validate(q):
    pid, action, mode = q.get("id"), q.get("action"), q.get("mode", "defaut")
    db = connect_db()
    _ensure(db)
    row = db.execute("SELECT card_id, title, base_price, duration_min, status FROM proposals WHERE id=?",
                     (pid,)).fetchone()
    if not row:
        db.close()
        return {"err": "proposition inconnue"}
    card_id, title, price, dur, status = row
    if status not in ("pending",):
        db.close()
        return {"err": "deja traitee"}
    if action == "non":
        db.execute("UPDATE proposals SET status='refusee' WHERE id=?", (pid,))
        db.commit()
        db.close()
        with open(os.path.join(BASE, "blacklist.txt"), "a", encoding="utf-8") as f:
            f.write(card_id + "\n")
        log("panneau_action", action="refus", card=card_id[:8], title=title)
        return {"ok": "refusee + blacklistee"}
    if mode == "express":
        res = list_card(make_session(), db, card_id, price, 10)
        ok = bool(res and not res.get("__error__"))
        db.execute("UPDATE proposals SET status=? WHERE id=?",
                   ("listed" if ok else "error", pid))
        db.commit()
        db.close()
        log("panneau_action", action="express", card=card_id[:8], title=title, res=str(res)[:80])
        return {"ok": "listee express" if ok else "echec listing", "detail": str(res)[:120]}
    db.execute("UPDATE proposals SET status='accepted' WHERE id=?", (pid,))
    db.commit()
    db.close()
    log("panneau_action", action="accepte", card=card_id[:8], title=title, note="l'algo choisit le moment")
    return {"ok": "acceptee, mise en file"}


def do_action(q):
    typ = q.get("type")
    if typ == "stop":
        with open(STOP_FILE, "w", encoding="utf-8") as f:
            f.write(now_iso() + "\n")
        log("panneau_action", action="stop_robots")
        return {"ok": "stop.txt ecrit, arret propre sous 60 s"}
    if typ == "relancer":
        if os.path.exists(STOP_FILE):
            os.remove(STOP_FILE)
        subprocess.Popen(["cmd", "/c", "start", "/min", "demarre_tout.bat"], cwd=BASE,
                         creationflags=0x08000000)
        log("panneau_action", action="relancer_robots")
        return {"ok": "relance lancee"}
    if typ == "pack":
        if not ALLOW_WRITES:
            return {"err": "ecritures desactivees (ALLOW_WRITES=0 dans .env)"}
        res = api_post(make_session(), "/api/packs/open")
        if res is None or "__error__" in res:
            log("panneau_action", action="pack", res=str(res)[:80])
            return {"err": "echec ouverture (voir logs)"}
        if res.get("error") or res.get("message"):
            wait = res.get("next_regen_at")
            human = "human" in str(res).lower()
            log("panneau_action", action="pack", res=str(res)[:120])
            if human:
                return {"err": "VERIFICATION HUMAINE REQUISE — clique le lien ci-dessus", "human": True}
            return {"err": "pas de paquet" + ((" regen a " + str(wait)) if wait else "")}
        cards = res.get("cards") or []
        return {"ok": "paquet ouvert : " + str(len(cards)) + " cartes",
                "cartes": [str((c.get("card", c) or {}).get("wikipedia_title", "?")) for c in cards]}
    if typ == "annuler" and q.get("id"):
        s = make_session()
        try:
            r = s.delete(BASE_URL + "/api/marketplace/" + q["id"], timeout=20)
            log("panneau_action", action="annuler", id=q["id"][:8], status=r.status_code)
            return {"ok": "annulee" if r.status_code == 200 else "refus (" + str(r.status_code) + ")"}
        except Exception as e:
            return {"err": str(e)[:100]}
    if typ == "vu":
        json.dump({"closed_at": now_iso()}, open(VU_FILE, "w", encoding="utf-8"))
        return {"ok": "marque comme vu"}
    return {"err": "action inconnue"}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _auth(self):
        return self.headers.get("X-Auth", "") in _tokens

    def _body(self):
        n = int(self.headers.get("Content-Length", 0) or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return {}

    def do_GET(self):
        if self.path == "/":
            b = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
            return
        if self.path == "/api/state" and self._auth():
            self._json(compute_state())
            return
        self._json({"err": "non autorise"}, 401)

    def do_POST(self):
        q = self._body()
        if self.path == "/api/login":
            if str(q.get("pin")) == str(ENV.get("PANEL_PIN", "1234")):
                tok = os.urandom(16).hex()
                _tokens.add(tok)
                self._json({"ok": True, "tok": tok})
            else:
                self._json({"err": "mauvais PIN"}, 401)
            return
        if not self._auth():
            self._json({"err": "non autorise"}, 401)
            return
        if self.path == "/api/validate":
            self._json(do_validate(q))
        elif self.path == "/api/action":
            self._json(do_action(q))
        else:
            self._json({"err": "route inconnue"}, 404)


PAGE = """<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<title>Panneau WikiMasters</title><meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{--bg:#0c0d0c;--sur:#161816;--sur2:#1e211e;--txt:#e8ece8;--mut:#8a948a;--acc:#31c46f;--rouge:#e05555;--or:#e8c34a}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--txt);font-family:'Segoe UI',system-ui,sans-serif;display:flex;height:100vh}
nav{width:210px;background:var(--sur);border-right:1px solid #232623;padding:18px 12px;display:flex;flex-direction:column;gap:4px}
nav h1{font-size:20px;margin-bottom:16px}.w{color:var(--acc)}
nav a{padding:10px 12px;border-radius:10px;color:var(--mut);cursor:pointer;font-size:14px;text-decoration:none}
nav a:hover{background:var(--sur2);color:var(--txt)}nav a.on{background:rgba(49,196,111,.12);color:var(--acc)}
.badge{float:right;background:var(--acc);color:#000;border-radius:9px;padding:0 7px;font-size:12px;font-weight:700}
main{flex:1;overflow-y:auto;padding:24px 28px}
.kpi{display:flex;gap:14px;flex-wrap:wrap;margin-bottom:22px}
.card{background:var(--sur);border-radius:14px;padding:16px 18px;flex:1;min-width:170px}
.card .lab{color:var(--mut);font-size:12px;text-transform:uppercase;letter-spacing:.5px}
.card .val{font-size:26px;font-weight:700;margin-top:4px}.vert{color:var(--acc)}.rouge{color:var(--rouge)}.or{color:var(--or)}
h2{font-size:17px;margin:18px 0 10px}
table{width:100%;border-collapse:collapse;font-size:13.5px}
td,th{padding:8px 10px;border-bottom:1px solid #222522;text-align:left;vertical-align:top}
th{color:var(--mut);font-weight:600;font-size:12px;text-transform:uppercase}
button{background:var(--acc);color:#000;border:0;border-radius:9px;padding:8px 14px;font-weight:700;cursor:pointer;font-size:13px}
button.gris{background:#3a3f3a;color:var(--txt)}button.rouge{background:var(--rouge);color:#fff}
button:disabled{opacity:.45;cursor:default}
.logline{padding:5px 8px;border-bottom:1px solid #1c1f1c;font-size:13px}.logline .t{color:var(--mut);margin-right:8px}
.banner{background:var(--rouge);color:#fff;padding:12px 16px;border-radius:12px;margin-bottom:16px;font-weight:600}
.banner a{color:#fff;text-decoration:underline}
.prop{display:flex;gap:16px;align-items:flex-start;background:var(--sur);border-radius:14px;padding:14px;margin-bottom:10px}
.prop img{width:74px;height:74px;border-radius:10px;object-fit:cover;background:#222}
.prop .inf{flex:1}.prop .ttl{font-weight:700;font-size:15px}.prop .det{color:var(--mut);font-size:13px;margin-top:3px}
.pill{display:inline-block;background:var(--sur2);border-radius:8px;padding:2px 8px;font-size:12px;margin-right:6px}
.switch{display:flex;gap:8px;margin-bottom:10px}.switch button.on{outline:2px solid var(--acc)}
.dl{position:fixed;right:20px;bottom:20px}
input{background:var(--sur2);border:1px solid #2a2e2a;color:var(--txt);border-radius:9px;padding:9px 12px;font-size:15px}
#login{max-width:340px;margin:18vh auto;text-align:center}#login input{width:100%;margin:14px 0}
</style></head><body>
<nav id="nav" style="display:none">
<h1><span class="w">Wiki</span>Panneau</h1>
<a data-t="port" class="on">Portefeuille</a>
<a data-t="val">À valider <span class="badge" id="bval">0</span></a>
<a data-t="acc">Acceptées <span class="badge" id="bacc" style="background:#3a3f3a;color:#fff">0</span></a>
<a data-t="opp">Opportunités</a>
<a data-t="logs">Logs</a>
<a data-t="sante">Santé</a>
<a data-t="act">Actions</a>
</nav>
<main id="main" style="display:none"></main>
<div id="login"><h1><span class="w">Wiki</span>Panneau</h1><p style="color:var(--mut);margin-top:8px">Entre le PIN</p>
<input id="pin" type="password" inputmode="numeric" maxlength="4" placeholder="••••"><br>
<button onclick="login()">Entrer</button><p id="lerr" class="rouge" style="margin-top:10px"></p></div>
<script>
let tok=sessionStorage.tok||"",S=null,tab="port",brut=false;
const $=q=>document.querySelector(q);
async function login(){let r=await fetch('/api/login',{method:'POST',body:JSON.stringify({pin:$('#pin').value})});
let j=await r.json();if(j.ok){tok=j.tok;sessionStorage.tok=tok;boot()}else{$('#lerr').textContent='Mauvais PIN'}}
function h(t){return String(t??'').replace(/[<>&]/g,c=>({'<':'&lt;','>':'&gt;','&':'&amp;'}[c]))}
function ecart(){if(!S.vu_at)return'Depuis toujours';let ms=Date.now()-new Date(S.vu_at),m=Math.floor(ms/6e4);
if(m<60)return'il y a '+m+' min';let hh=Math.floor(m/60);if(hh<24)return'il y a '+hh+' h';return'il y a '+Math.floor(hh/24)+' j'}
async function load(){let r=await fetch('/api/state',{headers:{'X-Auth':tok}});if(r.status==401){out();return}S=await r.json();render()}
function out(){sessionStorage.clear();location.reload()}
async function post(p,b){let r=await fetch(p,{method:'POST',headers:{'X-Auth':tok,'Content-Type':'application/json'},body:JSON.stringify(b)});
if(r.status==401){out();return{}}return r.json()}
function arm(btn,fn){let old=btn.textContent;if(btn.dataset.armed){btn.disabled=true;fn().then(()=>load())}
else{btn.dataset.armed='1';btn.textContent='Confirmer ?';setTimeout(()=>{btn.textContent=old;delete btn.dataset.armed},2500)}}
function render(){
if(!S)return;$('#nav').style.display='flex';$('#main').style.display='block';$('#login').style.display='none';
$('#bval').textContent=S.pending.length;$('#bacc').textContent=S.accepted.length;
document.querySelectorAll('nav a').forEach(a=>a.classList.toggle('on',a.dataset.t==tab));
let m=$('#main');
if(tab=='port'){let tot=S.portfolio.total;let h=S.portfolio.hist;
m.innerHTML=`<h2>Portefeuille (dernière visite : ${h(ecart())})</h2>
<div class="kpi">
<div class="card"><div class="lab">Wikibidous réels</div><div class="val vert">${S.balance??'—'}</div></div>
<div class="card"><div class="lab">Valeur estimée</div><div class="val or">${tot??'—'}</div></div>
<div class="card"><div class="lab">Cartes</div><div class="val">${S.portfolio.n_cards??'—'}</div></div>
<div class="card"><div class="lab">Enchères actives</div><div class="val">${S.listings.length}</div></div></div>
<h2>Évolution de la valeur estimée</h2><div class="card"><table><tr><th>Date</th><th>Valeur wb</th><th>Cartes</th></tr>
${h.slice(-14).reverse().map(p=>`<tr><td>${h(p[0])}</td><td class="or">${p[1]}</td><td>${p[2]}</td></tr>`).join('')}</table></div>
<h2>Top valeurs</h2><table><tr><th>Carte</th><th>Rareté</th><th>Est.</th><th>Copies</th><th>Potentiel</th><th>Reco</th></tr>
${S.top.map(t=>`<tr><td>${h(t[0])}${t[2]?' <span class="or">✦</span>':''}</td><td>${t[1]}</td><td class="or">${t[3]}</td><td>${t[4]}</td><td>${t[5]}</td><td>${t[6]}</td></tr>`).join('')}</table>
<div class="dl"><button class="gris" onclick="post('/api/action',{type:'vu'}).then(load)">Marquer comme vu</button></div>`}
else if(tab=='val'){m.innerHTML=`<h2>À valider (${S.pending.length}) — ✓ = accepté, l'algo vend au meilleur moment · ✗ = refus définitif (blacklist)</h2>
${S.pending.length?'':'<p style="color:var(--mut)">Rien à valider.</p>'}`+
S.pending.map(p=>`<div class="prop">
<div class="inf"><div class="ttl">${h(p[2])} ${p[3]=='L'?'<span class="or">✦</span>':''}</div>
<div class="det"><span class="pill">${p[3]}</span><span class="pill">est ${p[4]}</span><span class="pill">conf ${p[5]}</span>
<span class="pill">départ ${p[6]} wb</span><span class="pill">durée ${p[7]??60} min</span><span class="pill">score ${p[8]}</span></div></div>
<div><button onclick="val(this,${p[0]},'ok','defaut')">✓ Accepter</button>
<button class="gris" style="margin-left:6px" onclick="val(this,${p[0]},'ok','express')">⚡ Express 10 min</button>
<button class="rouge" style="margin-left:6px" onclick="val(this,${p[0]},'non')">✗ Non (blacklist)</button></div></div>`).join('')}
else if(tab=='acc'){m.innerHTML=`<h2>Acceptées — l'algo les liste quand le moment est bon (slots libres)</h2>
${S.accepted.length?'':'<p style="color:var(--mut)">File vide.</p>'}<table><tr><th>Carte</th><th>Rareté</th><th>Est.</th><th>Départ</th><th>Depuis</th></tr>
${S.accepted.map(p=>`<tr><td>${h(p[2])}</td><td>${p[3]}</td><td class="or">${p[4]}</td><td>${p[5]} wb</td><td>${h((p[8]||'').slice(11,16))}</td></tr>`).join('')}</table>`}
else if(tab=='opp'){m.innerHTML=`<h2>Opportunités (flips & snipes détectés — lecture seule)</h2>
${S.opps.length?'':'<p style="color:var(--mut)">Aucune opportunité en cours : normal, les vraies aubaines sont rares.</p>'}
${S.opps.map(o=>`<div class="logline"><b>${o.event=='snipe_candidate'?'🎯 Snipe':'🔁 Flip'}</b> — ${h(o.msg)}</div>`).join('')}`}
else if(tab=='logs'){m.innerHTML=`<h2>Logs <span style="font-size:12px;color:var(--mut)">— chaque événement traduit ; bascule pour voir le brut</span></h2>
<div class="switch"><button class="gris ${brut?'':'on'}" onclick="brut=false;render()">Clair</button>
<button class="gris ${brut?'on':''}" onclick="brut=true;render()">Brut</button></div>`+
S.logs.map(l=>brut?`<div class="logline"><span class="t">${l.ts}</span><code style="font-size:12px">${h(l.raw)}</code></div>`
:`<div class="logline"><span class="t">${l.ts}</span><b>${h(l.trad)}</b> <span style="color:var(--mut)">(${h(l.event)})</span></div>`).join('')}
else if(tab=='sante'){m.innerHTML=`<h2>Santé des robots (pastille verte = actif dans les 15 min)</h2>
<table><tr><th>Log</th><th>Dernière activité</th><th>État</th></tr>
${S.robots.map(r=>`<tr><td>${h(r.nom)}</td><td>il y a ${r.age_min} min</td><td>${r.vivant?'<span class="vert">● actif</span>':'<span class="rouge">● silencieux</span>'}</td></tr>`).join('')}</table>
${S.human_check?'<div class="banner" style="margin-top:16px">⚠ Vérification humaine signalée récemment — complète-la dans Firefox puis relance les robots.</div>':''}`}
else if(tab=='act'){m.innerHTML=`<h2>Actions système (double confirmation)</h2>
<div class="kpi"><div class="card"><div class="lab">Robots</div>
<p><button onclick="arm(this,()=>post('/api/action',{type:'stop'}))">Stopper les robots</button></p>
<p style="margin-top:8px"><button class="gris" onclick="arm(this,()=>post('/api/action',{type:'relancer'}))">Relancer les robots</button></p></div>
<div class="card"><div class="lab">Paquets</div>
<p><button onclick="arm(this,()=>post('/api/action',{type:'pack'}))">Ouvrir un paquet</button></p>
<p style="margin-top:8px;color:var(--mut);font-size:12px">${S.allow_writes?'Écritures autorisées':'⚠ ALLOW_WRITES=0 : écritures bloquées'}</p></div></div>
<div id="packres"></div>
<h2>Enchères en cours (annulable)</h2>
${S.listings.length?'':'<p style="color:var(--mut)">Aucune enchère active.</p>'}
<table><tr><th>Carte</th><th>Départ</th><th>Durée</th><th>Listée à</th><th></th></tr>
${S.listings.map(l=>`<tr><td>${h(l[0]).slice(0,8)}…</td><td>${l[1]} wb</td><td>${l[2]} min</td><td>${h((l[3]||'').slice(11,16))}</td>
<td><button class="rouge" onclick="arm(this,()=>post('/api/action',{type:'annuler',id:'${l[0]}'}))">Annuler</button></td></tr>`).join('')}</table>`}
}
function val(btn,id,action,mode){arm(btn,()=>post('/api/validate',{id:id,action:action,mode:mode}))}
document.querySelectorAll('nav a').forEach(a=>a.onclick=()=>{tab=a.dataset.t;render()});
document.addEventListener('visibilitychange',()=>{if(document.visibilityState=='visible')load()});
function boot(){$('#login').style.display='none';load();setInterval(load,5000)}
if(tok)boot();
</script></body></html>"""

if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    print("Panneau v4 sur http://127.0.0.1:" + str(PORT) + " — PIN dans .env (PANEL_PIN)")
    srv.serve_forever()
