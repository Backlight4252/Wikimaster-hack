"""E - Flip detector (lecture seule) : encheres actives nettement sous l'estimation.
Candidats pour l'auto-bid V2. N'achete rien automatiquement."""
from datetime import datetime, timezone

from wiki_api import connect_db, estimate_card, log

SEUIL = 0.6
CONF_MIN = 0.35

db = connect_db()
now = datetime.now(timezone.utc)
rows = db.execute("""SELECT card_id, rarity, is_shiny, base_amount, last_bid, end_at
    FROM auctions_seen WHERE status = 'active' AND end_at IS NOT NULL""").fetchall()

scanned = 0
baits = 0
cands = []
for cid, rarity, shiny, base, last, end_at in rows:
    try:
        end = datetime.fromisoformat(str(end_at).replace("Z", "+00:00"))
    except Exception:
        continue
    if end <= now:
        continue
    scanned += 1
    ref = last or base or 0
    if ref <= 0:
        continue
    est = estimate_card(db, cid, rarity, bool(shiny))
    if est["source"] == "floor" or est["confidence"] < CONF_MIN:
        continue
    if est["source"].startswith("market"):
        baits += 1
        continue
    if ref < SEUIL * est["estimate"]:
        cands.append((round(est["estimate"] / ref, 2), ref, est, cid, rarity, str(end_at)[:16]))

cands.sort(key=lambda t: t[0], reverse=True)
print("encheres actives :", scanned, "| opportunites (ref < 60% est) :", len(cands))
print("ouvertes au minimum, filtrees (thin-market bait) :", baits)
for ratio, ref, est, cid, rarity, end in cands[:15]:
    t = db.execute("SELECT title FROM collection_analytics WHERE card_id=?", (cid,)).fetchone()
    print("{:>5}x  ref={:<4} est={:<7} {:3} {}  fin={}  {}".format(
        ratio, ref, est["estimate"], rarity, (t[0][:32] if t else cid[:8]), end, est["source"]))
    log("flip_opportunity", card=cid[:8], ref=ref, est=est["estimate"], ratio=ratio, end_at=end)
if not cands:
    print("rien de net : normal, les vraies aubaines sont rares (lecon EVE, anti-bait).")

SNIPE_MIN = 5
SNIPE_RATIO = 0.5

snipes = []
for cid, rarity, shiny, base, last, end_at in rows:
    try:
        end = datetime.fromisoformat(str(end_at).replace("Z", "+00:00"))
    except Exception:
        continue
    reste = (end - now).total_seconds() / 60.0
    if not (0 < reste <= SNIPE_MIN):
        continue
    ref = last or base or 0
    if ref <= 0:
        continue
    est = estimate_card(db, cid, rarity, bool(shiny))
    if est["source"] == "floor" or est["source"].startswith("market"):
        continue
    if est["confidence"] < CONF_MIN:
        continue
    if ref < SNIPE_RATIO * est["estimate"]:
        snipes.append((round(est["estimate"] / max(ref, 1), 2), ref, est, cid, rarity, reste))

snipes.sort(key=lambda t: t[5])
print("candidats snipe (fin < " + str(SNIPE_MIN) + " min, prix < 50% est) :", len(snipes))
for ratio, ref, est, cid, rarity, reste in snipes[:10]:
    t = db.execute("SELECT title FROM collection_analytics WHERE card_id=?", (cid,)).fetchone()
    print("{:>5}x  prix={:<5} est={:<7} {:3} {}  fin dans {:.1f} min  {}".format(
        ratio, ref, est["estimate"], rarity, (t[0][:30] if t else cid[:8]), reste,
        est["source"]))
    log("snipe_candidate", card=cid[:8], prix=ref, est=est["estimate"], ratio=ratio,
        reste_min=round(reste, 1), source=est["source"])
if not snipes:
    print("aucun snipe en cours : c'est rare, et le V2 n'achete pas encore.")
