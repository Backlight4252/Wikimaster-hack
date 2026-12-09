"""Ouverture automatique des boosters toutes les 10 min +- 90 s.
DRY_RUN (defaut) : aucun POST. Pour activer : WIKI_DRY_RUN=0 ET WIKI_ALLOW_WRITES=1.
Securite anti-double-depense : un POST dont le resultat est incertain
(__sent__=True : timeout, erreur reseau apres envoi) n'est JAMAIS rejoue.
Le robot passe en etat 'uncertain' persistant et attend une verification humaine."""
import os
import random
import time

from wiki_api import (ALLOW_WRITES, DRY_RUN, _AUTH_KO_TS, api_get, api_post,
                      check_stop, connect_db, instance_unique, log,
                      make_session, auth_ko_recent, recharge_env,
                      start_watchdog)

PACK_EVERY = 10 * 60
PACK_JITTER = 90
REGEN_MAX_WAIT = 1200
PAUSE_FILE = "pause_packs.txt"


def en_pause():
    """Pause SURGIQUE de ce robot seulement (retrait du fichier = reprise).

    Contrairement a stop.txt (global : le lanceur arrete tous les robots et
    le supprime), ce fichier ne suspend que l'ouverture de packs : pose-le
    pendant une fenetre anti-bot du site, retire-le pour reprendre.
    """
    return os.path.exists(PAUSE_FILE)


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
    """Retourne (statut, packs_restants).
    Statuts : dry | opened | none | human_check | uncertain | error.
    'uncertain' = POST parti, resultat inconnu : INTERDIT de retenter ici."""
    if DRY_RUN:
        log("pack_open_dry_run")
        return "dry", None
    res = api_post(session, "/api/packs/open")
    if res is None or (isinstance(res, dict) and res.get("__blocked__")):
        return "error", None
    if "__error__" in res:
        if res.get("__rejected__"):
            # 4xx/5xx AVEC corps du serveur : rejet EXPLICITE (ex. 403 "Plus de
            # paquets disponibles"). Le serveur a repondu, rien n'a ete consomme :
            # resultat CONNU, pas incertain. On traite le corps ci-dessous, ce qui
            # preserve aussi la detection human/captcha sur ce corps.
            res = {"error": res.get("error") or res["__error__"],
                   "message": res.get("code"), "next_regen_at": res.get("next_regen_at")}
        elif res.get("__sent__"):
            log("pack_open_uncertain", error=res["__error__"],
                note="POST parti sans reponse : paquet PAS rejoue, a verifier sur le site")
            return "uncertain", None
        else:
            if res.get("__error__") == "session_expired":
                # 401 : api_post ne note pas _AUTH_KO_TS (seul api_get le fait)
                # et packs ne fait quasi que des POST : sans ce marquage,
                # auth_ko_recent() reste faux et la session n est jamais
                # reconstruite (session_failed en boucle, 0 session_recree).
                # La fenetre cycle+marge de main() fait le reste, comme
                # sniper/analyse dont les 401 passent par api_get.
                _AUTH_KO_TS[0] = time.time()
            log("pack_open_retryable", error=res["__error__"],
                note="requete non envoyee (429/session), reprise plus tard")
            return "error", None
    if res.get("error") or res.get("message"):
        detail = str(res)
        if "human" in detail.lower() or "captcha" in detail.lower() or "anti-bot" in detail.lower():
            log("pack_human_check", detail=detail[:800])
            return "human_check", None
        log("pack_none_available", detail=detail[:120])
        return "none", res.get("next_regen_at")
    cards = res.get("cards") or []
    if not cards:
        log("pack_open_bad_response", detail=str(res)[:120])
        return "uncertain", None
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
        if check_stop():
            log("stopped", note="stop.txt : vidage des packs interrompu")
            break
        status, info = open_packs(db, session)
        if status == "human_check":
            print("!! Verification humaine requise par le site.")
            print("   Ouvre le site dans Firefox, complete la verification, puis relance.")
            log("drain_stopped_human_check", packs_opened=opened)
            return opened
        if status == "uncertain":
            print("!! Resultat d'ouverture INCERTAIN (timeout reseau ?).")
            print("   Aucun nouveau POST tant que la situation n'est pas verifiee sur le site.")
            log("drain_stopped_uncertain", packs_opened=opened,
                note="resultat inconnu : jamais rejoue automatiquement, verification humaine requise")
            return opened
        if status in ("error", "dry"):
            errors += 1
            time.sleep(5)
            continue
        if status == "none":
            wait = _regen_wait(info)
            if wait and wait < REGEN_MAX_WAIT:
                log("waiting_regen", seconds=int(wait))
                time.sleep(wait + random.uniform(0.0, 3.0))
                continue
            break
        if status != "opened":
            break
        opened += 1
        errors = 0
        if info == 0:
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
    start_watchdog(30)  # > l'attente de regeneration (REGEN_MAX_WAIT = 20 min)
    db = connect_db()
    session = make_session()
    _recree_ts = [0.0]
    _pause_logue = [False]
    mode = "ECRITURES AUTORISEES" if ALLOW_WRITES else "DRY_RUN (aucune ouverture reelle)"
    print(f"=== Packs auto - {mode} ===")
    bal = api_get(session, "/api/wikibidous")
    if bal is None:
        print("!! Session expiree : refais un cookie frais dans .env")
        return
    log("session_ok", balance=bal.get("balance"))
    try:
        if en_pause():
            print("pause_packs.txt present : aucune ouverture de pack "
                  "(retirer le fichier pour reprendre).")
            log("pause_packs", note="pause au lancement : vidage ignore")
        elif not DRY_RUN:
            print("Vidage de tous les packs disponibles au lancement...")
            drain_packs(db, session)
        while True:
            time.sleep(PACK_EVERY + random.uniform(-PACK_JITTER, PACK_JITTER))
            # fenetre = duree d un cycle + marge : sinon le 401 du cycle precedent
            # est "trop vieux" au moment du test et la session n est jamais
            # reconstruite (bug 07/12 : 401 en boucle pendant des heures,
            # session_recree jamais logge). Le .env, lui, est tenu a jour par
            # refresh_cookie / l ecouteur cookie : le rebuild suffit.
            if auth_ko_recent(PACK_EVERY + PACK_JITTER + 300) and time.time() - _recree_ts[0] > 120:
                _recree_ts[0] = time.time()
                if recharge_env():
                    log("session_recree", note="token .env recharge + nouvelle session")
                else:
                    log("session_recree", note=".env inchange : nouvelle session ; si ca persiste, relance refresh_cookie.py")
                session = make_session()
            if check_stop():
                log("stopped", note="stop.txt : robot en pause")
                continue
            if en_pause():
                if not _pause_logue[0]:
                    log("pause_packs", note="pause_packs.txt : ouverture "
                        "suspendue (retrait du fichier = reprise)")
                    _pause_logue[0] = True
                continue
            if not DRY_RUN:
                drain_packs(db, session)
            else:
                open_packs(db, session)
    except KeyboardInterrupt:
        log("stopped")



if __name__ == "__main__":
    main()
