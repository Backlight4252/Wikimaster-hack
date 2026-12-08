"""Audit navigateur du WikiPanneau - lecture seule.
POST/PUT/PATCH/DELETE bloques sauf /api/login (authentification locale).
Aucun bouton d'action clique. Aucune ecriture sur le compte.
"""
import json, os, sys, time
from playwright.sync_api import sync_playwright

SHOTS = "/workspace/.vibe/audit/screenshots"
os.makedirs(SHOTS, exist_ok=True)
PHASE = sys.argv[1] if len(sys.argv) > 1 else "A"
PIN = sys.argv[2] if len(sys.argv) > 2 else "1234"
BASE_URL = "http://127.0.0.1:8765"

console_msgs = []
page_errors = []
responses = []
blocked = []

def wire(pg):
    pg.on("console", lambda m: console_msgs.append({"type": m.type, "text": m.text[:300]}))
    pg.on("pageerror", lambda e: page_errors.append(str(e)[:300]))
    def on_resp(r):
        try:
            responses.append({"url": r.url[:120], "status": r.status,
                              "method": r.request.method})
        except Exception:
            pass
    pg.on("response", on_resp)
    def route_all(route):
        req = route.request
        m = req.method.upper()
        if m in ("POST", "PUT", "PATCH", "DELETE") and not req.url.endswith("/api/login"):
            blocked.append({"method": m, "url": req.url[:120]})
            route.abort("blocked")
            return
        route.continue_()
    pg.route("**/*", route_all)

def login(pg):
    pg.goto(BASE_URL, wait_until="domcontentloaded", timeout=30000)
    pg.wait_for_timeout(1200)
    pg.fill("#pin", PIN)
    pg.click("#login .btn")
    pg.wait_for_timeout(2500)
    return pg.evaluate("document.getElementById('main') && getComputedStyle(document.getElementById('main')).display")

def dom_info(pg):
    return pg.evaluate("""() => {
      const out = {title: document.title, h2: document.querySelector('.top h2')?.textContent || '',
        sub: document.querySelector('.top .sub')?.textContent || '', sections: [], tables: [],
        kpis: [], buttons: [], canvases: [], empties: [], banners: [], overflowX: document.documentElement.scrollWidth > window.innerWidth + 2};
      document.querySelectorAll('main h3').forEach(h => out.sections.push(h.textContent.trim().slice(0,80)));
      document.querySelectorAll('main table').forEach(t => {
        const ths = [...t.querySelectorAll('th')].map(x => x.textContent.trim());
        const rows = t.querySelectorAll('tbody tr, tr').length;
        out.tables.push({headers: ths, rows});
      });
      document.querySelectorAll('.kcard').forEach(k => out.kpis.push({
        label: k.querySelector('.l')?.textContent.trim(), value: k.querySelector('.v')?.textContent.trim()}));
      document.querySelectorAll('main button, main .btn, main .mini').forEach(b => out.buttons.push({
        text: b.textContent.trim().slice(0,40), disabled: b.disabled, visible: !!(b.offsetWidth||b.offsetHeight)}));
      document.querySelectorAll('main canvas').forEach(c => out.canvases.push({w: c.width, h: c.height}));
      document.querySelectorAll('.empty').forEach(e => out.empties.push(e.textContent.trim().slice(0,120)));
      document.querySelectorAll('.banner').forEach(b => out.banners.push(b.textContent.trim().slice(0,150)));
      return out;
    }""")

def tab_flow(pg, tag, vw, vh):
    results = {}
    tabs = ["port", "val", "acc", "ventes", "logs", "sante"]
    for t in tabs:
        console_msgs.clear(); page_errors.clear(); responses.clear(); blocked.clear()
        pg.evaluate(f"document.querySelector('nav a[data-t={t}]')?.click()")
        try:
            pg.wait_for_timeout(2500)
        except Exception:
            pass
        info = dom_info(pg)
        shot = f"{SHOTS}/{PHASE}_{tag}_{t}.png"
        pg.screenshot(path=shot, full_page=(t == "port"))
        errs = [m for m in console_msgs if m["type"] in ("error", "warning")]
        failed = [r for r in responses if r["status"] >= 400]
        results[t] = {"dom": info, "console_err": errs, "http_fail": failed,
                      "blocked_mutations": blocked}
        print(f"[{PHASE}/{tag}] {t}: sections={len(info['sections'])} tables={len(info['tables'])} "
              f"kpis={len(info['kpis'])} btns={len(info['buttons'])} err_js={len(errs)} "
              f"http4xx={len(failed)} overflowX={info['overflowX']}")
    return results

def measure_styles(pg, tag):
    return pg.evaluate("""() => {
      const cs = el => el ? getComputedStyle(el) : null;
      const nav = cs(document.querySelector('nav')), main = cs(document.querySelector('main'));
      const body = cs(document.body);
      const btn = cs(document.querySelector('.btn'));
      const card = cs(document.querySelector('.kcard') || document.querySelector('.panel'));
      const fs = el => el ? parseFloat(cs(el).fontSize) : null;
      return {
        bodyBg: body.backgroundColor, bodyFont: body.fontFamily.slice(0,60),
        navWidth: nav?.width, navBg: nav?.backgroundColor,
        mainPad: main?.padding,
        btnRadius: btn?.borderRadius, btnFont: btn?.fontSize,
        cardRadius: card?.borderRadius,
        fontSizes: {h2: fs(document.querySelector('.top h2')), h3: fs(document.querySelector('h3')),
                    kpi: fs(document.querySelector('.kcard .v')), td: fs(document.querySelector('td'))},
        colors: {txt: body.color, acc: cs(document.documentElement).getPropertyValue('--acc')},
        viewport: {w: window.innerWidth, h: window.innerHeight, dpr: window.devicePixelRatio}
      };
    }""")

all_results = {"phase": PHASE, "desktop": None, "mobile": None, "styles": {}, "login": {}}

with sync_playwright() as p:
    b = p.chromium.launch(args=["--no-sandbox"])
    ctx = b.new_context(viewport={"width": 1440, "height": 900}, locale="fr-FR")
    pg = ctx.new_page()
    wire(pg)
    t0 = time.time()
    disp = login(pg)
    all_results["login"] = {"display": disp, "seconds": round(time.time()-t0, 1)}
    pg.wait_for_timeout(3000)
    all_results["desktop"] = tab_flow(pg, "desktop", 1440, 900)
    all_results["styles"]["desktop"] = measure_styles(pg, "desktop")
    ctx.close()

    ctx2 = b.new_context(viewport={"width": 390, "height": 844}, locale="fr-FR",
                         is_mobile=True, has_touch=True,
                         user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")
    pg2 = ctx2.new_page()
    wire(pg2)
    disp2 = login(pg2)
    pg2.wait_for_timeout(3000)
    pg2.screenshot(path=f"{SHOTS}/{PHASE}_mobile_port.png", full_page=True)
    all_results["mobile"] = tab_flow(pg2, "mobile", 390, 844)
    all_results["styles"]["mobile"] = measure_styles(pg2, "mobile")
    ctx2.close()
    b.close()

with open(f"/workspace/.vibe/audit/{PHASE}_results.json", "w", encoding="utf-8") as f:
    json.dump(all_results, f, ensure_ascii=False, indent=1)
print("AUDIT", PHASE, "DONE")
