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
LOOP_EVERY = 4 * 60


def log(event, **kw):
    wiki_api.log("tresorie_" + event, **kw)


def tick(session):
    solde = transferts.solde_wb(session)
    if solde is None:
        log("session_ko", note="solde indisponible (session expiree ?)")
        return None
    ex = max(0, int(solde) - RESERVE)
    if ex <= 0:
        log("ok", solde=solde, reserve=RESERVE)
        return session
    log("drain", solde=solde, excedent=ex, dest=transferts.CIBLE)
    if not ALLOW_WRITES:
        log("bloque", note="WIKI_ALLOW_WRITES=0 : aucun envoi")
        return session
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
    print("=== Tresorie : reserve " + str(RESERVE) + " wb, excedent vers " + transferts.CIBLE + " ===")
    log("start", reserve=RESERVE, dest=transferts.CIBLE, writes="ON" if ALLOW_WRITES else "OFF")
    try:
        ko_consecutifs = 0
        while True:
            try:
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
            time.sleep(LOOP_EVERY + random.uniform(-120, 120))
    except KeyboardInterrupt:
        log("stopped")


if __name__ == "__main__":
    main()
