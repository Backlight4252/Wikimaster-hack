"""Transfert price_history -> sales_cache (weekly only). Idempotent, permanent.
IMPORTANT : ces lignes sont des MOYENNES HEBDO (agregats), marquees
source='price_history'. Elles ne sont jamais comptees comme des ventes
individuelles : estimate_card, compute_market_state, modele_prix2 et
entrainer_modele les excluent toutes (source distincte, confiance plafonnee)."""
from wiki_api import connect_db, estimate_card

db = connect_db()
cols = [c[1] for c in db.execute("PRAGMA table_info(sales_cache)")]
if "source" not in cols:
    db.execute("ALTER TABLE sales_cache ADD COLUMN source TEXT")
    cols.append("source")

db.execute("DELETE FROM sales_cache WHERE source = 'price_history'")
rows = db.execute("""SELECT card_id, rarity, start, avg FROM price_history
    WHERE bucket = 'weekly' AND avg IS NOT NULL AND start IS NOT NULL""").fetchall()
n = 0
for cid, rarity, start, avg in rows:
    names = ["card_id", "final_price", "settled_at"]
    vals = [cid, avg, start + "T12:00:00+00:00"]
    if "is_shiny" in cols:
        names.append("is_shiny"); vals.append(0)
    if "rarity" in cols:
        names.append("rarity"); vals.append(rarity)
    names.append("source"); vals.append("price_history")
    db.execute("INSERT INTO sales_cache(" + ",".join(names) + ") VALUES("
               + ",".join("?" * len(vals)) + ")", vals)
    n += 1
db.commit()
print("ventes transferees :", n)

print("\n=== cartes avec ventes reelles (estimation card_sales) ===")
for cid, title, rarity, shiny in db.execute(
        """SELECT card_id, title, rarity, is_shiny FROM collection_analytics
           WHERE card_id IN (SELECT DISTINCT card_id FROM sales_cache WHERE source='price_history')
           ORDER BY est_now DESC""").fetchall():
    est = estimate_card(db, cid, rarity, bool(shiny))
    print("{:<40} {:3} {:26} est={:>7} conf={}".format(
        title[:40], rarity, est["source"], est["estimate"], est["confidence"]))
