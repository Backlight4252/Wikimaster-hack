# Test 6 points : correctifs prix/estimations + blacklist par titre
import os, sys
os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.getcwd())

import wiki_api
from wiki_api import RARITY_FLOOR, rarity_code
import ventes_auto

results = []
def check(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL "), name, detail)

# Tables fraiches : connect_db cree auctions_seen/sales_cache/estimates/
# market_state/listings/price_history ; ensure_sales_tables ajoute proposals/rarity_fails
db = wiki_api.connect_db()
ventes_auto.ensure_sales_tables(db)

# --- Test 1 : best_ask anti-troll (asks actifs [6,50,60,70] -> p25 solides = 50)
for i, p in enumerate([6, 50, 60, 70]):
    db.execute("INSERT INTO auctions_seen(auction_id,card_id,seller_id,rarity,is_shiny,base_amount,status)"
               " VALUES(?,?,?,?,?,?,'active')",
               ("a%d" % i, "c%d" % i, "s", "Super Rare", 0, p))
db.commit()
ba = ventes_auto.best_ask(db, "Super Rare")
check("1 best_ask anti-troll (50 attendu, avant : 6)", ba == 50, "obtenu=%s" % ba)

# --- Test 2 : estimate_card niveau market_state, cle 'SR' (codes, vu chez
# l'utilisateur) mais APPEL avec le libelle site "Super Rare" : 55 x 0.85 = 46.8
# (avant le fix : cle non trouvee -> plancher 5)
db.execute("INSERT INTO market_state(rarity,is_shiny,updated_at,median,p25,p75,min_recent,max_recent,n,confidence)"
           " VALUES(?,?,?,?,?,?,?,?,?,?)",
           ("SR", 0, wiki_api.now_iso(), 55, 50, 60, 48, 70, 8, 0.9))
db.commit()
e = wiki_api.estimate_card(db, "carteinconnue", "Super Rare")
check("2 estimate market_state libelle->code SR (46.8 attendu)", abs(e["estimate"] - 46.8) < 0.01,
      "obtenu=%s source=%s" % (e["estimate"], e["source"]))

# --- Test 2 bis : candidates() normalise la rarete des cartes de la collection
db.execute("DELETE FROM market_state")
db.commit()
def _faux_api_get(session, path, **kw):
    if path == "/api/my-collection":
        return {"collection": [{"card": {"id": "cartelabel", "wikipedia_title": "Test Carte",
                                         "rarity": "Super Rare"}, "is_shiny": False}]}
    return {}
ventes_auto.api_get = _faux_api_get
cards = ventes_auto.candidates(db, None, set())
rn = cards[0][0]["rarity"] if cards else "?"
check("2bis candidates normalise 'Super Rare'->'SR'", rn == "SR", "obtenu=%s" % rn)

# --- Test 3 : plancher "Super Rare" -> SR = 30 (avant : fallback 5)
db.execute("DELETE FROM market_state")
db.commit()
e3 = wiki_api.estimate_card(db, "carteinconnue2", "Super Rare")
check("3 floor Super Rare=30 (avant : 5)", e3["estimate"] == 30 and e3["source"] == "floor",
      "obtenu=%s/%s" % (e3["estimate"], e3["source"]))

# --- Test 4 : compute_base_price est=7.0 conf=0.9 Super Rare -> >= 30 (avant : ~6)
p4 = ventes_auto.compute_base_price(db, {"estimate": 7.0, "confidence": 0.9}, "Super Rare")
check("4 base_price est=7 -> >=30", p4 >= 30, "obtenu=%s" % p4)

# --- Test 5 : compute_base_price est=46.75 -> reste dans 30..50
p5 = ventes_auto.compute_base_price(db, {"estimate": 46.75, "confidence": 0.9}, "Super Rare")
check("5 base_price est=46.75 -> 30..50", 30 <= p5 <= 50, "obtenu=%s" % p5)

# --- Test 6 : blacklist par TITRE dans la file des acceptees
with open("blacklist.txt", "w", encoding="utf-8") as f:
    f.write("Stéphane Bern\n")
db.execute("DELETE FROM proposals")
db.execute("INSERT INTO proposals(card_id,title,rarity,est,conf,base_price,duration_min,is_shiny,status,score)"
           " VALUES('berncard01','Stéphane Bern','SR',50,0.9,45,240,0,'accepted',90)")
db.commit()
appels = {"list": 0}
ventes_auto.free_slots = lambda db, session: 1
ventes_auto.owned_map = lambda session: {"berncard01": "inst1", "okcard0001": "inst2"}
def _faux_list(session, db, cid, price, dur, shiny):
    appels["list"] += 1
    return {"ok": True}
ventes_auto.list_card = _faux_list
ventes_auto.api_get = lambda session, path, **kw: {}
ventes_auto.sales_tick(db, None)
row = db.execute("SELECT status FROM proposals WHERE card_id='berncard01'").fetchone()
st = row[0] if row else "?"
check("6 blacklist par titre -> refusee, aucun POST", st == "refusee" and appels["list"] == 0,
      "status=%s posts_list=%d" % (st, appels["list"]))

# --- Test 6 bis (controle) : carte NON blacklistee passe normalement
db.execute("DELETE FROM proposals")
db.execute("INSERT INTO proposals(card_id,title,rarity,est,conf,base_price,duration_min,is_shiny,status,score)"
           " VALUES('okcard0001','Albert Einstein','SR',50,0.9,45,240,0,'accepted',90)")
db.commit()
ventes_auto.sales_tick(db, None)
row = db.execute("SELECT status FROM proposals WHERE card_id='okcard0001'").fetchone()
st = row[0] if row else "?"
check("6bis carte normale -> listee", st == "listed" and appels["list"] == 1,
      "status=%s posts_list=%d" % (st, appels["list"]))

n_ok = sum(1 for _, c, _ in results if c)
print("RESULTAT : %d/%d" % (n_ok, len(results)))
sys.exit(0 if n_ok == len(results) else 1)
