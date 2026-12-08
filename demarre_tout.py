"""Lanceur WikiMasters : tout en arriere-plan, PC maintenu eveille.
Double-clic sur le raccourci du bureau. Arret : python arrete_tout.py
Logs : lanceur.log, analyse_marche.log, packs_auto.log, ventes_auto.log, sniper.log, tresorie.log, analyse_horaire.log, *_chaine.log"""
import ctypes
import os
import subprocess
import sys
import time

DOSSIER = os.path.dirname(os.path.abspath(__file__))
os.chdir(DOSSIER)
sys.stdout = open("lanceur.log", "a", encoding="utf-8", buffering=1)
sys.stderr = sys.stdout

ROBOTS = ("analyse_marche.py", "packs_auto.py", "ventes_auto.py",
          "sniper.py", "tresorie.py", "panneau.py", "recoit_cookie.py",
          "dashboard.py")
CHAINE = ("refresh_cookie.py", "historique_prix.py", "sales_from_history.py",
          "entrainer_modele.py", "flip_scan.py", "analyse_horaire.py",
          "stats_ever.py")
MAX_CRASH = 3
REFRESH_COOKIE_EVERY = 45 * 60   # tokens mesures 40-60 min le 07/12 : cookie re-renouvelle toutes les 45 min (90 min laissait des expirations previsibles entre deux refresh)
ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


def log(msg):
    print(time.strftime("[%Y-%m-%d %H:%M:%S] ") + msg, flush=True)


def garder_eveille():
    ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)


def env_utf8():
    e = dict(os.environ)
    e["PYTHONIOENCODING"] = "utf-8"
    e["PYTHONUNBUFFERED"] = "1"
    return e


def lancer_chaine():
    for script in CHAINE:
        f = open(script.replace(".py", "_chaine.log"), "a", encoding="utf-8", buffering=1)
        f.write("\n===== " + time.strftime("%Y-%m-%d %H:%M:%S") + " =====\n")
        try:
            subprocess.run([sys.executable, script], stdout=f, stderr=subprocess.STDOUT,
                           creationflags=subprocess.CREATE_NO_WINDOW, env=env_utf8())
        finally:
            f.close()
        log("chaine : " + script + " termine")


def panneau_up():
    """True si un panneau repond deja sur 127.0.0.1:8765 (arret propre laisse
    le panneau tourner : on l'adopte au lieu d'en lancer un second)."""
    import socket
    s = socket.socket()
    s.settimeout(1.0)
    try:
        s.connect(("127.0.0.1", 8765))
        return True
    except OSError:
        return False
    finally:
        s.close()


_lance_a = {}   # script -> heure de lancement (pour la duree de vie au moment d un crash)


def lancer_robot(script):
    f = open(script.replace(".py", ".log"), "a", encoding="utf-8", buffering=1)
    try:
        p = subprocess.Popen([sys.executable, script], stdout=f, stderr=subprocess.STDOUT,
                             creationflags=subprocess.CREATE_NO_WINDOW, env=env_utf8())
    finally:
        f.close()
    _lance_a[script] = time.time()
    log("lancement " + script + " (pid " + str(p.pid) + ")")
    return p


def lancer_refresh_cookie():
    f = open("refresh_cookie_chaine.log", "a", encoding="utf-8", buffering=1)
    try:
        rc = subprocess.run([sys.executable, "refresh_cookie.py"], stdout=f,
                            stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW,
                            env=env_utf8()).returncode
    finally:
        f.close()
    log("refresh cookie periodique termine (code " + str(rc) + ")")


def purger_logs():
    for nom in os.listdir(DOSSIER):
        if not nom.endswith(".log"):
            continue
        p = os.path.join(DOSSIER, nom)
        try:
            if os.path.getsize(p) > 5 * 1024 * 1024:
                try:
                    os.remove(p + ".old")
                except OSError:
                    pass
                os.rename(p, p + ".old")
                log("log tourne : " + nom)
        except OSError:
            pass


def verrou_unique():
    """Verrou OS (msvcrt) : un seul lanceur, meme si demarre.lock est purge.
    Le verrou porte sur l'octet 0 : seek(0) AVANT locking, sinon une 2e
    instance verrouille l'octet de fin, passe le test et crashe ensuite."""
    import msvcrt
    f = open(os.path.join(DOSSIER, "lanceur.lock"), "a+")
    try:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        f.close()
        return None
    try:
        f.seek(0)
        f.truncate()
        f.write(str(os.getpid()))
        f.flush()
    except OSError:
        f.close()
        return None
    return f


def main():
    lock = verrou_unique()
    if lock is None:
        log("deja en marche (verrou OS) : rien a faire")
        return
    with open("demarre.lock", "w") as f:
        f.write(str(os.getpid()))
    procs = {}
    try:
        if os.path.exists("stop.txt"):
            os.remove("stop.txt")
        if panneau_up():
            procs = {"panneau.py": None}
            log("panneau deja up : conserve (pas de double lancement)")
        else:
            procs = {"panneau.py": lancer_robot("panneau.py")}
        log("chaine initiale (cookie, historique, modele, flip)...")
        lancer_chaine()
        log("chaine terminee : lancement des robots (total attendu : "
            + str(len(ROBOTS) + 1) + " processus pythonw, cf. Get-Process)")
        for s in ROBOTS:
            if s != "panneau.py":
                procs[s] = lancer_robot(s)
        echecs = {s: 0 for s in ROBOTS}
        relance_lente = {}
        garder_eveille()
        derniere = time.time()
        dernier_refresh = time.time()
        while True:
            time.sleep(60)
            garder_eveille()
            if time.time() - dernier_refresh >= REFRESH_COOKIE_EVERY:
                lancer_refresh_cookie()
                dernier_refresh = time.time()
            if os.path.exists("stop.txt"):
                os.remove("stop.txt")
                for s, p in procs.items():
                    if s == "panneau.py":
                        continue
                    if p.poll() is None:
                        p.terminate()
                log("stop demande : robots arretes (panneau laisse tourner)")
                return
            if time.time() - derniere >= 6 * 3600:
                purger_logs()
                log("chaine periodique (6 h)...")
                lancer_chaine()
                derniere = time.time()
                dernier_refresh = time.time()
            for s in ROBOTS:
                p = procs[s]
                if p is None:
                    continue
                if p.poll() is None:
                    echecs[s] = 0
                    continue
                echecs[s] += 1
                if echecs[s] < MAX_CRASH:
                    # code de sortie + duree de vie : un mort SILENCIEUX (sniper
                    # 07/12 soir) devient diagnostiquable. Codes connus :
                    # 0 = sortie propre, 3 = watchdog wiki_api,
                    # 1 = exception Python (traceback dans le .log du robot),
                    # 3221225477 (0xC0000005) = crash natif (access violation).
                    vie = int(time.time() - _lance_a.get(s, time.time()))
                    log(s + " arrete, relance (tentative " + str(echecs[s])
                        + ", code=" + str(p.returncode) + ", vie=" + str(vie) + "s)")
                    procs[s] = lancer_robot(s)
                elif echecs[s] == MAX_CRASH:
                    log(s + " : " + str(MAX_CRASH) + " crashes, relance lente toutes les 10 min (voir "
                        + s.replace(".py", ".log") + ")")
                    relance_lente[s] = time.time() + 600
                # elif (pas if) : un robot deja relance plus haut dans ce tick
                # (tentative < MAX_CRASH) ne doit pas l'etre une 2e fois par la
                # branche lente (08/12 19:41 : double lancement, 2e pid ecrasait procs[s]).
                elif s in relance_lente and time.time() >= relance_lente[s]:
                    relance_lente[s] = time.time() + 600
                    log(s + " relance lente")
                    procs[s] = lancer_robot(s)
    except KeyboardInterrupt:
        for s, p in procs.items():
            if s == "panneau.py":
                continue
            if p.poll() is None:
                p.terminate()
        log("interrompu : robots arretes")
    finally:
        if os.path.exists("demarre.lock"):
            os.remove("demarre.lock")


main()
