"""Ouverture automatique des boosters toutes les 10 min +- 90 s.
DRY_RUN (defaut) : aucun POST. Pour activer : WIKI_DRY_RUN=0 ET WIKI_ALLOW_WRITES=1."""
import random
import time

from wiki_api import (ALLOW_WRITES, DRY_RUN, api_get, api_post, connect_db,
                      instance_unique, log, make_session)

PACK_EVERY = 10 * 60
PACK_JITTER = 90


def _regen_wait(iso):
    """Secondes avant regeneration (marge 2 s). None si inconnue ou passee."""
    if not iso:
        return None
    try:
        from datetime import datetime, timezone
        t = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        d = (t - datetime.now(timezone.utc)).total_seconds() - 2.0
        return d if d > 0 else None
    except Exception:
        return None


def open_packs(db, session):
    if DRY_RUN:
        log("pack_open_dry_run")
        return "dry", None
    res = api_post(session, "/api/packs/open")
    if res is None:
        return "error", None
    if "__error__" in res:
        log("pack_open_uncertain", error=res["__error__"])
        return "error", None
    if res.get("error") or res.get("message"):
        detail = str(res)
        if "human" in detail.lower() or "captcha" in detail.lower() or "anti-bot" in detail.lower():
            log("pack_human_check", detail=detail[:120])
            return "human_check", None
        log("pack_none_available", detail=detail[:120])
        wait = _regen_wait(res.get("next_regen_at"))
        if wait and wait < 1200:
            log("waiting_regen", seconds=int(wait))
            time.sleep(wait + random.uniform(0.0, 3.0))
            return open_packs(db, session)
        return "none", 0
    cards = res.get("cards") or []
    if not cards:
        log("pack_open_bad_response", detail=str(res)[:120])
        return "error", None
    remaining = res.get("packs_remaining")
    log("pack_opened", cards=len(cards) if isinstance(cards, list) else "?", remaining=remaining)
    for c in (cards if isinstance(cards, list) else []):
        card = c.get("card", c) if isinstance(c, dict) else {}
        log("card_pulled", id=str(card.get("id", ""))[:8],
            title=card.get("wikipedia_title"), rarity=card.get("rarity"),
            pageviews=card.get("pageviews"))
    return "opened", remaining


DRAIN_PAUSE = (60, 120)
DRAIN_CAP = 3


def drain_packs(db, session):
    opened = 0
    errors = 0
    while opened < DRAIN_CAP and errors < 2:
        status, remaining = open_packs(db, session)
        if status == "human_check":
            print("!! Verification humaine requise par le site.")
            print("   Ouvre le site dans Firefox, complete la verification, puis relance.")
            log("drain_stopped_human_check", packs_opened=opened)
            return opened
        if status in ("error", "dry"):
            errors += 1
            time.sleep(5)
            continue
        if status != "opened":
            break
        opened += 1
        errors = 0
        if remaining == 0:
            break
        time.sleep(random.uniform(*DRAIN_PAUSE))
    if opened:
        log("drain_done", packs=opened)
    return opened


def main():
    lock = instance_unique("packs_auto")
    if lock is None:
        print("packs_auto deja en marche : cette instance s arrete")
        return
    db = connect_db()
    session = make_session()
    mode = "ECRITURES AUTORISEES" if ALLOW_WRITES else "DRY_RUN (aucune ouverture reelle)"
    print(f"=== Packs auto - {mode} ===")
    bal = api_get(session, "/api/wikibidous")
    if bal is None:
        print("!! Session expiree : refais un cookie frais dans .env")
        return
    log("session_ok", balance=bal.get("balance"))
    try:
        if not DRY_RUN:
            print("Vidage de tous les packs disponibles au lancement...")
            drain_packs(db, session)
        while True:
            time.sleep(PACK_EVERY + random.uniform(-PACK_JITTER, PACK_JITTER))
            if not DRY_RUN:
                drain_packs(db, session)
            else:
                open_packs(db, session)
    except KeyboardInterrupt:
        log("stopped")



if __name__ == "__main__":
    main()
