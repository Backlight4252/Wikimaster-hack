"""Tresorerie : garde au plus TRANSFERT_RESERVE (100) wb sur le compte principal ;
tout l excedent est envoye automatiquement au compte cible (drain demande).
Utilise le format wb-only valide (POST /api/trades 201). Desactive si
WIKI_ALLOW_WRITES != 1 (aucun POST sans ecritures autorisees)."""
import random
import time

import wiki_api
import transferts
from wiki_api import ALLOW_WRITES, ENV, instance_unique, make_session

RESERVE = int(ENV.get("TRANSFERT_RESERVE", "100"))
LOOP_EVERY = 10 * 60


def log(event, **kw):
    wiki_api.log("tresorie_" + event, **kw)


def tick(session):
    solde = transferts.solde_wb(session)
    if solde is None:
        log("session_ko", note="solde indisponible (session expiree ?)")
        return
    ex = max(0, int(solde) - RESERVE)
    if ex <= 0:
        log("ok", solde=solde, reserve=RESERVE)
        return
    log("drain", solde=solde, excedent=ex, dest=transferts.CIBLE)
    if not ALLOW_WRITES:
        log("bloque", note="WIKI_ALLOW_WRITES=0 : aucun envoi")
        return
    transferts.simule_ou_envoie(session, [], ex, True)


def main():
    lock = instance_unique("tresorie")
    if lock is None:
        print("tresorie deja en marche : cette instance s arrete")
        return
    session = make_session()
    print("=== Tresorie : reserve " + str(RESERVE) + " wb, excedent vers " + transferts.CIBLE + " ===")
    log("start", reserve=RESERVE, dest=transferts.CIBLE, writes="ON" if ALLOW_WRITES else "OFF")
    try:
        while True:
            try:
                tick(session)
            except Exception as e:
                log("erreur", detail=str(e)[:140])
            time.sleep(LOOP_EVERY + random.uniform(-120, 120))
    except KeyboardInterrupt:
        log("stopped")


if __name__ == "__main__":
    main()
