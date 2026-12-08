"""Transferts vers le compte cible (cartes + wikibidous) via POST /api/trades.

Format confirme par HAR (POST 201 du site) :
  {"recipient_id": <user id du compte cible>,
   "items": [{"user_card_id": <id exemplaire>, "card_id": <id modele>, "offered_by": <mon user id>}],
   "initiator_wikibidous": N, "recipient_wikibidous": 0}

Rien n est envoye sans l option --go tapee explicitement. Sans --go : simulation.
Usage :
  python transferts.py liste                 -> solde wb + cartes possedees (resume)
  python transferts.py carte <prefix8> ...   -> don de cartes (simulation, ou --go)
  python transferts.py wb <montant>          -> don de wikibidous (simulation, ou --go)
  python transferts.py drain [--go]          -> envoie max(0, solde - reserve) wb
Le compte cible se règle dans .env : TRANSFERT_CIBLE=Wikimaster727272 (defaut).
La reserve du drain se regle dans .env : TRANSFERT_RESERVE=100 (defaut).
"""
import sys

import wiki_api
from wiki_api import ENV, USER_ID, api_get, api_post, make_session, now_iso

CIBLE = ENV.get("TRANSFERT_CIBLE", "Wikimaster727272")
RESERVE = int(ENV.get("TRANSFERT_RESERVE", "100"))


def log(event, **kw):
    wiki_api.log("transferts_" + event, **kw)


def collection_detaillee(session):
    out = []
    for page in range(15):
        d = api_get(session, "/api/my-collection",
                    params={"page": page, "stats": 0, "sort": "rarity"})
        items = (d or {}).get("collection") or []
        for it in items:
            c = it.get("card", {})
            out.append({"card_id": c.get("id"), "copy_id": it.get("id"),
                        "titre": c.get("wikipedia_title") or c.get("title") or "?",
                        "rarete": c.get("rarity", "?"), "shiny": bool(it.get("is_shiny")),
                        "user_id": it.get("user_id")})
        if len(items) < 50:
            break
    return out


def trouver_destinataire(session):
    d = api_get(session, "/api/friends") or {}
    for f in d.get("friendships", []):
        for side in ("addressee", "requester"):
            u = f.get(side) or {}
            if (u.get("username") or "").lower() == CIBLE.lower() and f.get("status") == "accepted":
                return u.get("id"), u.get("username")
    return None, None


def solde_wb(session):
    d = api_get(session, "/api/wikibidous") or {}
    return d.get("balance")


def simule_ou_envoie(session, items, wb, go):
    dest_id, dest_nom = trouver_destinataire(session)
    if not dest_id:
        print("ERREUR : compte cible '" + CIBLE + "' introuvable ou pas ami (verifie /api/friends)")
        return 1
    moi = next((c["user_id"] for c in items if c.get("user_id")), None)
    if moi is None:
        moi = USER_ID or None
    if moi is None:
        coll = collection_detaillee(session)
        moi = coll[0]["user_id"] if coll else None
    if moi is None:
        print("ERREUR : user_id local introuvable")
        return 1
    print("")
    print("=== PLAN DE TRANSFERT ===")
    print("vers :", dest_nom, "(" + dest_id[:8] + ")")
    for c in items:
        print("  carte :", c["titre"][:40], "|", c["rarete"], "| exemplaire", c["copy_id"][:8])
    print("  wikibidous envoyes :", wb)
    if not go:
        print("")
        print("SIMULATION : rien envoye. Ajoute --go pour envoyer reellement.")
        log("plan", dest=dest_nom, cartes=len(items), wb=wb)
        return 0
    payload = {"recipient_id": dest_id,
               "items": [{"user_card_id": c["copy_id"], "card_id": c["card_id"],
                          "offered_by": moi} for c in items],
               "initiator_wikibidous": int(wb), "recipient_wikibidous": 0}
    res = api_post(session, "/api/trades", payload)
    if isinstance(res, dict) and not res.get("__error__") and (res.get("trade") or res.get("id")):
        tid = (res.get("trade") or {}).get("id") or res.get("id")
        print("ENVOYE : echange cree (id " + str(tid)[:8] + ", en attente d acceptance sur le compte cible)")
        log("envoye", trade=str(tid)[:8], dest=dest_nom, cartes=len(items), wb=wb, at=now_iso())
        return 0
    print("ECHEC :", str(res)[:200])
    log("erreur", detail=str(res)[:160])
    return 1


def main():
    args = [a for a in sys.argv[1:]]
    go = "--go" in args
    args = [a for a in args if a != "--go"]
    cmd = args[0] if args else "liste"
    session = make_session()
    if cmd == "liste":
        coll = collection_detaillee(session)
        print("solde wb :", solde_wb(session))
        print("cartes possedees :", len(coll), "(exemplaires uniques)")
        print("cible des transferts :", CIBLE)
        return 0
    if cmd == "carte":
        prefixes = [a for a in args[1:] if not a.startswith("--")]
        if not prefixes:
            print("usage : python transferts.py carte <prefix8> [<prefix8> ...] [--go]")
            return 1
        coll = collection_detaillee(session)
        choisis = []
        for p in prefixes:
            m = [c for c in coll if (c["card_id"] or "").startswith(p)]
            if len(m) != 1:
                print("prefixe " + p + " : " + str(len(m)) + " correspondance(s), ignore")
                continue
            choisis.append(m[0])
        if not choisis:
            print("aucune carte valide")
            return 1
        return simule_ou_envoie(session, choisis, 0, go)
    if cmd == "wb":
        if len(args) < 2 or not args[1].isdigit():
            print("usage : python transferts.py wb <montant> [--go]")
            return 1
        return simule_ou_envoie(session, [], int(args[1]), go)
    if cmd == "drain":
        solde = solde_wb(session)
        if solde is None:
            print("ERREUR : solde indisponible (session expiree ?)")
            return 1
        ex = max(0, int(solde) - RESERVE)
        print("solde :", solde, "| reserve :", RESERVE)
        if ex <= 0:
            print("rien a envoyer : le solde est deja sous la reserve")
            return 0
        return simule_ou_envoie(session, [], ex, go)
    print("commandes : liste | carte <prefix8> ... [--go] | wb <montant> [--go] | drain [--go]")
    return 1


if __name__ == "__main__":
    sys.exit(main())
