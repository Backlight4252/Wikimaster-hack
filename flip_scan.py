"""E - Flip detector (lecture seule) : encheres actives nettement sous l'estimation.
Candidats pour l'auto-bid V2. N'achete rien automatiquement.
Section deal score (07/12) : une aubaine se juge sur les ventes REALISEES,
pas sur les prix affiches (ils depassent la mediane vendue de 30-80 %)."""
from datetime import datetime, timedelta, timezone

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

# --- Deal score : ventes REALISEES vs prix demande ---------------------------
# Source : price_history weekly (alimentee par historique_prix depuis les
# donnees de vente du SITE). sales_cache, lui, ne contient presque que des
# agregats price_history miroir (2 ventes 'live' depuis sept. 2026) : les
# ventes individuelles du marketplace n'y sont pas capturees.
# gap = (moyenne de la DERNIERE semaine vendue x (1 - frais) - prix) / prix.
# Frais ~13 % (retention 0.87, cf. ventes_auto). Seuils 30 % (forte) / 20 %
# (affaire). Prix plat (variation semaine precedente <= 10 %) : gap x1.3 —
# la revente est previsible, l'aubaine vaut plus (recherche "deal score").
# NB : les buckets weekly melangent shiny/non-shiny (aggregate du site).
DEAL_FRAIS = 0.13
DEAL_FORT = 0.30
DEAL_MIN = 0.20
DEAL_PLAT_CV = 0.10
DEAL_BONUS_PLAT = 1.3
DEAL_MIN_VENTES = 3          # transactions dans la semaine pour un signal
DEAL_FRAICHEUR_J = 14        # bucket weekly plus vieux = donnee morte

# un seul chargement des buckets weekly recents (494 cartes / 14 j)
cutoff_deal = (now - timedelta(days=DEAL_FRAICHEUR_J)).isoformat()[:10]
weekly = {}
for wid, wstart, wavg, wcount, wprev in db.execute(
        "SELECT card_id, start, avg, count, "
        "  (SELECT p2.avg FROM price_history p2 WHERE p2.card_id=price_history.card_id "
        "   AND p2.bucket='weekly' AND p2.start<price_history.start "
        "   ORDER BY p2.start DESC LIMIT 1) "
        "FROM price_history WHERE bucket='weekly' AND start>=? AND avg>0",
        (cutoff_deal,)):
    weekly[wid] = (wstart, wavg, wcount, wprev)
deals = []
for cid, rarity, shiny, base, last, end_at in rows:
    ref = last or base or 0
    if ref <= 0:
        continue
    try:
        if datetime.fromisoformat(str(end_at).replace("Z", "+00:00")) <= now:
            continue   # enchere deja finie (auctions_seen garde des 'active' perimes)
    except Exception:
        continue
    w = weekly.get(cid)
    if not w or w[2] < DEAL_MIN_VENTES:
        continue
    wstart, med, n, prev = w
    plat = bool(prev) and abs(med - prev) / prev <= DEAL_PLAT_CV
    gap = (med * (1 - DEAL_FRAIS) - ref) / ref
    if plat and gap > 0:   # bonus = rendre une bonne affaire encore mieux, pas masquer une mauvaise
        gap *= DEAL_BONUS_PLAT
    if gap >= DEAL_MIN:
        deals.append((round(gap, 2), ref, med, n, plat, cid, rarity, str(end_at)[:16], wstart))

deals.sort(key=lambda t: t[0], reverse=True)
print("deal score (derniere semaine vendue - frais vs prix demande, seuil 20 %) :", len(deals))
for gap, ref, med, n, plat, cid, rarity, end, wstart in deals[:15]:
    t = db.execute("SELECT title FROM collection_analytics WHERE card_id=?", (cid,)).fetchone()
    tag = "FORTE" if gap >= DEAL_FORT else "affaire "
    print("{} {:>5}x  prix={:<5} sem_vendue={:<7} n={} plat={} ({})  {:3} {}  fin={}  {}".format(
        tag, gap, ref, round(med, 1), n, "oui" if plat else "non", wstart,
        rarity, (t[0][:28] if t else cid[:8]), end, cid[:8]))
    log("deal_score", card=cid[:8], prix=ref, med_reelle=round(med, 1), gap=gap,
        n_ventes=n, prix_plat=plat, semaine=wstart, niveau=tag.strip())
if not deals:
    print("aucune affaire >= 20 % : normal, une vraie aubaine est rare.")
