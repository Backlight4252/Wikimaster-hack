"""Phase C : entraine le modele hedonique sur les ventes reelles.
log(prix) ~ base + rarete (C/PC/R/SR) + log1p(pageviews) + q_score/10.
Un point d'apprentissage par carte (moyenne de ses ventes). Rejouable a volonte."""
import json
import math
from datetime import datetime, timezone

from wiki_api import connect_db

LAM = 1.0


def solve(A, b):
    n = len(b)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(M[r][col]))
        if abs(M[piv][col]) < 1e-10:
            return None
        M[col], M[piv] = M[piv], M[col]
        for r in range(n):
            if r != col and M[r][col]:
                f = M[r][col] / M[col][col]
                for k in range(col, n + 1):
                    M[r][k] -= f * M[col][k]
    return [M[i][n] / M[i][i] for i in range(n)]


def features(rarity, pv, qs):
    return [1.0] + [1.0 if rarity == r else 0.0 for r in ("C", "PC", "R", "SR")] \
        + [math.log1p(max(0, pv or 0)), (qs or 0) / 10.0]


db = connect_db()
db.execute("""CREATE TABLE IF NOT EXISTS hedonic_model(
    key TEXT PRIMARY KEY, value TEXT)""")

rows = db.execute("""
    SELECT s.card_id, AVG(s.final_price) p, MAX(s.rarity) rarity,
           MAX(COALESCE(c.pageviews, a.pageviews)) pv,
           MAX(COALESCE(c.q_score, a.q_score)) qs
    FROM sales_cache s
    LEFT JOIN collection_analytics c ON c.card_id = s.card_id
    LEFT JOIN auctions_seen a ON a.card_id = s.card_id AND a.pageviews IS NOT NULL
    WHERE s.final_price > 0 AND (s.source IS NULL OR s.source != 'price_history')
      AND COALESCE(c.pageviews, a.pageviews) IS NOT NULL
      AND COALESCE(c.q_score, a.q_score) IS NOT NULL
    GROUP BY s.card_id""").fetchall()
print("cartes d'apprentissage :", len(rows))
if len(rows) < 25:
    raise SystemExit("pas assez de ventes pour entrainer (min 25) : relance plus tard.")

X = [features(r, pv, qs) for _, p, r, pv, qs in rows]
y = [math.log(p) for _, p, _, _, _ in rows]
k = len(X[0])
A = [[sum(X[i][a] * X[i][b] for i in range(len(X))) + (LAM if a == b else 0.0)
      for b in range(k)] for a in range(k)]
bb = [sum(X[i][a] * y[i] for i in range(len(X))) for a in range(k)]
coef = solve(A, bb)
if not coef:
    raise SystemExit("matrice singuliere : relance apres avoir plus de ventes.")

pred = [sum(c * x for c, x in zip(coef, X[i])) for i in range(len(X))]
mean_y = sum(y) / len(y)
ss_res = sum((y[i] - pred[i]) ** 2 for i in range(len(y)))
ss_tot = sum((v - mean_y) ** 2 for v in y)
r2 = 1 - ss_res / ss_tot if ss_tot else 0.0

model = {"coef": coef, "n": len(rows), "r2": round(r2, 3),
         "trained_at": datetime.now(timezone.utc).isoformat()}
db.execute("INSERT OR REPLACE INTO hedonic_model VALUES('model', ?)", (json.dumps(model),))
db.commit()

print("R2 (log-prix) :", round(r2, 3))
for nm, cf in zip(["base (UR/L)", "C", "PC", "R", "SR",
                   "log1p(pageviews)", "q_score/10"], coef):
    mult = ("  (x" + str(round(math.exp(cf), 2)) + ")") if nm != "log1p(pageviews)" and nm != "q_score/10" else ""
    print("  {:<18} {:+.3f}{}".format(nm, cf, mult))

sold = {r[0] for r in db.execute("SELECT DISTINCT card_id FROM sales_cache")}
print("\n=== apercu : cartes SANS ventes, plancher actuel vs hedonique ===")
shown = 0
for cid, title, rarity, pv, qs, est_now in db.execute(
        """SELECT card_id, title, rarity, pageviews, q_score, est_now
           FROM collection_analytics ORDER BY est_now DESC""").fetchall():
    if cid in sold or shown >= 10:
        continue
    est = math.exp(min(sum(c * x for c, x in zip(coef, features(rarity, pv, qs))), 8.0))
    print("{:<40} {:3} floor/est={:>7} -> hedonique={:>7}".format(
        title[:40], rarity, est_now, round(est, 1)))
    shown += 1
