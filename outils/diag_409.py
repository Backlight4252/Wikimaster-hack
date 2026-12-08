import wiki_api
db = wiki_api.connect_db()
s = wiki_api.make_session()
ids = {}
for page in range(15):
    d = wiki_api.api_get(s, "/api/my-collection", params={"page": page, "stats": 0, "sort": "rarity"})
    items = (d or {}).get("collection") or []
    for it in items:
        c = it.get("card", {})
        extra = {k: v for k, v in it.items() if k != "card"}
        ids[c.get("id")] = extra
    if len(items) < 50:
        break
print("cartes possedees (site) :", len(ids))
if ids:
    k0 = next(iter(ids))
    print("champs d un exemplaire :", ids[k0])
acc = db.execute("SELECT id, card_id, title, status FROM proposals "
                 "WHERE status IN ('accepted','error') ORDER BY proposed_at DESC").fetchall()
print("propositions acceptees/erreur :", len(acc))
n_own = 0
for pid, cid, title, status in acc[:40]:
    if cid in ids:
        n_own += 1
        print("  POSSÉDÉE  ", cid[:8], (title or "?")[:30], status, "|", ids[cid])
    else:
        print("  NON POSSÉDÉE", cid[:8], (title or "?")[:30], status)
print("resume :", n_own, "possedees /", len(acc[:40]), "examinees")
