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
_cards_cache = {"t": 0.0, "d": {}}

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


def cards_index(session):
    """Index card_id -> (image, wiki, atk/def) depuis /api/my-collection. Cache 5 min."""
    now = time.time()
    if _cards_cache["d"] and now - _cards_cache["t"] < 300:
        return _cards_cache["d"]
    out = {}
    for page in range(8):
        d = api_get(session, "/api/my-collection",
                    params={"page": page, "stats": 0, "sort": "rarity"})
        items = (d or {}).get("collection") or []
        for item in items:
            c = item.get("card") or item
            out[c.get("id")] = {
                "img": c.get("image_url"), "wiki": c.get("wikipedia_url"),
                "wt": c.get("wikipedia_title"),
                "atk": c.get("atk") if c.get("atk") is not None else c.get("attack"),
                "df": c.get("def") if c.get("def") is not None else c.get("defense"),
                "pv": c.get("pageviews"), "q": c.get("q_score")}
        if len(items) < 50:
            break
    if out:
        _cards_cache["d"] = out
        _cards_cache["t"] = now
    return out


def card_detail(card_id):
    """Fiche carte : analytics + ventes + historique de prix, tout en local (bot.db)."""
    db = connect_db()
    a = db.execute("""SELECT title, rarity, is_shiny, q_score, pageviews, copies, est_now,
        potential, recommendation FROM collection_analytics WHERE card_id=?""",
                   (card_id,)).fetchone()
    sales = db.execute("""SELECT final_price, settled_at, is_shiny FROM sales_cache
        WHERE card_id=? ORDER BY settled_at DESC LIMIT 25""", (card_id,)).fetchall()
    hist = db.execute("""SELECT bucket, start, avg, min, max, count FROM price_history
        WHERE card_id=? ORDER BY start""", (card_id,)).fetchall()
    p = db.execute("""SELECT status, base_price, duration_min, proposed_at FROM proposals
        WHERE card_id=? ORDER BY proposed_at DESC LIMIT 1""", (card_id,)).fetchone()
    db.close()
    try:
        meta = cards_index(make_session()).get(card_id) or {}
    except Exception:
        meta = {}
    return {"id": card_id, "title": (a[0] if a else card_id[:8]), "rarity": (a[1] if a else "?"),
            "shiny": bool(a[2]) if a else False, "q": (a[3] if a else None),
            "pv": (a[4] if a else None), "copies": (a[5] if a else None),
            "est": (a[6] if a else None), "pot": (a[7] if a else None),
            "reco": (a[8] if a else None), "sales": sales, "hist": hist,
            "prop": p, "meta": meta}


def _ensure(db):
    db.execute("CREATE TABLE IF NOT EXISTS proposals(id INTEGER PRIMARY KEY AUTOINCREMENT, card_id TEXT, title TEXT, rarity TEXT, est REAL, conf REAL, base_price REAL, duration_min INTEGER, score REAL, proposed_at TEXT, status TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS collection_value_history(snapshot_date TEXT PRIMARY KEY, total REAL, n_cards INTEGER)")
    db.execute("CREATE TABLE IF NOT EXISTS collection_analytics(card_id TEXT PRIMARY KEY, title TEXT, rarity TEXT, is_shiny INTEGER, q_score REAL, pageviews INTEGER, copies INTEGER, est_now REAL, potential REAL, recommendation TEXT)")
    cols = {r[1] for r in db.execute("PRAGMA table_info(proposals)").fetchall()}
    if "final_price" not in cols:
        db.execute("ALTER TABLE proposals ADD COLUMN final_price REAL")
    if "sold_at" not in cols:
        db.execute("ALTER TABLE proposals ADD COLUMN sold_at TEXT")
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
    st["top"] = db.execute("""SELECT title, rarity, is_shiny, est_now, copies, potential, recommendation, card_id
        FROM collection_analytics ORDER BY est_now*copies DESC LIMIT 8""").fetchall()
    st["pending"] = db.execute("""SELECT id, card_id, title, rarity, est, conf, base_price, duration_min,
        score, proposed_at FROM proposals WHERE status='pending' ORDER BY score DESC LIMIT 30""").fetchall()
    st["accepted"] = db.execute("""SELECT id, card_id, title, rarity, est, conf, base_price, duration_min,
        proposed_at FROM proposals WHERE status='accepted' ORDER BY proposed_at DESC LIMIT 20""").fetchall()
    st["decisions"] = db.execute("""SELECT title, status, base_price, proposed_at FROM proposals
        WHERE status NOT IN ('pending','accepted') ORDER BY proposed_at DESC LIMIT 30""").fetchall()
    st["listings"] = db.execute("""SELECT l.card_id, l.base_price, l.duration_min, l.listed_at,
        COALESCE(c.title, l.card_id), c.est_now FROM listings l
        LEFT JOIN collection_analytics c ON c.card_id = l.card_id
        WHERE l.status='active' ORDER BY l.listed_at DESC""").fetchall()
    st["vendues"] = db.execute("""SELECT card_id, title, rarity, base_price, final_price, est, sold_at
        FROM proposals WHERE status='sold' AND final_price IS NOT NULL
        ORDER BY sold_at DESC LIMIT 25""").fetchall()
    st["bilan"] = db.execute("""SELECT COUNT(*), COALESCE(SUM(final_price-base_price),0),
        COALESCE(SUM(final_price-est),0) FROM proposals
        WHERE status='sold' AND final_price IS NOT NULL""").fetchone()
    db.close()
    entries = []
    for line in tail(os.path.join(BASE, "log.jsonl"), 300):
        try:
            e = json.loads(line)
        except Exception:
            continue
        entries.append((line, e))
    entries.reverse()
    parsed = [e for _, e in entries]
    st["logs"] = [{"ts": e.get("ts", "")[11:19], "event": e.get("event"),
                   "trad": trad_event(e.get("event", "")), "raw": line[:220]}
                  for line, e in entries[:120]]
    st["notifs"] = [{"ts": e.get("ts", "")[11:19], "msg": str(e.get("msg", "")), "type": e.get("type", "")}
                    for e in parsed if e.get("event") == "notification"][:30]
    st["opps"] = [{"event": e.get("event"), "msg": " ".join(str(v) for k, v in e.items()
                   if k not in ("ts", "event"))[:150]}
                  for e in parsed if e.get("event") in ("snipe_candidate", "flip_opportunity")][:10]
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
    st["human_check"] = ""
    for e in parsed[:120]:
        blob = (str(e.get("event", "")) + " " + str(e.get("msg", "")) + " "
                + str(e.get("res", ""))).lower()
        if "human" in blob or "captcha" in blob:
            st["human_check"] = e.get("ts", "")[11:19]
            break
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
        self.send_header("Cache-Control", "no-store")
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
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
            return
        if self.path == "/api/state" and self._auth():
            self._json(compute_state())
            return
        if self.path.startswith("/api/card/") and self._auth():
            self._json(card_detail(self.path[len("/api/card/"):]))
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


PAGE = r"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<title>WikiPanneau</title><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><rect width='32' height='32' rx='8' fill='%230c0d0c'/><text x='16' y='23' font-size='19' font-weight='bold' text-anchor='middle' fill='%2331c46f'>W</text></svg>">
<style>
:root{--bg:#0a0b0a;--txt:#eef2ee;--mut:#8b958b;--acc:#31c46f;--acc2:#7ce8a8;--or:#e8c34a;--rouge:#ff5d5d;
--glass:rgba(20,24,21,.62);--line:rgba(255,255,255,.08)}
*{box-sizing:border-box;margin:0;padding:0}
html{scrollbar-color:#2c312c transparent}
body{background:var(--bg);color:var(--txt);font-family:-apple-system,'Segoe UI Variable','Segoe UI',Inter,system-ui,sans-serif;
display:flex;height:100vh;overflow:hidden;font-variant-numeric:tabular-nums}
body::before{content:'';position:fixed;inset:0;pointer-events:none;z-index:0;
background:radial-gradient(700px 420px at 8% -6%,rgba(49,196,111,.10),transparent 60%),
radial-gradient(640px 400px at 100% 108%,rgba(232,195,74,.06),transparent 60%)}
.glass{background:var(--glass);border:1px solid var(--line);border-radius:18px;
backdrop-filter:blur(22px) saturate(1.35);-webkit-backdrop-filter:blur(22px) saturate(1.35);
box-shadow:0 12px 34px rgba(0,0,0,.45)}
nav{position:relative;z-index:2;width:236px;flex:none;padding:20px 14px 16px;display:flex;flex-direction:column;gap:3px;
border-right:1px solid var(--line);background:rgba(14,16,14,.72);backdrop-filter:blur(22px)}
.logo{font-size:21px;font-weight:800;letter-spacing:-.3px;margin:2px 6px 20px}
.logo .w{color:var(--acc)}
.logo small{display:block;font-size:10.5px;font-weight:500;color:var(--mut);letter-spacing:1.6px;text-transform:uppercase;margin-top:3px}
nav a{display:flex;align-items:center;gap:11px;padding:10px 13px;border-radius:12px;color:var(--mut);cursor:pointer;
font-size:14px;font-weight:500;border:1px solid transparent;transition:all .15s}
nav a svg{width:17px;height:17px;flex:none;opacity:.85}
nav a:hover{background:rgba(255,255,255,.045);color:var(--txt)}
nav a.on{background:linear-gradient(135deg,rgba(49,196,111,.17),rgba(49,196,111,.05));color:#e2f7ea;
border-color:rgba(49,196,111,.28);box-shadow:inset 0 1px 0 rgba(255,255,255,.05)}
nav a .bdg{margin-left:auto;min-width:22px;text-align:center;border-radius:8px;padding:1px 7px;font-size:11.5px;font-weight:700;
background:rgba(255,255,255,.07);color:var(--mut)}
nav a .bdg.hot{background:var(--acc);color:#04130a;box-shadow:0 2px 10px rgba(49,196,111,.4)}
nav .foot{margin-top:auto;padding:12px 8px 2px;color:var(--mut);font-size:11.5px;line-height:1.7;border-top:1px solid var(--line)}
nav .foot b{color:var(--acc2);font-size:14px}
main{position:relative;z-index:1;flex:1;overflow-y:auto;padding:26px 34px 60px}
.top{position:sticky;top:-26px;z-index:5;display:flex;justify-content:space-between;align-items:center;gap:12px;
padding:14px 0 14px;margin-bottom:14px;background:linear-gradient(rgba(10,11,10,.92),rgba(10,11,10,.75) 75%,transparent);
backdrop-filter:blur(8px)}
.top h2{font-size:19px;font-weight:700;letter-spacing:-.2px}
.top .sub{color:var(--mut);font-size:12px;font-weight:400;margin-top:2px}
.pills{display:flex;gap:8px}
.pill2{display:flex;flex-direction:column;align-items:flex-end;padding:7px 14px;border-radius:14px;
background:rgba(255,255,255,.045);border:1px solid var(--line)}
.pill2 .l{font-size:10px;text-transform:uppercase;letter-spacing:.8px;color:var(--mut)}
.pill2 .v{font-size:15px;font-weight:700}
.pill2.rr .v{color:var(--acc2)}.pill2.or .v{color:var(--or)}
.banner{display:flex;align-items:center;gap:14px;padding:14px 18px;border-radius:16px;margin-bottom:16px;flex-wrap:wrap;
background:linear-gradient(135deg,rgba(255,93,93,.16),rgba(255,93,93,.07));border:1px solid rgba(255,93,93,.4);
box-shadow:0 8px 30px rgba(255,93,93,.12)}
.banner b{color:#ffb3b3}
.banner span{color:var(--mut);font-size:13px}
.banner a{color:#fff;font-weight:700;text-decoration:underline;text-underline-offset:3px;margin-left:auto;white-space:nowrap}
.hero{display:flex;gap:26px;align-items:center;justify-content:space-between;padding:24px 28px;margin-bottom:16px;flex-wrap:wrap}
.hero .big{font-size:42px;font-weight:800;letter-spacing:-1.2px;
background:linear-gradient(95deg,#e8c34a,#f6e27a 55%,#e8c34a);-webkit-background-clip:text;background-clip:text;color:transparent}
.hero .lab{font-size:11px;text-transform:uppercase;letter-spacing:1.2px;color:var(--mut);margin-bottom:5px}
.delta{display:inline-flex;align-items:center;gap:6px;margin-top:9px;padding:4px 11px;border-radius:999px;font-size:12.5px;font-weight:700}
.delta.up{background:rgba(49,196,111,.14);color:var(--acc2)}.delta.dn{background:rgba(255,93,93,.14);color:#ff9d9d}
.delta .when{color:var(--mut);font-weight:500}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:13px;margin-bottom:16px}
.kcard{padding:15px 18px;border-radius:16px}
.kcard .l{font-size:11px;text-transform:uppercase;letter-spacing:.9px;color:var(--mut)}
.kcard .v{font-size:24px;font-weight:750;margin-top:5px}
h3{font-size:14px;font-weight:700;letter-spacing:-.1px;margin:22px 0 10px;display:flex;align-items:center;gap:8px}
h3 .hint{font-weight:400;font-size:12px;color:var(--mut)}
.panel{border-radius:16px;overflow:hidden}
table{width:100%;border-collapse:collapse;font-size:13.5px}
td,th{padding:10px 14px;border-bottom:1px solid rgba(255,255,255,.045);text-align:left;vertical-align:middle}
tr:last-child td{border-bottom:0}
th{color:var(--mut);font-weight:600;font-size:11px;text-transform:uppercase;letter-spacing:.7px}
tr:hover td{background:rgba(255,255,255,.02)}
.rt{display:inline-flex;align-items:center;gap:5px;border-radius:8px;padding:2px 9px;font-size:11.5px;font-weight:700;letter-spacing:.4px}
.r-C{background:rgba(154,165,160,.15);color:#b8c2bd}.r-PC{background:rgba(88,166,255,.14);color:#7cb8ff}
.r-R{background:rgba(49,196,111,.14);color:var(--acc2)}.r-SR{background:rgba(176,108,255,.16);color:#c9a0ff}
.r-UR{background:rgba(255,140,66,.15);color:#ffa76b}
.r-L{background:linear-gradient(135deg,rgba(232,195,74,.22),rgba(232,195,74,.08));color:#f2d876;box-shadow:0 0 12px rgba(232,195,74,.22)}
.shiny{color:var(--or);text-shadow:0 0 8px rgba(232,195,74,.5)}
.btn{border-radius:12px;padding:9px 16px;font-weight:650;cursor:pointer;font-size:13px;font-family:inherit;
transition:all .15s;color:var(--txt);background:rgba(255,255,255,.06);border:1px solid var(--line)}
.btn:hover{filter:brightness(1.18)}.btn:active{transform:scale(.96)}
.btn:disabled{opacity:.4;cursor:default;transform:none}
.btn.ok{background:linear-gradient(135deg,#2fb768,#3bd97b);color:#04130a;border-color:transparent;box-shadow:0 4px 16px rgba(49,196,111,.28)}
.btn.gh{background:rgba(255,255,255,.05)}
.btn.dg{background:rgba(255,93,93,.12);color:#ff9d9d;border-color:rgba(255,93,93,.35)}
.btn.armed{background:linear-gradient(135deg,#e8c34a,#f2d876);color:#241c02;border-color:transparent;box-shadow:0 4px 16px rgba(232,195,74,.3)}
.pcard{display:flex;gap:16px;align-items:center;padding:16px 18px;border-radius:16px;margin-bottom:10px;flex-wrap:wrap}
.pc-h{flex:1;min-width:220px}
.pc-h .ttl{font-weight:700;font-size:15px;letter-spacing:-.1px}
.pc-h .det{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px;align-items:center}
.chip{background:rgba(255,255,255,.05);border:1px solid var(--line);border-radius:8px;padding:2px 9px;font-size:12px;color:#c6cec6}
.chip.or{color:var(--or)}.chip.gr{color:var(--acc2)}
.pc-a{display:flex;gap:8px;flex-wrap:wrap}
.seg{display:inline-flex;gap:2px;background:rgba(255,255,255,.05);border:1px solid var(--line);border-radius:12px;padding:3px}
.seg button{background:transparent;border:0;color:var(--mut);border-radius:9px;padding:6px 15px;font-size:12.5px;font-weight:600;
cursor:pointer;font-family:inherit}
.seg button.on{background:rgba(255,255,255,.1);color:var(--txt)}
.lg{display:flex;gap:10px;align-items:baseline;padding:7.5px 14px;border-bottom:1px solid rgba(255,255,255,.035);font-size:13px}
.lg:last-child{border-bottom:0}
.lg .t{color:var(--mut);font-size:11.5px;flex:none;width:44px}
.lg .dot{flex:none;width:7px;height:7px;border-radius:50%;background:#3a403a;position:relative;top:-1px}
.dot.g{background:var(--acc);box-shadow:0 0 8px rgba(49,196,111,.6)}
.dot.r{background:var(--rouge);box-shadow:0 0 8px rgba(255,93,93,.6)}
.dot.o{background:var(--or);box-shadow:0 0 8px rgba(232,195,74,.6)}
.lg code{font-size:11.5px;color:#a8b2a8;word-break:break-all}
.evtag{color:var(--mut);font-size:11px}
.robot{display:flex;align-items:center;gap:14px;padding:14px 18px;border-radius:16px;margin-bottom:9px}
.pulse{width:10px;height:10px;border-radius:50%;flex:none}
.pulse.ok{background:var(--acc);box-shadow:0 0 0 0 rgba(49,196,111,.5);animation:pl 2s infinite}
.pulse.ko{background:var(--rouge)}
@keyframes pl{0%{box-shadow:0 0 0 0 rgba(49,196,111,.45)}70%{box-shadow:0 0 0 9px rgba(49,196,111,0)}100%{box-shadow:0 0 0 0 rgba(49,196,111,0)}}
.empty{padding:42px 20px;text-align:center;color:var(--mut)}
.empty .sym{font-size:30px;margin-bottom:10px;opacity:.5}
.acard{flex:1;min-width:240px;padding:18px 20px;border-radius:16px}
.acard .l{font-size:11px;text-transform:uppercase;letter-spacing:.9px;color:var(--mut);margin-bottom:12px}
.acard p{margin:9px 0}
.note{font-size:12px;color:var(--mut);margin-top:10px;line-height:1.5}
canvas{width:100%;height:150px;display:block}
.sparkwrap{padding:16px 18px 10px;border-radius:16px}
.dl{position:fixed;right:26px;bottom:22px;z-index:9}
#login{position:fixed;inset:0;z-index:20;display:flex;align-items:center;justify-content:center;background:var(--bg)}
#login::before{content:'';position:absolute;width:520px;height:520px;border-radius:50%;filter:blur(120px);opacity:.16;
background:radial-gradient(circle,#31c46f,transparent 70%)}
.lcard{position:relative;width:350px;padding:42px 36px 34px;border-radius:26px;text-align:center}
.lcard .logo{margin-bottom:6px;font-size:26px}
.lcard p{color:var(--mut);font-size:13px;margin-bottom:20px}
.lcard input{width:100%;background:rgba(255,255,255,.05);border:1px solid var(--line);color:var(--txt);border-radius:14px;
padding:13px;font-size:24px;letter-spacing:14px;text-align:center;text-indent:14px;margin-bottom:16px;outline:0;font-family:inherit}
.lcard input:focus{border-color:rgba(49,196,111,.5);box-shadow:0 0 0 4px rgba(49,196,111,.12)}
.lcard .btn{width:100%;padding:13px;font-size:15px}
#lerr{color:#ff9d9d;margin-top:12px;min-height:16px}
input{font-family:inherit}
.fiche{position:fixed;inset:0;z-index:30;display:flex;align-items:center;justify-content:center;background:rgba(0,0,0,.55);backdrop-filter:blur(6px)}
.fbox{width:min(760px,94vw);max-height:88vh;overflow-y:auto;padding:24px 26px;border-radius:24px;display:flex;gap:20px;flex-wrap:wrap}
.fimg{width:190px;height:250px;border-radius:16px;object-fit:cover;background:#171a17;border:1px solid var(--line);flex:none}
.fimg.ph{display:flex;align-items:center;justify-content:center;font-size:44px;color:#2c312c}
.fbody{flex:1;min-width:260px}
.fbody h2{font-size:20px;letter-spacing:-.3px;margin-bottom:8px}
.fstats{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0 14px}
.fsec{font-size:11px;text-transform:uppercase;letter-spacing:.9px;color:var(--mut);margin:14px 0 6px}
.frow{display:flex;justify-content:space-between;padding:5px 0;border-bottom:1px solid rgba(255,255,255,.04);font-size:13px}
.frow span:last-child{font-weight:600}
.fclose{position:absolute;top:14px;right:16px;background:rgba(255,255,255,.06);border:1px solid var(--line);border-radius:10px;
color:var(--txt);width:32px;height:32px;cursor:pointer;font-size:15px}
.fbox{position:relative}
.fcolimg{flex:none;width:190px;display:flex;flex-direction:column;gap:8px}
.fcolimg .fimg{width:190px}
.fad{display:flex;justify-content:space-between;font-size:12px;color:var(--mut);padding:0 4px}
.fad b{color:var(--txt)}
.fsum{font-size:13px;line-height:1.55;color:#c8d0c8;margin:10px 0;max-height:130px;overflow-y:auto}
.ftabs{display:flex;gap:6px;margin:12px 0 4px}
.fbtn{background:rgba(255,255,255,.05);border:1px solid var(--line);color:var(--mut);border-radius:10px;
padding:7px 16px;font-size:13px;cursor:pointer;font-family:inherit;font-weight:600}
.fbtn.on{background:rgba(49,196,111,.14);color:var(--acc2);border-color:rgba(49,196,111,.35)}
.fmar{display:grid;grid-template-columns:repeat(auto-fit,minmax(105px,1fr));gap:8px;margin:12px 0}
.fmar div{background:rgba(255,255,255,.04);border:1px solid var(--line);border-radius:12px;padding:9px 11px}
.fmar .l{font-size:10px;text-transform:uppercase;letter-spacing:.7px;color:var(--mut)}
.fmar .v{font-size:15px;font-weight:700;margin-top:3px}
.tclick{cursor:pointer}
.tclick:hover{color:var(--acc2)}
@media(max-width:820px){nav{width:70px}nav a span.tx,.logo small,nav .foot{display:none}.logo{font-size:17px}}
</style></head><body>
<div id="login"><div class="lcard glass">
<div class="logo"><span class="w">Wiki</span>Panneau</div>
<p>Espace priv&eacute; &mdash; entre ton code PIN</p>
<input id="pin" type="password" inputmode="numeric" maxlength="4" placeholder="&bull;&bull;&bull;&bull;" autocomplete="off">
<button class="btn ok" onclick="login()">Entrer</button>
<div id="lerr"></div></div></div>
<nav id="nav" style="display:none">
<div class="logo"><span class="w">Wiki</span>Panneau<small>Centre de contr&ocirc;le &middot; v7</small></div>
<a data-t="port" class="on"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M3 17l5-6 4 3 6-8 3 4"/></svg><span class="tx">Portefeuille</span></a>
<a data-t="val"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 12l2 2 4-5"/><circle cx="12" cy="12" r="9"/></svg><span class="tx">&Agrave; valider</span><span class="bdg hot" id="bval">0</span></a>
<a data-t="acc"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 3"/></svg><span class="tx">Accept&eacute;es</span><span class="bdg" id="bacc">0</span></a>
<a data-t="ventes"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18l-2 9H5L3 6z"/><circle cx="9" cy="20" r="1"/><circle cx="17" cy="20" r="1"/></svg><span class="tx">Ventes</span><span class="bdg" id="bven">0</span></a>
<a data-t="opp"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M13 2L4 14h6l-1 8 9-12h-6l1-8z"/></svg><span class="tx">Opportunit&eacute;s</span></a>
<a data-t="logs"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 6h16M4 12h16M4 18h10"/></svg><span class="tx">Logs</span></a>
<a data-t="sante"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 21C7 17 3 13.5 3 9.5 3 7 5 5 7.5 5c1.7 0 3.3.9 4.5 2.4C13.2 5.9 14.8 5 16.5 5 19 5 21 7 21 9.5c0 4-4 7.5-9 11.5z"/></svg><span class="tx">Sant&eacute;</span></a>
<a data-t="act"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="3"/><path d="M19 12a7 7 0 00-.2-1.6l2-1.6-2-3.4-2.4 1a7 7 0 00-2.8-1.6L13.2 2h-2.4l-.4 2.8a7 7 0 00-2.8 1.6l-2.4-1-2 3.4 2 1.6A7 7 0 005 12c0 .5.1 1.1.2 1.6l-2 1.6 2 3.4 2.4-1a7 7 0 002.8 1.6l.4 2.8h2.4l.4-2.8a7 7 0 002.8-1.6l2.4 1 2-3.4-2-1.6c.1-.5.2-1.1.2-1.6z"/></svg><span class="tx">Actions</span></a>
<div class="foot">Wikibidous r&eacute;els<br><b id="fwb">&mdash;</b> wb</div>
</nav>
<main id="main" style="display:none"></main>
<script>
let tok=sessionStorage.tok||"",S=null,tab="port",brut=false;
const $=q=>document.querySelector(q);
const TITRE={port:"Portefeuille",val:"À valider",acc:"Acceptées — en file",ventes:"Ventes",opp:"Opportunités",logs:"Logs",sante:"Santé des robots",act:"Actions système"};
const RCOL={C:"C",PC:"PC",R:"R",SR:"SR",UR:"UR",L:"L"};
const SEV={sale_settled:"g",post_done:"g",pack_opened:"g",proposal_queued:"o",reprice_due:"o",waiting_regen:"o",
listing_rejected:"r",human_verification_required:"r",drain_stopped_human_check:"r",session_failed:"r",session_expired:"r",
http_error:"r",post_error:"r",pack_open_uncertain:"r",pack_open_bad_response:"r",dry_run_blocked_write:"o"};
async function login(){let r=await fetch('/api/login',{method:'POST',body:JSON.stringify({pin:$('#pin').value})});
let j=await r.json();if(j.ok){tok=j.tok;sessionStorage.tok=tok;boot()}else{$('#lerr').textContent='Mauvais PIN';$('#pin').value='';$('#pin').focus()}}
function h(t){return String(t??'').replace(/[<>&]/g,c=>({'<':'&lt;','>':'&gt;','&':'&amp;'}[c]))}
function n(x){return(x==null)?'—':Number(x).toLocaleString('fr-FR')}
function rt(r){return '<span class="rt r-'+h(RCOL[r]||'C')+'">'+h(r||'?')+'</span>'}
function ecart(){if(!S||!S.vu_at)return null;let ms=Date.now()-new Date(S.vu_at),m=Math.floor(ms/6e4);
if(m<1)return'à l’instant';if(m<60)return'il y a '+m+' min';let hh=Math.floor(m/60);if(hh<24)return'il y a '+hh+' h';return'il y a '+Math.floor(hh/24)+' j'}
async function load(){try{let r=await fetch('/api/state',{headers:{'X-Auth':tok}});if(r.status==401){out();return}S=await r.json();render()}catch(e){}}
function out(){sessionStorage.clear();location.reload()}
async function post(p,b){let r=await fetch(p,{method:'POST',headers:{'X-Auth':tok,'Content-Type':'application/json'},body:JSON.stringify(b)});
if(r.status==401){out();return{}}return r.json()}
function arm(btn,fn){let old=btn.textContent;if(btn.dataset.armed){btn.dataset.armed='';btn.classList.remove('armed');btn.disabled=true;fn().then(()=>load())}
else{btn.dataset.armed='1';btn.classList.add('armed');btn.textContent='Confirmer ?';setTimeout(()=>{btn.textContent=old;btn.classList.remove('armed');delete btn.dataset.armed},2600)}}
function busy(){return !!document.querySelector('.btn.armed,[data-armed="1"]')}
function deltaPort(){if(!S||!S.vu_at||!S.portfolio.hist.length)return null;
let vu=S.vu_at.slice(0,10),ref=null;for(let p of S.portfolio.hist){if(p[0]>=vu){ref=p[1];break}}
if(ref==null)ref=S.portfolio.hist[0][1];return S.portfolio.total-ref}
function top5(key,desc){return [...S.top].sort((a,b)=>(b[key]-a[key])*(desc?1:-1)).slice(0,5)}
function spark(){let c=document.getElementById('spark');if(!c)return;let dpr=window.devicePixelRatio||1;
let w=c.clientWidth,ht=150;c.width=w*dpr;c.height=ht*dpr;let x=c.getContext('2d');x.scale(dpr,dpr);x.clearRect(0,0,w,ht);
let d=S.portfolio.hist.map(p=>p[1]).filter(v=>v!=null);if(d.length<2){x.fillStyle='#8b958b';x.font='12px system-ui';
x.fillText('Pas encore assez de points — la courbe apparaîtra bientôt.',14,ht/2);return}
let mn=Math.min(...d),mx=Math.max(...d),pad=(mx-mn)*0.15||1;mn-=pad;mx+=pad;
let px=i=>12+(w-24)*i/(d.length-1),py=v=>ht-18-(ht-30)*(v-mn)/(mx-mn);
let gr=x.createLinearGradient(0,0,0,ht);gr.addColorStop(0,'rgba(49,196,111,.30)');gr.addColorStop(1,'rgba(49,196,111,0)');
x.beginPath();x.moveTo(px(0),py(d[0]));d.forEach((v,i)=>x.lineTo(px(i),py(v)));
x.lineTo(px(d.length-1),ht);x.lineTo(px(0),ht);x.closePath();x.fillStyle=gr;x.fill();
x.beginPath();d.forEach((v,i)=>i?x.lineTo(px(i),py(v)):x.moveTo(px(i),py(v)));
x.strokeStyle='#31c46f';x.lineWidth=2.2;x.lineJoin='round';x.stroke();
let lx=px(d.length-1),ly=py(d[d.length-1]);x.beginPath();x.arc(lx,ly,3.6,0,7);x.fillStyle='#7ce8a8';x.fill()}
function topTable(rows){return '<table><tr><th>Carte</th><th>Rareté</th><th>Est.</th><th>Copies</th><th>Potentiel</th></tr>'+
rows.map(t=>'<tr><td><b class="tclick" data-fiche="'+h(t[7])+'">'+h(t[0])+'</b>'+(t[2]?' <span class="shiny">✦</span>':'')+'</td><td>'+rt(t[1])+'</td><td style="color:var(--or)">'+n(t[3])+'</td><td>'+n(t[4])+'</td><td>'+(t[5]>0?'+':'')+n(t[5])+'</td></tr>').join('')+'</table>'}
function hero(){let d=deltaPort();
return '<div class="hero glass"><div><div class="lab">Valeur estimée du portefeuille</div>'+
'<div class="big">'+n(S.portfolio.total)+' wb</div>'+
(d==null?'':'<div class="delta '+(d>=0?'up':'dn')+'">'+(d>=0?'▲ +':'▼ ')+n(Math.round(d))+' wb <span class="when">depuis ta dernière visite ('+h(ecart())+')</span></div>')+
'</div><div style="text-align:right"><button class="btn gh" data-sys="vu">Marquer comme vu</button>'+
'<div class="note">Le delta repart de zéro à chaque clic ou fermeture prolongée.</div></div></div>'}
function render(){
if(!S)return;$('#nav').style.display='flex';$('#main').style.display='block';$('#login').style.display='none';
$('#bval').textContent=S.pending.length;$('#bacc').textContent=S.accepted.length;$('#bven').textContent=S.listings.length;
$('#fwb').textContent=n(S.balance);document.title=(S.pending.length?'('+S.pending.length+') ':'')+'WikiPanneau';
let m=$('#main');
let top='<div class="top"><div><h2>'+TITRE[tab]+'</h2><div class="sub">'+S.robots.filter(r=>r.vivant).length+'/'+S.robots.length+' robots actifs · maj auto 5 s</div></div>'+
'<div class="pills"><div class="pill2 rr"><div class="l">wb réels</div><div class="v">'+n(S.balance)+'</div></div>'+
'<div class="pill2 or"><div class="l">estimé</div><div class="v">'+n(S.portfolio.total)+'</div></div>'+
'<div class="pill2"><div class="l">cartes</div><div class="v">'+n(S.portfolio.n_cards)+'</div></div></div></div>';
let human=S.human_check?'<div class="banner"><b>⚠ Vérification humaine requise</b><span>Le site demande un captcha (détectée à '+S.human_check+') — complète-le dans Firefox puis relance les robots si besoin.</span><a href="https://www.wiki-masters.com/" target="_blank">Ouvrir wiki-masters.com ↗</a></div>':'';
if(tab=='port'){
m.innerHTML=top+human+hero()+
'<div class="sparkwrap glass"><div style="font-size:11px;text-transform:uppercase;letter-spacing:.9px;color:var(--mut);margin-bottom:8px">Évolution (30 derniers jours)</div><canvas id="spark"></canvas></div>'+
'<h3>Top 5 valeurs <span class="hint">estimation × copies</span></h3><div class="panel glass">'+topTable([...S.top].sort((a,b)=>b[3]*b[4]-a[3]*a[4]).slice(0,5))+'</div>'+
'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:13px">'+
'<div><h3>Top 5 croissance <span class="hint">potentiel de hausse</span></h3><div class="panel glass">'+topTable(top5(5,true))+'</div></div>'+
'<div><h3>Top 5 essoufflées <span class="hint">candidats à la vente</span></h3><div class="panel glass">'+topTable(top5(5,false))+'</div></div></div>'}
else if(tab=='val'){
m.innerHTML=top+human+'<div class="note" style="margin-bottom:14px">✓ <b>Accepter</b> = la carte rejoint la file, l’algo la listera au meilleur moment (aucun délai max) · ⚡ <b>Express</b> = mise en vente immédiate 10 min · ✗ <b>Non</b> = refus définitif (blacklist par ID)</div>'+
(S.pending.length?'':'<div class="empty glass" style="margin-top:14px"><div class="sym">✓</div>Rien à valider pour le moment.<br>Les nouvelles propositions arrivent ici automatiquement.</div>')+
S.pending.map(p=>'<div class="pcard glass"><div class="pc-h"><div class="ttl tclick" data-fiche="'+h(p[1])+'">'+h(p[2])+(p[3]=='L'?' <span class="shiny">✦</span>':'')+'</div>'+
'<div class="det"><span class="rt r-'+h(RCOL[p[3]]||'C')+'">'+h(p[3])+'</span><span class="chip" style="color:var(--or)">est '+n(p[4])+'</span><span class="chip">conf '+p[5]+'</span><span class="chip">départ '+n(p[6])+' wb</span><span class="chip">durée '+(p[7]??60)+' min</span><span class="chip" style="color:var(--acc2)">score '+p[8]+'</span></div></div>'+
'<div class="pc-a"><button class="btn ok" data-val="'+p[0]+'" data-act="ok" data-mode="defaut">✓ Accepter</button>'+
'<button class="btn gh" data-val="'+p[0]+'" data-act="ok" data-mode="express">⚡ Express</button>'+
'<button class="btn dg" data-val="'+p[0]+'" data-act="non">✗ Non</button></div></div>').join('')}
else if(tab=='acc'){
m.innerHTML=top+human+(S.accepted.length?'':'<div class="empty glass"><div class="sym">⏳</div>File vide — accepte des cartes dans « À valider ».</div>')+
S.accepted.map(p=>'<div class="pcard glass"><div class="pc-h"><div class="ttl tclick" data-fiche="'+h(p[1])+'">'+h(p[2])+(p[3]=='L'?' <span class="shiny">✦</span>':'')+'</div>'+
'<div class="det"><span class="rt r-'+h(RCOL[p[3]]||'C')+'">'+h(p[3])+'</span><span class="chip" style="color:var(--or)">est '+n(p[4])+'</span><span class="chip">départ '+n(p[5])+' wb</span><span class="chip">depuis '+(p[8]||'').slice(11,16)+'</span></div></div>'+
'<div class="pc-a"><span class="chip" style="color:var(--acc2)">l’algo liste dès qu’un slot se libère</span></div></div>').join('')}
else if(tab=='ventes'){
let b=S.bilan||[0,0,0];
m.innerHTML=top+human+
'<div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(240px,1fr))">'+
'<div class="acard glass"><div class="l">Cartes vendues</div><p style="font-size:27px;font-weight:800;margin:4px 0">'+b[0]+'</p><div class="note">ench&egrave;res r&eacute;gl&eacute;es (statut vendu)</div></div>'+
'<div class="acard glass"><div class="l">Gain vs prix de d&eacute;part</div><p style="font-size:27px;font-weight:800;margin:4px 0;color:'+(b[1]>=0?'var(--acc2)':'#ff9d9d')+'">'+(b[1]>=0?'+':'')+n(Math.round(b[1]*10)/10)+' wb</p><div class="note">ce que les ventes t\u2019ont rapport&eacute; vs ton prix affich&eacute;</div></div>'+
'<div class="acard glass"><div class="l">Gain vs estimation algo</div><p style="font-size:27px;font-weight:800;margin:4px 0;color:'+(b[2]>=0?'var(--acc2)':'#ff9d9d')+'">'+(b[2]>=0?'+':'')+n(Math.round(b[2]*10)/10)+' wb</p><div class="note">&gt; 0 : l\u2019algo a sous-estim&eacute;, tu vends plus cher que pr&eacute;vu</div></div></div>'+
'<h3>Ench&egrave;res en cours <span class="hint">max 5 slots serveur : la file se draine au fur et &agrave; mesure</span></h3>'+
(S.listings.length?'<div class="panel glass"><table><tr><th>Carte</th><th>Estimation</th><th>D&eacute;part</th><th>Dur&eacute;e</th><th>List&eacute;e &agrave;</th></tr>'+
S.listings.map(l=>'<tr><td class="ttl tclick" data-fiche="'+h(l[0])+'">'+h(l[4])+'</td><td>'+(l[5]==null?'&mdash;':n(l[5])+' wb')+'</td><td>'+n(l[1])+' wb</td><td>'+l[2]+' min</td><td>'+(l[3]||'').slice(11,16)+'</td></tr>').join('')+'</table></div>'
:'<div class="empty glass">Aucune ench&egrave;re active &mdash; accepte des cartes dans &laquo; &Agrave; valider &raquo;, l\u2019algo les liste d&egrave;s qu\u2019un slot se lib&egrave;re.</div>')+
'<h3>Ventes termin&eacute;es <span class="hint">25 derni&egrave;res</span></h3>'+
(S.vendues.length?'<div class="panel glass"><table><tr><th>Carte</th><th>Raret&eacute;</th><th>D&eacute;part</th><th>Vendu</th><th>Gain</th><th>&Agrave;</th></tr>'+
S.vendues.map(v=>{let g=Math.round((v[4]-v[3])*10)/10;return '<tr><td class="ttl tclick" data-fiche="'+h(v[0])+'">'+h(v[1])+'</td><td><span class="rt r-'+h(RCOL[v[2]]||'C')+'">'+h(v[2])+'</span></td><td>'+n(v[3])+' wb</td><td><b>'+n(v[4])+' wb</b></td><td style="font-weight:700;color:'+(g>=0?'var(--acc2)':'#ff9d9d')+'">'+(g>=0?'+':'')+n(g)+'</td><td>'+(v[6]||'').slice(11,16)+'</td></tr>'}).join('')+'</table></div>'
:'<div class="empty glass">Aucune vente termin&eacute;e pour l\u2019instant &mdash; les ench&egrave;res durent 10 &agrave; 30 min, le bilan se remplit d&egrave;s la premi&egrave;re vente.</div>')}
else if(tab=='opp'){
m.innerHTML=top+human+(S.opps.length?'':'<div class="empty glass"><div class="sym">⚡</div>Aucune opportunité en cours — normal, les vraies aubaines sont rares.</div>')+
S.opps.map(o=>'<div class="lg glass" style="border-radius:12px;margin-bottom:8px"><span class="dot '+(o.event=='snipe_candidate'?'o':'g')+'"></span><b>'+(o.event=='snipe_candidate'?'🎯 Snipe':'🔁 Flip')+'</b><span>'+h(o.msg)+'</span></div>').join('')}
else if(tab=='logs'){
m.innerHTML=top+human+'<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px"><span class="note">Chaque événement est traduit et expliqué.</span><div class="seg"><button class="'+(brut?'':'on')+'" onclick="brut=false;render()">Clair</button><button class="'+(brut?'on':'')+'" onclick="brut=true;render()">Brut</button></div></div>'+
'<div class="panel glass">'+S.logs.map(l=>brut
?'<div class="lg"><span class="t">'+l.ts+'</span><code>'+h(l.raw)+'</code></div>'
:'<div class="lg"><span class="t">'+l.ts+'</span><span class="dot '+(SEV[l.event]||'')+'"></span><span><b>'+h(l.trad)+'</b> <span class="evtag">('+h(l.event)+')</span></span></div>').join('')+'</div>'}
else if(tab=='sante'){
m.innerHTML=top+human+S.robots.map(r=>'<div class="robot glass"><span class="pulse '+(r.vivant?'ok':'ko')+'"></span><b>'+h(r.nom.replace('.log',''))+'</b><span style="color:var(--mut);font-size:12.5px">dernière activité il y a '+r.age_min+' min</span>'+
'<span style="margin-left:auto;font-size:12.5px;font-weight:700;color:'+(r.vivant?'var(--acc2)':'#ff9d9d')+'">'+(r.vivant?'actif':'silencieux')+'</span></div>').join('')+
'<div class="note">Pastille verte pulsante = le robot a écrit dans son log il y a moins de 15 min.</div>'}
else if(tab=='act'){
m.innerHTML=top+human+'<div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(260px,1fr))">'+
'<div class="acard glass"><div class="l">Robots</div><p><button class="btn dg" data-sys="stop">⏻ Stopper les robots</button></p><p><button class="btn gh" data-sys="relancer">↻ Relancer les robots</button></p><div class="note">Stop = arrêt propre sous 60 s (stop.txt). Relancer = redémarre toute la chaîne.</div></div>'+
'<div class="acard glass"><div class="l">Paquets</div><p><button class="btn ok" data-sys="pack">Ouvrir un paquet</button></p><div class="note">'+(S.allow_writes?'Écritures autorisées (double verrou actif).':'⚠ ALLOW_WRITES=0 : écritures bloquées.')+'</div></div></div>'+
'<h3>Enchères en cours <span class="hint">annulation possible</span></h3>'+
(S.listings.length?'':'<div class="empty glass">Aucune enchère active.</div>')+
'<div class="panel glass"><table><tr><th>Carte</th><th>Départ</th><th>Durée</th><th>Listée à</th><th></th></tr>'+
S.listings.map(l=>'<tr><td class="ttl tclick" data-fiche="'+h(l[0])+'">'+h(l[4])+'</td><td>'+n(l[1])+' wb</td><td>'+l[2]+' min</td><td>'+(l[3]||'').slice(11,16)+'</td><td><button class="btn dg" data-sys="annuler" data-id="'+l[0]+'">Annuler</button></td></tr>').join('')+'</table></div>'}
}
function sysAct(btn,type,id){arm(btn,()=>post('/api/action',{type:type,id:id}).then(j=>{
if(j.err)alert(j.err);else if(j.ok&&j.cartes)alert(j.ok+' : '+j.cartes.join(' | '))}))}
async function fiche(id){
try{
let r=await fetch('/api/card/'+id,{headers:{'X-Auth':tok}});
if(r.status==401){out();return}
let c=await r.json();
if(c.err){alert(c.err);return}
let m=c.meta||{};
let sum='';
try{if(m.wt){let wr=await fetch('https://fr.wikipedia.org/api/rest_v1/page/summary/'+encodeURIComponent(m.wt),{headers:{'Accept':'application/json'}});if(wr.ok){let wj=await wr.json();sum=wj.extract||''}}}catch(e){}
let old=document.querySelector('.fiche');if(old)old.remove();
let img=m.img?'<img class="fimg" src="'+h(m.img)+'">':'<div class="fimg ph">?</div>';
function row(l,v){return v==null?'':'<div class="frow"><span>'+l+'</span><span>'+v+'</span></div>'}
let det='';
det+=row('Estimation actuelle',c.est==null?'':'<b style="color:var(--or)">'+n(c.est)+' wb</b>');
det+=row('Potentiel de croissance',c.pot==null?'':n(c.pot)+'/100');
det+=row('Recommandation du bot',c.reco?h(c.reco):'—');
det+=row('Exemplaires en collection',n(c.copies));
det+=row('Vues Wikipédia (30 j)',n(c.pv??m.pv));
det+=row('Score de qualité (Q-Score)',n(c.q??m.q));
if(m.atk!=null||m.df!=null)det+=row('Attaque / Défense',(m.atk??'—')+' / '+(m.df??'—'));
let wk=(c.hist||[]).filter(x=>x[0]=='weekly'&&x[2]!=null);
let last=wk[wk.length-1],prev=wk[wk.length-2];
let varpct=(last&&prev&&prev[2])?Math.round((last[2]-prev[2])/prev[2]*1000)/10:null;
let lo=wk.length?Math.min.apply(null,wk.map(x=>x[3])):null;
let hi=wk.length?Math.max.apply(null,wk.map(x=>x[4])):null;
let nv=wk.length?wk.reduce((a,x)=>a+(x[5]||0),0):0;
let sales=(c.sales||[]);
let slist=sales.length?'<div class="fsec">Dernières ventes réelles</div>'+sales.map(s=>
'<div class="frow"><span>'+(s[1]||'').slice(0,16).replace('T',' ')+'</span><span style="color:var(--acc2)">'+n(s[0])+' wb'+(s[2]?' <span class="evtag">'+h(s[2])+'</span>':'')+'</span></div>').join('')
:'<div class="note">Aucune vente enregistrée pour cette carte.</div>';
let wiki=m.wiki?'<a href="'+h(m.wiki)+'" target="_blank" style="color:var(--acc2);font-size:13px">Article Wikipédia ↗</a>':'';
let d=document.createElement('div');d.className='fiche';
d.innerHTML='<div class="fbox glass"><button class="fclose" data-close="1">✕</button>'+
'<div class="fcolimg">'+img+((m.atk!=null||m.df!=null)?'<div class="fad"><span>ATK <b>'+n(m.atk)+'</b></span><span>DEF <b>'+n(m.df)+'</b></span></div>':'')+'</div>'+
'<div class="fbody"><h2>'+h(c.title)+(c.shiny?' <span class="shiny">✦ shiny</span>':'')+'</h2>'+wiki+
'<div class="ftabs"><button class="fbtn on" data-ftab="det">Détails</button><button class="fbtn" data-ftab="mar">Marché</button></div>'+
'<div id="fpane-det"><div class="fstats">'+rt(c.rarity)+'<span class="chip">'+n(c.copies)+' exemplaire'+(c.copies>1?'s':'')+'</span></div>'+det+
(sum?'<div class="fsum">'+h(sum)+'</div>':'')+'</div>'+
'<div id="fpane-mar" style="display:none"><div class="fmar">'+
'<div><div class="l">Moyenne semaine</div><div class="v" style="color:var(--or)">'+(last?n(last[2])+' wb':'—')+'</div></div>'+
'<div><div class="l">Variation</div><div class="v" style="color:'+(varpct==null?'var(--mut)':(varpct>=0?'var(--acc2)':'#ff9d9d'))+'">'+(varpct==null?'—':(varpct>=0?'+':'')+varpct+' %')+'</div></div>'+
'<div><div class="l">Plus bas</div><div class="v">'+(lo==null?'—':n(lo))+'</div></div>'+
'<div><div class="l">Plus haut</div><div class="v">'+(hi==null?'—':n(hi))+'</div></div>'+
'<div><div class="l">Ventes</div><div class="v">'+n(nv)+'</div></div></div>'+
'<div class="fsec">Évolution des prix</div><div class="sparkwrap glass" style="padding:10px"><canvas id="fchart"></canvas></div>'+
slist+'</div></div></div>';
d.onclick=e=>{
if(e.target===d||(e.target.closest&&e.target.closest('[data-close]'))){d.remove();return}
let tb=e.target.closest&&e.target.closest('[data-ftab]');
if(tb){d.querySelectorAll('[data-ftab]').forEach(b=>b.classList.toggle('on',b===tb));
d.querySelector('#fpane-det').style.display=tb.dataset.ftab=='det'?'':'none';
d.querySelector('#fpane-mar').style.display=tb.dataset.ftab=='mar'?'':'none';
if(tb.dataset.ftab=='mar')fchart(c,sales)}};
document.body.appendChild(d);
if(sum)fchart(c,sales);
}catch(e){alert('Erreur fiche : '+e)}}
function fchart(c,sales){let cv=document.getElementById('fchart');if(!cv)return;let dpr=window.devicePixelRatio||1;
let w=cv.clientWidth||600,ht=120;cv.width=w*dpr;cv.height=ht*dpr;let x=cv.getContext('2d');x.scale(dpr,dpr);x.clearRect(0,0,w,ht);
let pts=(sales||[]).map(s=>({t:new Date(s[1]).getTime(),p:s[0]})).filter(p=>p.p!=null&&p.t).sort((a,b)=>a.t-b.t);
let hb=(c.hist||[]).filter(r=>r[0]=='weekly'&&r[2]!=null).map(r=>({t:new Date(r[1]).getTime(),p:r[2]}));
let all=pts.concat(hb);if(all.length<2){x.fillStyle='#8b958b';x.font='12px system-ui';x.fillText('Pas encore d historique — la sonde price-history le remplira.',12,ht/2);return}
let mn=Math.min(...all.map(p=>p.p)),mx=Math.max(...all.map(p=>p.p)),pad=(mx-mn)*0.15||1;mn-=pad;mx+=pad;
let t0=all[0].t,t1=all[all.length-1].t||t0+1;
let px=t=>12+(w-24)*(t-t0)/(t1-t0),py=v=>ht-14-(ht-26)*(v-mn)/(mx-mn);
if(hb.length>1){x.beginPath();hb.forEach((p,i)=>i?x.lineTo(px(p.t),py(p.p)):x.moveTo(px(p.t),py(p.p)));
x.strokeStyle='rgba(232,195,74,.55)';x.lineWidth=1.6;x.stroke()}
if(pts.length){x.beginPath();pts.forEach((p,i)=>i?x.lineTo(px(p.t),py(p.p)):x.moveTo(px(p.t),py(p.p)));
x.strokeStyle='#31c46f';x.lineWidth=2.2;x.stroke();
pts.forEach(p=>{x.beginPath();x.arc(px(p.t),py(p.p),2.8,0,7);x.fillStyle='#7ce8a8';x.fill()})}
x.fillStyle='#8b958b';x.font='10px system-ui';x.fillText(n(Math.round(mx-pad))+' wb',4,10);x.fillText(n(Math.round(mn+pad))+' wb',4,ht-2)}
function val(btn,id,action,mode){arm(btn,()=>post('/api/validate',{id:id,action:action,mode:mode}))}
document.querySelectorAll('nav a').forEach(a=>a.onclick=()=>{tab=a.dataset.t;render()});
document.addEventListener('click',function(e){let f=e.target.closest('[data-fiche]');
if(f){fiche(f.dataset.fiche);return}
let b=e.target.closest('[data-val]');
if(b){val(b,+b.dataset.val,b.dataset.act,b.dataset.mode);return}
b=e.target.closest('[data-sys]');if(b)sysAct(b,b.dataset.sys,b.dataset.id)});
document.addEventListener('visibilitychange',()=>{if(document.visibilityState=='visible')load()});
window.addEventListener('resize',()=>{if(tab=='port')spark()});
function boot(){$('#login').style.display='none';$('#nav').style.display='flex';$('#main').style.display='block';load();setInterval(()=>{if(!document.hidden&&!busy())load()},5000)}
if(tok)boot();
</script></body></html>
"""

if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    print("Panneau v7 sur http://127.0.0.1:" + str(PORT) + " — PIN dans .env (PANEL_PIN)")
    srv.serve_forever()
