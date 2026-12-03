"""Tresorerie : garde au plus TRANSFERT_RESERVE (100) wb sur le compte principal ;
tout l excedent peut etre envoye au compte cible (drain).
DESACTIVE PAR DEFAUT : il faut WIKI_DRY_RUN=0 ET WIKI_ALLOW_WRITES=1 ET
TREASURY_AUTO=1 dans .env. Un seul opt-in (le verrou global) ne suffit jamais.
Avant chaque envoi, les trades deja en attente sont verifies ; si l'etat du
serveur est illisible, aucun envoi (fail-closed)."""
import random
import time

import wiki_api
import transferts
from wiki_api import ALLOW_WRITES, ENV, api_get, check_stop, instance_unique, make_session

RESERVE = int(ENV.get("TRANSFERT_RESERVE", "100"))
TREASURY_AUTO = ENV.get("TREASURY_AUTO", "0") == "1"
# Sonde rapide : apres chaque vente reussie, l excedent part en ~90 s au lieu
# de rester jusqu a 6 min sur le compte principal.
LOOP_EVERY = 90


def log(event, **kw):
    wiki_api.log("tresorie_" + event, **kw)


def trades_en_attente(session):
    """(n_attente, lisible). Retourne (None, False) si l'etat serveur est illisible :
    dans ce cas on ne peut pas prouver qu'aucun trade n'est en cours -> fail-closed."""
    d = api_get(session, "/api/trades")
    if not isinstance(d, dict):
        return None, False
    items = None
    for key in ("trades", "items", "data", "results"):
        if isinstance(d.get(key), list):
            items = d[key]
            break
    if items is None:
        return None, False
    n = sum(1 for t in items
            if isinstance(t, dict)
            and str(t.get("status", "")).lower() in ("pending", "waiting", "active"))
    return n, True


def tick(session):
    solde = transferts.solde_wb(session)
    if solde is None:
        log("session_ko", note="solde indisponible (session expiree ?)")
        return None
    ex = max(0, int(solde) - RESERVE)
    if ex <= 0:
        log("ok", solde=solde, reserve=RESERVE)
        return session
    if not TREASURY_AUTO:
        log("drain_auto_desactive", solde=solde, excedent=ex,
            note="excedent constate mais TREASURY_AUTO=0 : aucun envoi automatique")
        return session
    if not ALLOW_WRITES:
        log("bloque", note="WIKI_ALLOW_WRITES=0 : aucun envoi")
        return session
    if check_stop():
        log("stopped", note="stop.txt : aucun envoi")
        return session
    n, lisible = trades_en_attente(session)
    if not lisible or n is None:
        log("fail_closed", note="trades en attente illisibles : aucun envoi par precaution")
        return session
    if n > 0:
        log("trade_en_cours", n=n, solde=solde, excedent=ex,
            note=str(n) + " echange(s) en attente d ACCEPTATION par " + transferts.CIBLE
            + " : aucun nouvel envoi tant que ce(s) echange(s) n est (ne sont) pas accepte(s) "
            + "- ouvre le compte cible et accepte les echanges")
        return session
    log("drain", solde=solde, excedent=ex, dest=transferts.CIBLE)
    transferts.simule_ou_envoie(session, [], ex, True)
    apres = transferts.solde_wb(session)
    if apres is not None and int(apres) > RESERVE:
        log("drain_sans_effet", avant=solde, apres=apres,
            note="echange en attente d acceptance sur le compte cible ?")
    return session


def main():
    lock = instance_unique("tresorie")
    if lock is None:
        print("tresorie deja en marche : cette instance s arrete")
        return
    session = make_session()
    mode = "AUTO (TREASURY_AUTO=1)" if TREASURY_AUTO else \
        "OBSERVATION (TREASURY_AUTO=0 : aucun envoi automatique)"
    print("=== Tresorie : reserve " + str(RESERVE) + " wb, excedent vers "
          + transferts.CIBLE + " - " + mode + " ===")
    log("start", reserve=RESERVE, dest=transferts.CIBLE,
        auto=TREASURY_AUTO, writes="ON" if ALLOW_WRITES else "OFF")
    try:
        ko_consecutifs = 0
        while True:
            try:
                if check_stop():
                    log("stopped", note="stop.txt : robot en pause")
                else:
                    ns = tick(session)
                    if ns is None:
                        ko_consecutifs += 1
                        if ko_consecutifs <= 2 or ko_consecutifs % 30 == 0:
                            log("session_recree", note="nouvelle session apres solde indisponible")
                        session = make_session()
                    else:
                        ko_consecutifs = 0
            except Exception as e:
                log("erreur", detail=str(e)[:140])
            time.sleep(LOOP_EVERY + random.uniform(-20, 20))
    except KeyboardInterrupt:
        log("stopped")


if __name__ == "__main__":
    main()
