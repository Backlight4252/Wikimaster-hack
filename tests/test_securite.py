"""Suite de tests WikiMasters - securite, fiabilite, coherence des donnees.
Execution :  python3 tests/test_securite.py   (depuis la racine du projet)

Regles respectees :
- AUCUN appel reseau reel : toutes les reponses API sont simulees (FakeSession).
- Toute ecriture distante est bloquee par defaut ; quand un test force
  ALLOW_WRITES pour verifier le chemin autorise, la couche HTTP est remplacee
  par un faux session : rien ne quitte jamais la machine.
- Base SQLite dans un repertoire temporaire : bot.db de production jamais touche.
- Aucun fichier .env n'est lu ni modifie.
"""
import atexit
import os
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
import unittest

import requests

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_REP = os.getcwd()                  # cwd d'origine, pour rendre la main a la fin
_TMP = tempfile.mkdtemp(prefix="wikimaster_tests_")
os.chdir(_TMP)                      # bot.db / log.jsonl / stop.txt -> repertoire temporaire

def _purge_tmp():                   # le repertoire de test ne doit pas s'accumuler
    os.chdir(_REP)
    shutil.rmtree(_TMP, ignore_errors=True)
atexit.register(_purge_tmp)
# Isolation TOTALE de la production : wiki_api ancre ses fichiers a son propre
# dossier (AUD-23), donc on passe par les surcharges prevues pour les tests.
# Sans cela, la suite ecrivait le VRAI bot.db et le VRAI log.jsonl.
os.environ["WIKI_DB_FILE"] = os.path.join(_TMP, "bot.db")
os.environ["WIKI_LOG_FILE"] = os.path.join(_TMP, "log.jsonl")
# Garde-fou 08/12 : la suite a tue le VRAI sniper x3 (21:40:25, 21:47:25,
# 21:48:25) via panneau.action_robot("sniper","robot_stop") -> taskkill /F
# sur les PIDs Win32 reels (l'isolation WIKI_DB_FILE/WIKI_LOG_FILE ne couvre
# pas ce chemin). WIKI_TEST=1 fait refuser robot_stop/robot_restart par le
# panneau ; double protection avec le monkeypatch _pid_de des tests.
os.environ["WIKI_TEST"] = "1"
sys.path.insert(0, REPO)

import wiki_api                     # noqa: E402
import packs_auto                   # noqa: E402
import sniper                       # noqa: E402
import tresorie                     # noqa: E402
import transferts                   # noqa: E402
import analyse_marche               # noqa: E402
import entrainer_modele             # noqa: E402
import ventes_auto                  # noqa: E402
import modele_prix2                 # noqa: E402
import stats_ever                   # noqa: E402
import panneau                      # noqa: E402
import dashboard                     # noqa: E402
import verifie_site                  # noqa: E402

wiki_api.human_sleep = lambda *a, **k: None      # pas d'attente reelle dans les tests
wiki_api.time.sleep = lambda *a, **k: None       # idem : backoff 429 / _backoff_attendre dorment
                                                 # via time.sleep (module global partage par tous
                                                 # les robots) ; sans ce patch la suite dort ~60 s
wiki_api.backoff_restant = lambda *a, **k: 0.0   # sleep neutralise, _backoff_attendre deviendrait
                                                 # une boucle occupee sur l'horloge reelle (pause 429
                                                 # partagee en db, lisible d'un test sur l'autre) :
                                                 # la pause est ignoree, la suite reste < 15 s
for _m in (wiki_api, packs_auto, analyse_marche, ventes_auto):
    _m.log = lambda *a, **k: None                # pas de log.jsonl pendant les tests
wiki_api.DB_FILE = os.path.join(_TMP, "bot.db")       # AUD-23 : chemins absolus -> on
wiki_api.LOG_FILE = os.path.join(_TMP, "log.jsonl")   # pointe le module vers le tmp
wiki_api.STOP_FILE = os.path.join(_TMP, "stop.txt")


class FakeResp:
    def __init__(self, status=200, data=None, headers=None, text=""):
        self.status_code = status
        self._data = data
        self.headers = headers or {}
        self.text = text

    def json(self):
        if self._data is None:
            raise ValueError("pas de json")
        return self._data


class FakeSession:
    """Faux session requests : enregistre les appels, ne contacte rien."""

    def __init__(self, resp=None, exc=None):
        self.resp = resp
        self.exc = exc
        self.calls = []
        self.headers = {}

    def get(self, url, params=None, timeout=None):
        self.calls.append(("GET", url, params))
        if self.exc:
            raise self.exc
        return self.resp

    def post(self, url, json=None, timeout=None):
        self.calls.append(("POST", url, json))
        if self.exc:
            raise self.exc
        return self.resp

    def delete(self, url, timeout=None):
        self.calls.append(("DELETE", url))
        if self.exc:
            raise self.exc
        return self.resp


def quiet_logs(*modules):
    for m in modules:
        m.log = lambda *a, **k: None


# --------------------------------------------------------------------------
# 1. Verrou global des ecritures (P0)
# --------------------------------------------------------------------------

class TestVerrouEcritures(unittest.TestCase):
    def setUp(self):
        self.old = (wiki_api.DRY_RUN, wiki_api.ALLOW_WRITES)
        wiki_api.DRY_RUN = True
        wiki_api.ALLOW_WRITES = False

    def tearDown(self):
        wiki_api.DRY_RUN, wiki_api.ALLOW_WRITES = self.old

    def test_defaut_bloque_post_et_delete(self):
        for fn in (wiki_api.api_post, wiki_api.api_delete):
            res = fn(None, "/api/marketplace/")
            self.assertTrue(res.get("__blocked__"))
            self.assertFalse(res.get("__sent__"))
            self.assertEqual(res.get("__error__"), "writes_disabled")

    def test_allow_writes_coherent_avec_double_verrou(self):
        """Sur toute machine (avec ou sans .env) : ALLOW_WRITES ne peut valoir True
        que si WIKI_DRY_RUN=0 ET WIKI_ALLOW_WRITES=1 dans le .env reel."""
        attendu = ((not wiki_api.DRY_RUN)
                   and str(wiki_api.ENV.get("WIKI_ALLOW_WRITES", "0")).strip() == "1")
        self.assertEqual(bool(wiki_api.ALLOW_WRITES), attendu,
                         "incoherence entre .env et le verrou effectif")

    def test_delete_chemin_construit_avec_ident_valide(self):
        wiki_api.ALLOW_WRITES = True
        fake = FakeSession(resp=FakeResp(200, {"ok": True}))
        old = wiki_api._session_pour_post
        wiki_api._session_pour_post = lambda s: fake
        try:
            res = wiki_api.api_delete(None, "/api/marketplace/", ident="abc_XYZ-123")
        finally:
            wiki_api._session_pour_post = old
        self.assertEqual(res, {"ok": True})
        self.assertEqual(fake.calls, [("DELETE", wiki_api.BASE_URL + "/api/marketplace/abc_XYZ-123")])

    def test_delete_id_invalide_rejete_sans_appel(self):
        wiki_api.ALLOW_WRITES = True
        fake = FakeSession(resp=FakeResp(200, {"ok": True}))
        old = wiki_api._session_pour_post
        wiki_api._session_pour_post = lambda s: fake
        try:
            for bad in ("bad id", "../../etc", "a;rm", "", "x" * 81):
                res = wiki_api.api_delete(None, "/api/marketplace/", ident=bad)
                self.assertEqual(res.get("__error__"), "invalid_id", bad)
                self.assertFalse(res.get("__sent__"))
        finally:
            wiki_api._session_pour_post = old
        self.assertEqual(fake.calls, [], "aucun DELETE ne doit partir avec un id invalide")

    def test_post_rejet_400_resultat_inconnu_non_rejouable(self):
        wiki_api.ALLOW_WRITES = True
        fake = FakeSession(resp=FakeResp(400, {"error": "bad"}, text="bad"))
        old = wiki_api._session_pour_post
        wiki_api._session_pour_post = lambda s: fake
        try:
            res = wiki_api.api_post(fake, "/api/packs/open", {})
        finally:
            wiki_api._session_pour_post = old
        self.assertTrue(res.get("__sent__"))
        self.assertTrue(res.get("__rejected__"))
        self.assertEqual(res.get("status"), 400)

    def test_post_erreur_reseau_resultat_inconnu(self):
        wiki_api.ALLOW_WRITES = True
        fake = FakeSession(exc=requests.exceptions.ConnectionError("timeout"))
        old = wiki_api._session_pour_post
        wiki_api._session_pour_post = lambda s: fake
        try:
            res = wiki_api.api_post(fake, "/api/packs/open", {})
        finally:
            wiki_api._session_pour_post = old
        self.assertTrue(res.get("__sent__"), "requete partie : resultat INCONNU")
        self.assertIn("__error__", res)

    def test_post_401_et_429_non_envoyes(self):
        wiki_api.ALLOW_WRITES = True
        old = wiki_api._session_pour_post
        for status in (401, 429):
            fake = FakeSession(resp=FakeResp(status, {"x": 1}, headers={"Retry-After": "0"}))
            wiki_api._session_pour_post = lambda s, f=fake: f
            try:
                res = wiki_api.api_post(fake, "/api/packs/open", {})
            finally:
                wiki_api._session_pour_post = old
            self.assertFalse(res.get("__sent__"), status)
            self.assertIn("__error__", res)

    def test_retry_after_borne(self):
        r = FakeResp(429, headers={"Retry-After": "999999"})
        self.assertEqual(wiki_api._retry_after(r), wiki_api.MAX_429_WAIT_S)
        self.assertEqual(wiki_api._retry_after(FakeResp(429)), 60)
        self.assertEqual(wiki_api._retry_after(FakeResp(429, headers={"Retry-After": "abc"})), 60)


# --------------------------------------------------------------------------
# 2. api_get : 429 bornes, erreurs reseau (P1)
# --------------------------------------------------------------------------

class TestApiGet(unittest.TestCase):
    def test_429_persistant_abandon_borne(self):
        fake = FakeSession(resp=FakeResp(429, headers={"Retry-After": "0"}))
        res = wiki_api.api_get(fake, "/api/wikibidous")
        self.assertIsNone(res)
        self.assertEqual(len(fake.calls), wiki_api.MAX_429_RETRIES + 1)

    def test_429_puis_200_reussit(self):
        seq = [FakeResp(429, headers={"Retry-After": "0"}), FakeResp(200, {"balance": 42})]
        fake = FakeSession()
        fake.get = lambda url, params=None, timeout=None: seq.pop(0) if seq else None
        res = wiki_api.api_get(fake, "/api/wikibidous")
        self.assertEqual(res, {"balance": 42})

    def test_erreur_reseau_et_401_retournent_none(self):
        fake = FakeSession(exc=requests.exceptions.ConnectionError("refuse"))
        self.assertIsNone(wiki_api.api_get(fake, "/api/x"))
        fake2 = FakeSession(resp=FakeResp(401, {}))
        self.assertIsNone(wiki_api.api_get(fake2, "/api/x"))

    def test_check_stop(self):
        self.assertFalse(wiki_api.check_stop())
        open(wiki_api.STOP_FILE, "w").close()
        try:
            self.assertTrue(wiki_api.check_stop())
        finally:
            os.remove(wiki_api.STOP_FILE)


# --------------------------------------------------------------------------
# 3. Packs : resultat incertain jamais rejoue (P0)
# --------------------------------------------------------------------------

class TestPacks(unittest.TestCase):
    def setUp(self):
        self.old_dry = packs_auto.DRY_RUN
        packs_auto.DRY_RUN = False
        quiet_logs(packs_auto)

    def tearDown(self):
        packs_auto.DRY_RUN = self.old_dry

    def _fake_post(self, ret):
        appels = []
        def fake(session, path, payload=None, use_bypass=False):
            appels.append(path)
            return ret
        packs_auto.api_post = fake
        return appels

    def test_uncertain_stoppe_le_vidage_sans_rejouer(self):
        appels = self._fake_post({"__error__": "ReadTimeout", "__sent__": True})
        db = wiki_api.connect_db()
        statut, _ = packs_auto.open_packs(db, None)
        self.assertEqual(statut, "uncertain")
        n = packs_auto.drain_packs(db, None)
        self.assertEqual(n, 0)
        self.assertEqual(len(appels), 2, "un seul POST d'ouverture, jamais rejoue")

    def test_human_check_stoppe(self):
        appels = self._fake_post({"error": "captcha human verification required"})
        db = wiki_api.connect_db()
        statut, _ = packs_auto.open_packs(db, None)
        self.assertEqual(statut, "human_check")
        appels.clear()
        self.assertEqual(packs_auto.drain_packs(db, None), 0)
        self.assertEqual(len(appels), 1, "drain s'arrete a la premiere verification humaine")

    def test_bloque_renvoie_error(self):
        self._fake_post({"__error__": "writes_disabled", "__sent__": False, "__blocked__": True})
        db = wiki_api.connect_db()
        statut, _ = packs_auto.open_packs(db, None)
        self.assertEqual(statut, "error")

    def test_ouverture_normale(self):
        self._fake_post({"cards": [{"card": {"id": "abcd1234", "wikipedia_title": "T",
                                             "rarity": "R", "pageviews": 5}}],
                         "packs_remaining": 0})
        db = wiki_api.connect_db()
        statut, rest = packs_auto.open_packs(db, None)
        self.assertEqual(statut, "opened")
        self.assertEqual(rest, 0)


# --------------------------------------------------------------------------
# 4. Sniper : opt-in par defaut, reserve, cible non consommee (P0)
# --------------------------------------------------------------------------

class TestSniper(unittest.TestCase):
    def setUp(self):
        quiet_logs(sniper)
        self.db = wiki_api.connect_db()
        sniper.ensure_tables(self.db)
        self.db.execute("DELETE FROM sniper_seen")
        self.db.execute("DELETE FROM sniper_plan")  # un plan residu ne doit pas court-circuiter le test suivant
        self.db.commit()
        # Etat reel neutralise sans jamais lire/modifier le .env : la config du
        # sniper (portillon, plafond, opt-ins) vient de wiki_api.ENV, charge
        # une fois du .env du projet a l'import. On epingle ici les valeurs
        # documentees (defauts du code) pour que la classe n'en depende pas.
        self.old = (sniper.BID_OK, sniper.ALLOW_WRITES,
                    sniper.SNIPER_SOLDE_MIN, sniper.SNIPER_MAX_BID)
        sniper.BID_OK = False
        sniper.ALLOW_WRITES = False
        sniper.SNIPER_SOLDE_MIN = 100
        sniper.SNIPER_MAX_BID = 5

    def tearDown(self):
        (sniper.BID_OK, sniper.ALLOW_WRITES,
         sniper.SNIPER_SOLDE_MIN, sniper.SNIPER_MAX_BID) = self.old
        self.db.close()

    def test_opt_in_desactive_par_defaut(self):
        # Le module lit son opt-in dans wiki_api.ENV (charge une seule fois
        # depuis le .env du projet, ancre a BASE_DIR), PAS dans os.environ :
        # surcharger os.environ ne suffit donc pas. On recharge le module avec
        # l'ENV EN MEMOIRE neutralise (cle SNIPER_BID_OK retiree) : le fichier
        # .env reel n'est jamais lu ni modifie, et l'ENV partage (wiki_api et
        # le module sniper deja importe) est restaure intact apres coup.
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "sniper_defaut", os.path.join(REPO, "sniper.py"))
        mod = importlib.util.module_from_spec(spec)
        old_env = dict(wiki_api.ENV)             # copie en memoire, jamais le fichier
        old_os = dict(os.environ)
        wiki_api.ENV.pop("SNIPER_BID_OK", None)
        os.environ.pop("SNIPER_BID_OK", None)
        try:
            spec.loader.exec_module(mod)
            self.assertFalse(mod.BID_OK, "sniper desactive par defaut meme si .env absent")
        finally:
            wiki_api.ENV.clear()
            wiki_api.ENV.update(old_env)
            os.environ.clear()
            os.environ.update(old_os)

    def test_mise_max_reserve(self):
        # Config epinglee dans setUp (SOLDE_MIN=100 / MAX_BID=5). Regle
        # documentee dans mise_max (choix 07/12) : au portillon, miser est
        # permis car apres une mise le solde reste >= 95 (= 100 - 5) et le
        # portillon re-bloque ; l'ancienne attente 100 -> 0 encodait la regle
        # d'avant (reserve = portillon entier) qui rendait le sniper inerte,
        # la tresorerie ne drainant que l'excedent au-dessus de 100.
        self.assertEqual(sniper.mise_max(105), 5)      # plafond SNIPER_MAX_BID
        self.assertEqual(sniper.mise_max(100), 5)      # au portillon : mise permise, solde apres mise >= 95
        self.assertEqual(sniper.mise_max(96), 1)       # juste au-dessus du plancher 95
        self.assertEqual(sniper.mise_max(95), 0)       # plancher respecte : plus rien de misable
        self.assertEqual(sniper.mise_max(90), 0)       # sous le plancher
        self.assertEqual(sniper.mise_max(None), 0)
        self.assertEqual(sniper.mise_max("abc"), 0)

    def _cible(self):
        # current_bid bas : la mise (courant + 1) reste sous le plafond mise_max(200)=5
        return [{"id": "auction1", "card_id": "card1", "current_bid": 3,
                 "card": {"wikipedia_title": "Carte test"}}]

    def test_veille_aucune_mise_et_cible_non_consommee(self):
        sniper.solde_wb = lambda s: 200
        sniper.scan_finissantes = lambda s: self._cible()
        sniper.estimate_card = lambda *a, **k: {"estimate": 100, "confidence": 0.9}

        def interdit(*a, **k):
            raise AssertionError("POST envoye alors que SNIPER_BID_OK=0")
        sniper.api_post = interdit
        sniper.tick(self.db, None)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM sniper_seen").fetchone()[0], 0,
                         "la cible ne doit pas etre marquee vue sur une mise bloquee")

    def test_actif_une_mise_marquee_apres_resultat(self):
        # Design en deux phases : tick PLANIFIE (sniper_plan), tick_bids
        # EXECUTE la mise a l'echeance (bid_at <= maintenant) puis marque la
        # cible vue. L'ancien test appelait tick seul et attendait un POST :
        # il encodait le design en une phase. Contrat conserve (une seule
        # mise, marquee vue apres le resultat, jamais deux fois sur la meme
        # enchere) : on deroule le cycle complet en simulant l'echeance via
        # bid_at (aucune attente reelle, aucun appel reseau).
        from datetime import datetime, timedelta, timezone
        fin = datetime.now(timezone.utc) + timedelta(seconds=60)
        cible = {"id": "auction1", "card_id": "card1", "current_bid": 3,
                 "end_at": fin.isoformat(),
                 "card": {"wikipedia_title": "Carte test"}}
        sniper.BID_OK = True
        sniper.ALLOW_WRITES = True
        sniper.solde_wb = lambda s: 200
        sniper.scan_finissantes = lambda s: [cible]
        sniper.estimate_card = lambda *a, **k: {"estimate": 100, "confidence": 0.9}
        appels = []
        sniper.api_post = lambda s, p, payload=None: appels.append((p, payload)) or {"ok": True}
        sniper.api_get = lambda s, p, params=None: {"auction": {"status": "active",
                                                                "current_bid": 3,
                                                                "end_at": fin.isoformat()}}
        sniper.tick(self.db, None)                     # phase 1 : planification
        self.db.execute("UPDATE sniper_plan SET bid_at=?", (time.time() - 1,))
        self.db.commit()
        sniper.tick_bids(self.db, None)                # phase 2 : mise a l'echeance
        self.assertEqual(len(appels), 1)
        self.assertEqual(appels[0][0], "/api/marketplace/auction1/bid")
        self.assertLessEqual(appels[0][1]["amount"], sniper.mise_max(200))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM sniper_seen").fetchone()[0], 1)
        sniper.tick(self.db, None)                     # cible deja vue : rien ne repart
        sniper.tick_bids(self.db, None)
        self.assertEqual(len(appels), 1, "pas de deuxieme mise sur la meme enchere")

    def test_stop_txt_bloque_la_mise(self):
        # Cycle complet (meme schema que test_actif_une_mise_marquee_apres_
        # resultat) : tick PLANIFIE la mise dans sniper_plan, on force
        # l'echeance via bid_at, et tick_bids doit REFUSER d'envoyer la mise
        # tant que stop.txt existe (check_stop est le premier garde-fou de
        # tick_bids, avant toute suppression de plan). L'ancien test
        # n'appelait que tick, qui ne fait que planifier et ne mise jamais :
        # il passait a vide. stop.txt est cree/supprime dans le repertoire
        # temp de la suite (wiki_api.STOP_FILE), jamais le vrai du projet.
        from datetime import datetime, timedelta, timezone
        fin = datetime.now(timezone.utc) + timedelta(seconds=60)
        cible = {"id": "auction1", "card_id": "card1", "current_bid": 3,
                 "end_at": fin.isoformat(),
                 "card": {"wikipedia_title": "Carte test"}}
        sniper.BID_OK = True
        sniper.ALLOW_WRITES = True
        sniper.solde_wb = lambda s: 200
        sniper.scan_finissantes = lambda s: [cible]
        sniper.estimate_card = lambda *a, **k: {"estimate": 100, "confidence": 0.9}
        appels = []
        sniper.api_post = lambda s, p, payload=None: appels.append((p, payload)) or {"ok": True}
        sniper.api_get = lambda s, p, params=None: {"auction": {"status": "active",
                                                                "current_bid": 3,
                                                                "end_at": fin.isoformat()}}
        sniper.tick(self.db, None)                     # phase 1 : planification
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM sniper_plan").fetchone()[0], 1,
                         "precondition : tick doit avoir planifie la mise")
        self.db.execute("UPDATE sniper_plan SET bid_at=?", (time.time() - 1,))
        self.db.commit()
        open(wiki_api.STOP_FILE, "w").close()          # stop.txt du repertoire temp
        try:
            sniper.tick_bids(self.db, None)            # phase 2 : echeance sous stop.txt
        finally:
            os.remove(wiki_api.STOP_FILE)
        self.assertEqual(appels, [], "aucune mise ne doit partir quand stop.txt existe")
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM sniper_seen").fetchone()[0], 0,
                         "cible jamais marquee vue sans mise envoyee")
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM sniper_plan").fetchone()[0], 1,
                         "le plan reste en attente : stop.txt ne doit pas le consommer")

    def test_enchere_stale_pas_de_mise(self):
        # Cycle complet, deux saveurs du meme contrat : au moment de la mise,
        # tick_bids reverifie la cible via l'API et doit renoncer sans POST.
        # (1) cible non active : statut != 'active' -> cible_perimee.
        # (2) enchere stale : statut encore 'active' mais fin deja passee ->
        #     garde-fin "fin <= maintenant + 8 s" -> cible_perimee.
        # L'ancien test n'appelait que tick, qui ne fait que planifier (et sa
        # cible sans end_at n'etait meme pas planifiee) : il passait a vide.
        from datetime import datetime, timedelta, timezone
        fin = datetime.now(timezone.utc) + timedelta(seconds=60)
        cible = {"id": "auction1", "card_id": "card1", "current_bid": 3,
                 "end_at": fin.isoformat(),
                 "card": {"wikipedia_title": "Carte test"}}
        sniper.BID_OK = True
        sniper.ALLOW_WRITES = True
        sniper.solde_wb = lambda s: 200
        sniper.scan_finissantes = lambda s: [cible]
        sniper.estimate_card = lambda *a, **k: {"estimate": 100, "confidence": 0.9}
        appels = []
        sniper.api_post = lambda s, p, payload=None: appels.append((p, payload)) or {"ok": True}

        def _echeance():
            self.db.execute("UPDATE sniper_plan SET bid_at=?", (time.time() - 1,))
            self.db.commit()
            sniper.tick_bids(self.db, None)

        # Cas 1 : a l'echeance, l'API annonce une enchere deja terminee.
        sniper.api_get = lambda s, p, params=None: {"auction": {"status": "settled",
                                                                "current_bid": 3,
                                                                "end_at": fin.isoformat()}}
        sniper.tick(self.db, None)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM sniper_plan").fetchone()[0], 1,
                         "precondition : mise planifiee")
        _echeance()
        self.assertEqual(appels, [], "aucune mise sur une cible non active")

        # Cas 2 : statut encore 'active' mais fin passee (donnee stale, course
        # perdue) : seul le garde-fin doit bloquer, pas le statut.
        passe = (datetime.now(timezone.utc) - timedelta(seconds=60)).isoformat()
        sniper.api_get = lambda s, p, params=None: {"auction": {"status": "active",
                                                                "current_bid": 3,
                                                                "end_at": passe}}
        sniper.tick(self.db, None)                     # re-planifie : cible jamais consommee
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM sniper_plan").fetchone()[0], 1,
                         "precondition : mise re-planifiee pour le cas stale")
        _echeance()
        self.assertEqual(appels, [], "aucune mise sur une enchere dont la fin est passee")
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM sniper_seen").fetchone()[0], 0,
                         "cible jamais marquee vue sans mise envoyee")


# --------------------------------------------------------------------------
# 5. Tresorerie : double opt-in, fail-closed (P0/P1)
# --------------------------------------------------------------------------

class TestTresorie(unittest.TestCase):
    def setUp(self):
        quiet_logs(tresorie)
        self.old = (tresorie.TREASURY_AUTO, tresorie.ALLOW_WRITES)
        tresorie.TREASURY_AUTO = False
        tresorie.ALLOW_WRITES = False
        self.envoye = []
        self.old_envoie = transferts.simule_ou_envoie
        transferts.simule_ou_envoie = lambda s, items, montant, flag: self.envoye.append(montant)
        self.old_solde = transferts.solde_wb
        transferts.solde_wb = lambda s: 500
        self.old_trades = tresorie.trades_en_attente

    def tearDown(self):
        tresorie.TREASURY_AUTO, tresorie.ALLOW_WRITES = self.old
        transferts.simule_ou_envoie = self.old_envoie
        transferts.solde_wb = self.old_solde
        tresorie.trades_en_attente = self.old_trades

    def test_desactive_par_defaut(self):
        self.assertFalse(tresorie.TREASURY_AUTO, "TREASURY_AUTO=0 par defaut")
        tresorie.tick(None)
        self.assertEqual(self.envoye, [], "aucun envoi sans opt-in dedie")

    def test_verrou_global_seul_insuffisant(self):
        tresorie.TREASURY_AUTO = True
        tresorie.ALLOW_WRITES = False
        tresorie.tick(None)
        self.assertEqual(self.envoye, [])

    def test_fail_closed_trades_illisibles(self):
        tresorie.TREASURY_AUTO = True
        tresorie.ALLOW_WRITES = True
        tresorie.trades_en_attente = lambda s: (None, False)
        tresorie.tick(None)
        self.assertEqual(self.envoye, [], "etat serveur illisible : aucun envoi")

    def test_trade_en_cours_excedent_reel_seulement(self):
        # Ex "test_trade_en_cours_pas_de_doublon" : le verrou anti-doublon
        # (D-17) a ete supprime par D-05 (cee917b, demande utilisateur) car le
        # site deduit les wb A LA CREATION de l'echange (preuve 174 -> trade 74
        # -> 100) : un trade en attente ne bloque plus l'envoi. Le contrat
        # anti-double-depense conserve est teste ici : exactement UN envoi, du
        # montant EXACT de l'excedent reel courant (500-100), jamais les wb
        # deja engages ; l'etat illisible reste fail-closed (test au-dessus).
        tresorie.TREASURY_AUTO = True
        tresorie.ALLOW_WRITES = True
        tresorie.trades_en_attente = lambda s: (1, True)
        tresorie.tick(None)
        self.assertEqual(self.envoye, [400],
                         "1 trade en attente : un seul envoi, excédent réel "
                         "500-100=400, jamais de sur-envoi des wb déjà engagés")

    def test_envoi_autorise_apres_opt_in_complet(self):
        tresorie.TREASURY_AUTO = True
        tresorie.ALLOW_WRITES = True
        tresorie.trades_en_attente = lambda s: (0, True)
        tresorie.tick(None)
        self.assertEqual(self.envoye, [400], "excedent 500 - reserve 100")

    def test_stop_txt(self):
        tresorie.TREASURY_AUTO = True
        tresorie.ALLOW_WRITES = True
        tresorie.trades_en_attente = lambda s: (0, True)
        open(wiki_api.STOP_FILE, "w").close()
        try:
            tresorie.tick(None)
        finally:
            os.remove(wiki_api.STOP_FILE)
        self.assertEqual(self.envoye, [])

    def test_trades_en_attente_formats(self):
        old = tresorie.api_get
        try:
            tresorie.api_get = lambda s, p, params=None: {
                "trades": [{"status": "pending"}, {"status": "done"}]}
            self.assertEqual(tresorie.trades_en_attente(None), (1, True))
            tresorie.api_get = lambda s, p, params=None: {"format": "inconnu"}
            self.assertEqual(tresorie.trades_en_attente(None), (None, False),
                             "format inconnu = illisible (fail-closed)")
            tresorie.api_get = lambda s, p, params=None: None
            self.assertEqual(tresorie.trades_en_attente(None), (None, False))
        finally:
            tresorie.api_get = old


# --------------------------------------------------------------------------
# 6. Estimations : source/shiny separes, TTL, plancher (P1)
# --------------------------------------------------------------------------

class TestEstimations(unittest.TestCase):
    def setUp(self):
        self.db = wiki_api.connect_db()
        self.db.execute("DELETE FROM sales_cache")
        self.db.commit()
        self.old_pooling = wiki_api._pooling_estimate
        wiki_api._pooling_estimate = lambda db, cid, r: None   # cascade testee sans modele P3

    def tearDown(self):
        wiki_api._pooling_estimate = self.old_pooling
        self.db.close()

    def _vente(self, sale_id, card_id, prix, shiny=0, source=None, jours=0):
        from datetime import datetime, timedelta, timezone
        ts = (datetime.now(timezone.utc) - timedelta(days=jours)).isoformat()
        self.db.execute("INSERT OR REPLACE INTO sales_cache(sale_id, card_id, final_price,"
                        " settled_at, rarity, is_shiny, source, fetched_at) VALUES(?,?,?,?,?,?,?,?)",
                        (sale_id, card_id, prix, ts, "R", shiny, source, ts))

    def test_ventes_reelles_utilisees(self):
        for i in range(5):
            self._vente("r%d" % i, "cardA", 100, jours=i)
        res = wiki_api.estimate_card(self.db, "cardA", "R")
        self.assertTrue(res["source"].startswith("card_sales"))
        self.assertAlmostEqual(res["estimate"], 100, delta=5)

    def test_shiny_et_normal_separes(self):
        for i in range(5):
            self._vente("s%d" % i, "cardB", 300, shiny=1, jours=i)
        shiny = wiki_api.estimate_card(self.db, "cardB", "R", is_shiny=True)
        self.assertTrue(shiny["source"].startswith("card_sales"))
        self.assertAlmostEqual(shiny["estimate"], 300, delta=5)
        normal = wiki_api.estimate_card(self.db, "cardB", "R", is_shiny=False)
        self.assertNotIn("card_sales", normal["source"],
                         "les ventes shiny ne doivent jamais servir pour la version normale")

    def test_agregats_price_history_source_distincte(self):
        for i in range(4):
            self._vente("h%d" % i, "cardC", 500, source="price_history", jours=i)
        self.db.execute("INSERT INTO price_history(card_id, bucket, avg, count)"
                        " VALUES('cardC','weekly',480,10)")
        res = wiki_api.estimate_card(self.db, "cardC", "R")
        self.assertEqual(res["source"], "history_weekly(n=1)")
        self.assertEqual(res["confidence"], 0.3, "confiance plafonnee pour les agregats")
        self.assertAlmostEqual(res["estimate"], 480, delta=1)

    def test_shiny_sans_donnee_repli_explicite(self):
        for i in range(5):
            self._vente("n%d" % i, "cardD", 80, shiny=0, jours=i)
        res = wiki_api.estimate_card(self.db, "cardD", "R", is_shiny=True)
        self.assertTrue(res["source"].startswith("card_sales"))
        self.assertAlmostEqual(res["estimate"], 80, delta=5)

    def test_market_state_ttl_perime(self):
        from datetime import datetime, timedelta, timezone
        vieux = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
        self.db.execute("INSERT OR REPLACE INTO market_state VALUES(?,?,?,?,?,?,?,?,?,?)",
                        ("Q", 0, vieux, 999, 900, 1100, 900, 1100, 5, 1.0))
        res = wiki_api.estimate_card(self.db, "cardE", "Q")
        self.assertEqual(res["source"], "floor",
                         "un etat de marche perime ne doit pas servir de reference")
        frais = datetime.now(timezone.utc).isoformat()
        self.db.execute("UPDATE market_state SET updated_at=? WHERE rarity='Q'", (frais,))
        res2 = wiki_api.estimate_card(self.db, "cardE", "Q")
        self.assertTrue(res2["source"].startswith("market("))

    def test_compute_market_state_exclut_agregats(self):
        for i in range(4):
            self._vente("z%d" % i, "cardZ", 50, source="price_history", jours=i)
        wiki_api.compute_market_state(self.db)
        row = self.db.execute("SELECT COUNT(*) FROM market_state WHERE rarity='Z'").fetchone()
        self.assertEqual(row[0], 0, "les agregats hebdo ne sont pas recomptes comme des ventes")

    def test_hedonic_table_absente_ne_leve_pas(self):
        res = wiki_api.estimate_card(self.db, "cardHorsTout", "UR")
        self.assertEqual(res["source"], "floor")
        self.assertEqual(res["confidence"], 0.1)

    def test_entrainer_exclut_agregats(self):
        for i in range(5):
            self._vente("t%d" % i, "cardT", 100, jours=i)
        for i in range(5):
            self._vente("f%d" % i, "cardT", 900, source="price_history", jours=i)
        model = modele_prix2.entrainer(self.db)
        self.assertIsNotNone(model)
        self.assertEqual(model["priors"]["R"]["n"], 5, "seules les ventes reelles entrainent")


# --------------------------------------------------------------------------
# 7. Collection : import incomplet = aucun snapshot (P1)
# --------------------------------------------------------------------------

class TestCollection(unittest.TestCase):
    def setUp(self):
        self.db = wiki_api.connect_db()
        self.addCleanup(self.db.close)
        quiet_logs(analyse_marche)
        self.db.execute("DELETE FROM sales_cache")
        self.db.execute("CREATE TABLE IF NOT EXISTS collection_analytics("
                        "card_id TEXT PRIMARY KEY, title TEXT, rarity TEXT, is_shiny INTEGER,"
                        " atk INTEGER, def INTEGER, q_score REAL, pageviews INTEGER,"
                        " category TEXT, copies INTEGER, first_seen TEXT, last_seen TEXT,"
                        " est_first REAL, est_now REAL, conf REAL, source TEXT,"
                        " potential REAL, recommendation TEXT, reason TEXT, updated_at TEXT)")
        self.db.execute("CREATE TABLE IF NOT EXISTS pageviews_history("
                        "jour TEXT, card_id TEXT, pageviews INTEGER, PRIMARY KEY(jour, card_id))")
        self.db.execute("CREATE TABLE IF NOT EXISTS collection_value_history("
                        "snapshot_date TEXT PRIMARY KEY, total REAL, n_cards INTEGER)")
        self.db.execute("CREATE TABLE IF NOT EXISTS market_state_history("
                        "snapshot_date TEXT, rarity TEXT, is_shiny INTEGER, median REAL)")
        self.db.commit()

    def test_erreur_reseau_import_incomplet(self):
        analyse_marche.api_get = lambda s, p, params=None: None
        res = analyse_marche.fetch_collection(None)
        self.assertFalse(res["complete"])
        self.assertEqual(res["error"], "network")

    def test_page_courte_import_complet(self):
        cartes = [{"id": "c%d" % i, "rarity": "C", "pageviews": 10, "q_score": 5}
                  for i in range(3)]
        analyse_marche.api_get = lambda s, p, params=None: cartes
        res = analyse_marche.fetch_collection(None)
        self.assertTrue(res["complete"])
        self.assertEqual(res["pages"], 1)
        self.assertEqual(len(res["cards"]), 3)

    def test_refresh_incomplet_ne_reecrit_rien(self):
        self.db.execute("DELETE FROM collection_value_history")
        self.db.execute("INSERT OR REPLACE INTO collection_value_history VALUES('2099-01-01',1,1)")
        self.db.commit()
        analyse_marche.api_get = lambda s, p, params=None: None
        analyse_marche.refresh_collection(self.db, None)
        n = self.db.execute("SELECT COUNT(*) FROM collection_value_history").fetchone()[0]
        self.assertEqual(n, 1, "snapshot precedent conserve, aucun import partiel ecrit")

    def test_refresh_complet_ecrit_le_snapshot(self):
        cartes = [{"id": "c1", "rarity": "R", "pageviews": 100, "q_score": 40,
                   "wikipedia_title": "Carte 1"}]
        analyse_marche.api_get = lambda s, p, params=None: cartes
        analyse_marche.refresh_collection(self.db, None)
        row = self.db.execute("SELECT total, n_cards FROM collection_value_history "
                              "WHERE snapshot_date != '2099-01-01'").fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row[1], 1)


# --------------------------------------------------------------------------
# 8. Ventes auto : absence confirmee 2 fois avant archivage (P1)
# --------------------------------------------------------------------------

class TestVentesAuto(unittest.TestCase):
    def setUp(self):
        quiet_logs(ventes_auto)
        self.db = wiki_api.connect_db()
        # schema miroir de ventes_auto.ensure_sales_tables (source de verite
        # PROD bot.db) : clore_enchere/drain_accepted lisent title, base_price,
        # proposed_at, relist... pas titre/prix/created_at (drift de schema).
        self.db.execute("CREATE TABLE IF NOT EXISTS proposals("
                        "id TEXT PRIMARY KEY, card_id TEXT, title TEXT, rarity TEXT,"
                        " est REAL, conf REAL, base_price REAL, duration_min INTEGER,"
                        " score REAL, proposed_at TEXT, status TEXT, final_price REAL,"
                        " sold_at TEXT, is_shiny INTEGER DEFAULT 0, prio INTEGER DEFAULT 0,"
                        " attempts INTEGER DEFAULT 0, relist INTEGER DEFAULT 0,"
                        " peu_fiable INTEGER DEFAULT 0)")
        self.db.execute("CREATE TABLE IF NOT EXISTS rarity_fails("
                        "rarity TEXT PRIMARY KEY, fails INTEGER)")
        self.db.execute("DELETE FROM listings")
        self.db.execute("DELETE FROM proposals")
        from datetime import datetime, timedelta, timezone
        vieux = (datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat()
        self.db.execute("INSERT INTO listings(auction_id, card_id, listed_at, base_price,"
                        " duration_min, status) VALUES('a1','c1',?,10,60,'active')", (vieux,))
        # relist = RELIST_MAX : budget de relance epuise -> clore_enchere doit
        # archiver en 'expiree' (avec du budget restant, la carte repartirait
        # en 'pending' a -5 % au lieu d'expirer)
        self.db.execute("INSERT INTO proposals(id, card_id, title, rarity, est,"
                        " base_price, proposed_at, status, relist)"
                        " VALUES('p1','c1','Carte 1','R',10.0,10.0,?,'listed',?)",
                        (vieux, ventes_auto.RELIST_MAX))
        self.db.commit()
        ventes_auto._ABSENCES.clear()
        self.old_get = ventes_auto.api_get
        ventes_auto.api_get = self._get

    def tearDown(self):
        ventes_auto.api_get = self.old_get
        self.db.close()

    def _get(self, session, path, params=None):
        if path.endswith("/mine"):
            return {"selling": []}          # enchere absente du compte serveur
        return None                          # detail illisible (reseau)

    def test_premiere_absence_n_archive_pas(self):
        ventes_auto.monitor_listings(self.db, None)
        st = self.db.execute("SELECT status FROM listings WHERE auction_id='a1'").fetchone()[0]
        self.assertEqual(st, "active")
        self.assertEqual(ventes_auto._ABSENCES.get("a1"), 1)

    def test_deux_absences_consecutives_archivent(self):
        ventes_auto.monitor_listings(self.db, None)
        ventes_auto.monitor_listings(self.db, None)
        st = self.db.execute("SELECT status, final_price FROM listings WHERE auction_id='a1'").fetchone()
        self.assertEqual(st[0], "settled")
        self.assertIsNone(st[1], "absence simple = pas la preuve d'une vente")
        ps = self.db.execute("SELECT status FROM proposals WHERE id='p1'").fetchone()[0]
        self.assertEqual(ps, "expiree")

    def test_presence_rearme_le_compteur(self):
        ventes_auto.monitor_listings(self.db, None)
        ventes_auto.api_get = lambda s, p, params=None: (
            {"selling": [{"id": "a1"}]} if p.endswith("/mine") else {"auction": {"status": "active"}})
        ventes_auto.monitor_listings(self.db, None)
        self.assertEqual(ventes_auto._ABSENCES.get("a1"), 0)
        st = self.db.execute("SELECT status FROM listings WHERE auction_id='a1'").fetchone()[0]
        self.assertEqual(st, "active")


# --------------------------------------------------------------------------
# 9. Panneau : liste blanche robots, sessions, TTL (P0)
# --------------------------------------------------------------------------

class TestPanneau(unittest.TestCase):
    def test_robots_non_autorises_rejetes(self):
        for nom in ("inconnu", "../../etc/passwd", "x; calc", "<script>", ""):
            res = panneau.action_robot(nom, "robot_stop")
            self.assertIn("err", res, nom)
            res2 = panneau.log_robot(nom)
            self.assertIn("err", res2, nom)

    def test_robots_autorises_reconnus(self):
        self.assertIn("sniper", panneau.ROBOTS_AUTORISES)
        self.assertIn("tresorie", panneau.ROBOTS_AUTORISES)
        self.assertIn("analyse_horaire", panneau.ROBOTS_AUTORISES)
        # 08/12 : ce test tuait le VRAI sniper (action_robot -> _pid_de ->
        # taskkill /F sur les process reels). Simulation du chemin production
        # sans danger : _pid_de neutralise (aucun PID) et WIKI_TEST retire le
        # temps du test, tous deux restaures en finally quoi qu'il arrive.
        orig_pid_de = panneau._pid_de
        wiki_test = os.environ.pop("WIKI_TEST", None)
        panneau._pid_de = lambda nom: []
        try:
            res = panneau.action_robot("sniper", "robot_stop")
            self.assertNotIn("err", res)        # script existant, whitelist OK
        finally:
            panneau._pid_de = orig_pid_de
            if wiki_test is not None:
                os.environ["WIKI_TEST"] = wiki_test

    def test_robot_stop_refuse_en_mode_test(self):
        # Garde-fou production 08/12 : WIKI_TEST=1 (pose par la suite) ->
        # robot_stop/robot_restart echouent proprement, aucun taskkill.
        # Ceinture de bretelles : _pid_de monkeypatche, donc meme si le
        # garde-fou regressait, ce test ne pourrait tuer aucun process vivant.
        orig_pid_de = panneau._pid_de
        panneau._pid_de = lambda nom: []
        try:
            for typ in ("robot_stop", "robot_restart"):
                res = panneau.action_robot("sniper", typ)
                self.assertIn("err", res, typ)
                self.assertIn("WIKI_TEST", res["err"], typ)
        finally:
            panneau._pid_de = orig_pid_de

    def test_action_inconnue(self):
        self.assertIn("err", panneau.do_action({"type": "nimportequoi"}))

    def test_ttl_session(self):
        tok = "a" * 32
        panneau._tokens[tok] = time.time() - panneau.TOKEN_TTL_S - 5

        class H1:
            headers = {"X-Auth": tok}
        self.assertFalse(panneau.H._auth(H1()), "token expire refuse")
        self.assertNotIn(tok, panneau._tokens)

        panneau._tokens[tok] = time.time()

        class H2:
            headers = {"X-Auth": tok}
        self.assertTrue(panneau.H._auth(H2()))

        class H3:
            headers = {"X-Auth": "b" * 32}
        self.assertFalse(panneau.H._auth(H3()), "token inconnu refuse")


class TestPanneauPause(unittest.TestCase):
    """Actions pause/reprise du panneau (table vente_stop) : aucune exception
    sur une action incomplete, et sur une db sans table vente_stop (vieille
    base pas encore migree) le pas_vente doit la creer et repondre ok."""

    def setUp(self):
        self.db = wiki_api.connect_db()
        panneau._ensure(self.db)             # proposals presentes, comme une db panneau
        self.db.execute("DROP TABLE IF EXISTS vente_stop")
        self.db.commit()

    def tearDown(self):
        for _ in range(3):
            try:
                self.db.commit()
                self.db.execute("DROP TABLE IF EXISTS proposals")
                self.db.execute("DROP TABLE IF EXISTS vente_stop")
                self.db.commit()
                break
            except Exception:
                time.sleep(1)
        self.db.close()

    def test_pas_vente_sans_id_erreur_sans_exception(self):
        res = panneau.do_action({"type": "pas_vente"})
        self.assertIn("err", res, "pas d'id : erreur propre, jamais d'exception")

    def test_reprendre_vente_inconnue_erreur_propre(self):
        res = panneau.do_action({"type": "reprendre_vente", "id": "inconnu"})
        self.assertIn("carte non trouvee", res["err"])

    def test_pas_vente_cree_la_table_sur_db_sans_vente_stop(self):
        res = panneau.do_action({"type": "pas_vente", "id": "factice"})
        self.assertNotIn("err", res, "pas_vente doit repondre ok sans table vente_stop")
        row = self.db.execute("SELECT card_id FROM vente_stop WHERE card_id='factice'").fetchone()
        self.assertIsNotNone(row, "la table vente_stop doit etre creee et la pause enregistree")


# --------------------------------------------------------------------------
# 10. SQLite : coherence sous concurrence (P1/P2)
# --------------------------------------------------------------------------

class TestConcurrence(unittest.TestCase):
    def test_ecritures_concurrentes_sans_perte(self):
        N_THREADS, N_ECR = 4, 25

        def ecrivain(k):
            db = wiki_api.connect_db()
            try:
                for i in range(N_ECR):
                    db.execute("INSERT OR REPLACE INTO estimates(card_id, computed_at,"
                               " estimate, source, confidence) VALUES(?,?,?,?,?)",
                               ("c%d_%d" % (k, i), wiki_api.now_iso(), 10 + i, "test", 0.5))
                    db.commit()
            finally:
                db.close()

        fils = [threading.Thread(target=ecrivain, args=(k,)) for k in range(N_THREADS)]
        for f in fils:
            f.start()
        for f in fils:
            f.join()
        db = wiki_api.connect_db()
        n = db.execute("SELECT COUNT(*) FROM estimates WHERE source='test'").fetchone()[0]
        db.close()
        self.assertEqual(n, N_THREADS * N_ECR, "aucune ecriture perdue sous contention")

    def test_connect_db_idempotent(self):
        db1 = wiki_api.connect_db()
        db2 = wiki_api.connect_db()
        cols = {r[1] for r in db1.execute("PRAGMA table_info(sales_cache)")}
        self.assertIn("is_shiny", cols)
        self.assertIn("source", cols)
        db1.close()
        db2.close()


# --------------------------------------------------------------------------
# 11. Points P2 de l'audit (AUD-15/16/21/23/28/29/32)
# --------------------------------------------------------------------------

class TestAuditP2(unittest.TestCase):
    def setUp(self):
        self.db = wiki_api.connect_db()
        quiet_logs(analyse_marche, ventes_auto)
        self.addCleanup(self.db.close)

    def test_chemins_absolus(self):
        import inspect
        self.assertTrue(os.path.isabs(wiki_api.BASE_DIR))
        self.assertTrue(os.path.isfile(os.path.join(wiki_api.BASE_DIR, "wiki_api.py")))
        src_mod = inspect.getsource(wiki_api)
        self.assertIn('os.path.join(BASE_DIR, ".env")', src_mod)
        self.assertIn('os.path.join(BASE_DIR, "bot.db")', src_mod)
        self.assertIn('os.path.join(BASE_DIR, "stop.txt")', src_mod)

    def test_upsert_conserve_first_seen(self):
        analyse_marche.ensure_tables(self.db)
        a = {"id": "ench1", "card_id": "c1", "rarity": "R", "is_shiny": 0,
             "base_amount": 10, "current_bid": 5, "status": "active"}
        analyse_marche.upsert_auction(self.db, a)
        self.db.execute("UPDATE auctions_seen SET first_seen='2026-01-01T10:00:00+00:00'"
                        " WHERE auction_id='ench1'")
        a["current_bid"] = 7
        analyse_marche.upsert_auction(self.db, a)
        row = self.db.execute("SELECT first_seen, last_seen, last_bid FROM auctions_seen"
                              " WHERE auction_id='ench1'").fetchone()
        self.assertEqual(row[0], "2026-01-01T10:00:00+00:00", "first_seen preserve")
        self.assertEqual(row[2], 7, "champs evolues mis a jour")

    def test_decide_watch_margin(self):
        rec, reason = analyse_marche.decide(100, 0.5, 1, 50, 0.5, 0.5)
        self.assertEqual(rec, "watch")
        self.assertEqual(analyse_marche.decide(100, 0.5, 1, 80, 0.6, 0.5)[0], "hold")

    def _proposals(self):
        # schema miroir de ventes_auto.ensure_sales_tables (source de verite PROD)
        self.db.execute("CREATE TABLE IF NOT EXISTS proposals("
                        "id TEXT PRIMARY KEY, card_id TEXT, title TEXT, rarity TEXT,"
                        " est REAL, conf REAL, base_price REAL, duration_min INTEGER,"
                        " score REAL, proposed_at TEXT, status TEXT, final_price REAL,"
                        " sold_at TEXT, is_shiny INTEGER DEFAULT 0, prio INTEGER DEFAULT 0,"
                        " attempts INTEGER DEFAULT 0, relist INTEGER DEFAULT 0,"
                        " peu_fiable INTEGER DEFAULT 0)")
        self.db.execute("DELETE FROM proposals")
        for cid in ("abc1", "abc2"):
            self.db.execute("INSERT INTO proposals(id, card_id, title, base_price,"
                            " duration_min, is_shiny, score, status)"
                            " VALUES(?,?,?,?,?,?,1.0,'pending')",
                            (cid, cid, "Carte " + cid, 10, 30, 0))
        self.db.commit()

    def test_approve_prefix_ambigu_ne_rien_fait(self):
        self._proposals()

        def interdit(*a, **k):
            raise AssertionError("action sur prefixe ambigu")
        old_fs, old_lc = ventes_auto.free_slots, ventes_auto.list_card
        ventes_auto.free_slots = interdit
        ventes_auto.list_card = interdit
        try:
            ventes_auto.approve(self.db, None, "abc")
            st = {r[0] for r in self.db.execute("SELECT status FROM proposals")}
            self.assertEqual(st, {"pending"})
            ventes_auto.reject(self.db, "abc")
            st = {r[0] for r in self.db.execute("SELECT status FROM proposals")}
            self.assertEqual(st, {"pending"})
        finally:
            ventes_auto.free_slots, ventes_auto.list_card = old_fs, old_lc

    def test_approve_prefix_unique_liste(self):
        self._proposals()
        old_fs, old_lc = ventes_auto.free_slots, ventes_auto.list_card
        ventes_auto.free_slots = lambda db, s: 1
        ventes_auto.list_card = lambda s, d, cid, price, dur, shiny: {"id": "ok"}
        try:
            ventes_auto.approve(self.db, None, "abc1")
            st = dict(self.db.execute("SELECT card_id, status FROM proposals").fetchall())
            self.assertEqual(st["abc1"], "listed")
            self.assertEqual(st["abc2"], "pending")
        finally:
            ventes_auto.free_slots, ventes_auto.list_card = old_fs, old_lc

    def test_human_state_post_done_generique_ne_clot_plus(self):
        # Forme canonique depuis le 07/12 : _human_state renvoie un dict PAR
        # DOMAINE {"packs": ts|'', "vente": ts|''} (banderoles independantes ;
        # static/app.js traite l'ancienne string simple comme format historique
        # et recoit_cookie.py /etat expose le meme dict). Le contrat ne change
        # pas : un post_done generique (sans path /api/marketplace) ne ferme
        # pas la banderole packs, un paquet reellement ouvert la confirme.
        captcha = {"event": "drain_stopped_human_check", "ts": "2026-01-01T10:00:00"}
        post = {"event": "post_done", "status": 200, "ts": "2026-01-01T10:05:00"}
        recupere = panneau._human_state([post, captcha])
        self.assertEqual(recupere, {"packs": "10:00:00", "vente": ""},
                         "un post_done generique ne doit pas faire disparaitre l'incident")
        ouvert = {"event": "pack_opened", "ts": "2026-01-01T10:05:00"}
        self.assertEqual(panneau._human_state([ouvert, captcha]),
                         {"packs": "", "vente": ""},
                         "un paquet reellement ouvert confirme la reprise")

    def test_cards_index_incomplet_ne_remplace_pas_le_cache(self):
        old_get = panneau.api_get
        pleine = {"collection": [{"card": {"id": "x%d" % i}} for i in range(50)]}
        try:
            panneau._cards_cache["d"] = {"ancien": 1}
            panneau._cards_cache["t"] = 0.0
            panneau.api_get = lambda s, p, params=None: pleine
            res = panneau.cards_index(None)
            self.assertEqual(res, {"ancien": 1}, "index incomplet : cache conserve")
            panneau.api_get = lambda s, p, params=None: {"collection": [
                {"card": {"id": "nouveau"}}]}
            res = panneau.cards_index(None)
            self.assertIn("nouveau", res, "page courte = preuve de fin, cache remplace")
        finally:
            panneau.api_get = old_get

    def test_entrainer_validation_temporelle_et_conf_calibree(self):
        rows = [("c%d" % i, 100.0 + i, "R", 100 + i, 50, "2026-01-%02dT00:00:00" % (i + 1))
                for i in range(40)]
        coef, meta = entrainer_modele.entrainer_et_valider(rows)
        self.assertTrue(coef)
        self.assertEqual(meta["n"], 40)
        self.assertEqual(meta["n_val"], 8)
        self.assertIsNotNone(meta["mdape_val"])
        self.assertGreaterEqual(meta["conf"], 0.05)
        self.assertLessEqual(meta["conf"], 0.45)

    def test_hedonic_confiance_du_modele(self):
        self.db.execute("CREATE TABLE IF NOT EXISTS hedonic_model(key TEXT PRIMARY KEY, value TEXT)")
        import json as _json
        model = {"coef": [0.0] * 7, "n": 30, "r2": 0.5, "conf": 0.42}
        self.db.execute("INSERT OR REPLACE INTO hedonic_model VALUES('model', ?)",
                        (_json.dumps(model),))
        self.db.execute("CREATE TABLE IF NOT EXISTS collection_analytics("
                        "card_id TEXT PRIMARY KEY, pageviews INTEGER, q_score REAL)")
        self.db.execute("INSERT OR REPLACE INTO collection_analytics VALUES('cH', 100, 50)")
        res = wiki_api._hedonic_estimate(self.db, "cH", "R")
        self.assertEqual(res["confidence"], 0.42, "confiance calibree du modele, plus constante")


class TestAuditP3(unittest.TestCase):
    """Interface : KPI honnetes, gain realise partage, libelles en francais."""

    def setUp(self):
        self.db = wiki_api.connect_db()
        self.addCleanup(self.db.close)

    def test_gain_realise_fifo_et_paquets(self):
        self.db.execute("CREATE TABLE IF NOT EXISTS flux_wb("
                        "nid TEXT PRIMARY KEY, type_n TEXT, titre TEXT, "
                        "montant REAL, ts TEXT)")
        rows = [("a1", "achat", "Carte A", 100.0, "2026-01-01T10:00:00"),
                ("a2", "achat", "Carte A", 60.0, "2026-01-02T10:00:00"),
                ("v1", "vente", "Carte A", 150.0, "2026-01-03T10:00:00"),
                ("v2", "vente", "Carte B", 40.0, "2026-01-03T11:00:00")]
        self.db.executemany("INSERT OR REPLACE INTO flux_wb VALUES(?,?,?,?,?)", rows)
        # FIFO : (150-100) + vente de la carte de paquet comptee entiere (40) = 90
        self.assertEqual(wiki_api.gain_realise(self.db), 90.0)

    def test_gain_realise_table_absente(self):
        self.db.execute("DROP TABLE IF EXISTS flux_wb")
        self.db.commit()
        self.assertEqual(wiki_api.gain_realise(self.db), 0.0,
                         "flux_wb absent (panneau jamais lance) : gain nul, pas de crash")

    def test_solde_reel_persiste_et_relu(self):
        wiki_api.ecrire_solde(self.db, 100.0)
        val = wiki_api.lire_solde(self.db)
        self.assertEqual(val["val"], 100.0)
        self.assertIn("ts", val)

    def test_libelle_source_francais(self):
        self.assertEqual(wiki_api.libelle_source("card_sales(n=3/5)"), "ventes réelles (n=3/5)")
        self.assertEqual(wiki_api.libelle_source("market(R,shiny=0,n=5)"), "marché (R,n=5)")
        self.assertEqual(wiki_api.libelle_source("floor"), "plancher")
        self.assertEqual(wiki_api.libelle_source("hedonic(n=120)"), "modèle (n=120)")
        self.assertEqual(wiki_api.libelle_source("pooling(n=8,w=0.9)"), "ventes groupées (n=8,w=0.9)")
        self.assertEqual(wiki_api.libelle_source("source_inconnue"), "source_inconnue")

    def test_dashboard_et_panneau_harmonises(self):
        import inspect
        src_d = inspect.getsource(dashboard)
        self.assertIn(".r-UR{", src_d, "badge UR stylé dans le dashboard")
        self.assertIn("lire_solde", src_d, "dashboard : solde réel lu en base")
        self.assertIn("gain_realise", src_d, "dashboard : gain réalisé partagé")
        self.assertIn("Solde réel", src_d, "KPI solde réel distinct de la valeur collection")
        self.assertIn("Valeur collection", src_d, "KPI valeur collection renommée")
        self.assertNotIn('id="cd"', src_d, "div morte supprimée")
        self.assertIn("#31c46f", src_d, "accent vert harmonisé avec le panneau")
        src_p = inspect.getsource(panneau)
        self.assertIn("heures en UTC", src_p, "mention UTC dans le panneau")
        self.assertNotIn("im\u00e9diat", src_p, "faute corrigée")
        self.assertNotIn("mod\u00e8le, snipe", src_p, "description de la chaîne corrigée")
        self.assertIn("gain_realise(db)", src_p, "panneau : calcul de gain mutualisé")
        self.assertIn("ecrire_solde", src_p, "panneau : persiste le solde réel")


# --------------------------------------------------------------------------
# 12. Blacklist durable (refus panneau -> bot.db + blacklist.txt)
#     Regression Nintendo 64 (07/12/2026) : le refus du panneau n'ecrivait
#     que l'ID dans blacklist.txt ; l'entree a disparu du fichier (edition
#     manuelle) et la carte a ete re-proposee, auto-acceptee puis vendue.
#     Desormais bot.db est la source durable, le fichier un relai visible.
# --------------------------------------------------------------------------

N64_ID = "d51ddf9f-bbab-40f5-91e7-3879efef545c"
N64_TITRE = "Nintendo 64"
_BL = os.path.join(_TMP, "blacklist.txt")   # chemin ABSOLU : un module importe
# peut faire os.chdir (dashboard le faisait) et le cwd n'est plus _TMP ; avec
# un chemin relatif la classe effasait le VRAI blacklist.txt de production.


class TestBlacklistDurable(unittest.TestCase):
    def setUp(self):
        quiet_logs(ventes_auto)
        self.db = wiki_api.connect_db()
        ventes_auto.blacklist_db(self.db)               # cree la table si besoin
        self.db.execute("DELETE FROM blacklist")
        self.db.commit()
        open(_BL, "w", encoding="utf-8").close()        # fichier VIDE = le bug du 07/12

    def tearDown(self):
        # drop sur LA connexion du test (une 2e connexion tombe sur
        # "database is locked" si un curseur de lecture traine ailleurs)
        for _ in range(3):
            try:
                self.db.commit()
                self.db.execute("DROP TABLE IF EXISTS proposals")
                self.db.execute("DROP TABLE IF EXISTS blacklist")
                self.db.commit()
                break
            except Exception:
                time.sleep(1)
        self.db.close()
        if os.path.exists(_BL):
            os.remove(_BL)

    def _blacklist_n64(self):
        self.db.execute("INSERT OR REPLACE INTO blacklist(card_id, title, added_at) VALUES(?,?,?)",
                        (N64_ID, N64_TITRE, wiki_api.now_iso()))
        self.db.commit()

    def test_db_survit_a_ledition_du_fichier(self):
        self._blacklist_n64()
        bl = ventes_auto.blacklist_complet(self.db)
        self.assertIn(N64_ID, bl, "l'ID doit rester bloque meme si blacklist.txt est vide")
        self.assertIn(N64_TITRE.lower(), bl, "le titre doit aussi bloquer (sous-chaine)")

    def test_candidates_exclut_la_carte_en_db(self):
        self._blacklist_n64()
        coll = {"collection": [
            {"card": {"id": N64_ID, "wikipedia_title": N64_TITRE, "rarity": "Super Rare"}, "is_shiny": 0},
            {"card": {"id": "autre-1", "wikipedia_title": "Autre Carte", "rarity": "Common"}, "is_shiny": 0},
        ]}
        ventes_auto.api_get = lambda s, p, params=None: coll if p.endswith("/my-collection") else None
        out = ventes_auto.candidates(self.db, None, ventes_auto.blacklist_complet(self.db))
        ids = [c[0]["id"] for c in out]
        self.assertNotIn(N64_ID, ids, "Nintendo 64 ne doit plus jamais etre proposee")
        self.assertIn("autre-1", ids, "les autres cartes passent toujours")

    def test_refus_panneau_ecrit_db_et_fichier(self):
        db = wiki_api.connect_db()
        panneau._ensure(db)
        db.execute("INSERT INTO proposals(id, card_id, title, base_price, duration_min, status)"
                   " VALUES(999, ?, ?, 294, 30, 'pending')", (N64_ID, N64_TITRE))
        db.commit()
        db.close()
        # panneau.BASE pointe le projet : le rediriger vers _TMP pour que le
        # fichier ecrit par le refus soit celui du test, pas la production
        base_avant = panneau.BASE
        panneau.BASE = _TMP
        try:
            res = panneau.do_validate({"id": 999, "action": "non"})
        finally:
            panneau.BASE = base_avant
        self.assertNotIn("err", res)
        d = wiki_api.connect_db()
        row = d.execute("SELECT title FROM blacklist WHERE card_id=?", (N64_ID,)).fetchone()
        d.close()
        self.assertIsNotNone(row, "le refus doit ecrire dans bot.db (durable)")
        self.assertEqual(row[0], N64_TITRE)
        with open(_BL, encoding="utf-8") as f:
            contenu = f.read()
        self.assertIn(N64_ID, contenu, "l'ID doit etre dans le fichier")
        self.assertIn(N64_TITRE, contenu, "le titre (lisible) doit etre dans le fichier aussi")

    def test_drain_refuse_une_carte_blacklistee_en_db(self):
        self._blacklist_n64()
        self.db.execute("DROP TABLE IF EXISTS proposals")
        self.db.execute("CREATE TABLE proposals(id INTEGER PRIMARY KEY AUTOINCREMENT, card_id TEXT,"
                        " title TEXT, rarity TEXT, est REAL, conf REAL, base_price REAL,"
                        " duration_min INTEGER, score REAL, proposed_at TEXT, status TEXT,"
                        " final_price REAL, sold_at TEXT, is_shiny INTEGER, prio INTEGER,"
                        " attempts INTEGER, relist INTEGER, peu_fiable INTEGER)")
        self.db.execute("INSERT INTO proposals(id, card_id, title, base_price, duration_min, status)"
                        " VALUES(1, ?, ?, 382, 10, 'accepted')", (N64_ID, N64_TITRE))
        self.db.commit()
        old_get, old_own = ventes_auto.api_get, ventes_auto.owned_map
        ventes_auto.api_get = lambda s, p, params=None: {"sellingCount": 0, "maxConcurrentAuctions": 5}
        ventes_auto.owned_map = lambda s: {N64_ID: "ex1"}   # possedee : seul le blacklist doit l'arreter
        try:
            ventes_auto.drain_accepted(self.db, None)
        finally:
            ventes_auto.api_get, ventes_auto.owned_map = old_get, old_own
        st = self.db.execute("SELECT status FROM proposals WHERE id=1").fetchone()[0]
        self.assertEqual(st, "refusee", "drain ne doit jamais lister une carte blacklistee en db")


class TestVenteStop(unittest.TestCase):
    """Pause de vente reversible (bouton panneau « ⏸ Pause », table
    vente_stop) : distincte de la blacklist (« jamais vendre »). Le drain ne
    doit JAMAIS lister une carte en pause, meme acceptee avant la pause, et
    la reprise doit la reautoriser."""

    def setUp(self):
        quiet_logs(ventes_auto)
        self.db = wiki_api.connect_db()
        self.db.execute(ventes_auto.VS_SQL)
        self.db.execute("DELETE FROM vente_stop")
        self.db.commit()

    def tearDown(self):
        for _ in range(3):
            try:
                self.db.commit()
                self.db.execute("DROP TABLE IF EXISTS proposals")
                self.db.execute("DROP TABLE IF EXISTS vente_stop")
                self.db.commit()
                break
            except Exception:
                time.sleep(1)
        self.db.close()

    def _pause(self, cid, titre):
        self.db.execute("INSERT OR REPLACE INTO vente_stop(card_id, title, added_at) VALUES(?,?,?)",
                        (cid, titre, wiki_api.now_iso()))
        self.db.commit()

    def test_candidates_exclut_la_carte_en_pause(self):
        self._pause("pause-1", "Shrek")
        self.assertIn("pause-1", ventes_auto.interdits_vente(self.db))
        coll = {"collection": [
            {"card": {"id": "pause-1", "wikipedia_title": "Shrek", "rarity": "Super Rare"}, "is_shiny": 0},
            {"card": {"id": "autre-1", "wikipedia_title": "Autre Carte", "rarity": "Common"}, "is_shiny": 0},
        ]}
        old_get = ventes_auto.api_get
        ventes_auto.api_get = lambda s, p, params=None: coll if p.endswith("/my-collection") else None
        try:
            out = ventes_auto.candidates(self.db, None, ventes_auto.interdits_vente(self.db))
        finally:
            ventes_auto.api_get = old_get
        ids = [c[0]["id"] for c in out]
        self.assertNotIn("pause-1", ids, "une carte en pause de vente ne doit pas etre proposee")
        self.assertIn("autre-1", ids, "les autres cartes passent toujours")

    def test_drain_refuse_une_carte_en_pause_apres_acceptation(self):
        self._pause("pause-1", "Shrek")
        self.db.execute("DROP TABLE IF EXISTS proposals")
        self.db.execute("CREATE TABLE proposals(id INTEGER PRIMARY KEY AUTOINCREMENT, card_id TEXT,"
                        " title TEXT, rarity TEXT, est REAL, conf REAL, base_price REAL,"
                        " duration_min INTEGER, score REAL, proposed_at TEXT, status TEXT,"
                        " final_price REAL, sold_at TEXT, is_shiny INTEGER, prio INTEGER,"
                        " attempts INTEGER, relist INTEGER, peu_fiable INTEGER)")
        self.db.execute("INSERT INTO proposals(id, card_id, title, base_price, duration_min, status)"
                        " VALUES(1, 'pause-1', 'Shrek', 382, 10, 'accepted')")
        self.db.commit()
        old_get, old_own = ventes_auto.api_get, ventes_auto.owned_map
        ventes_auto.api_get = lambda s, p, params=None: {"sellingCount": 0, "maxConcurrentAuctions": 5}
        ventes_auto.owned_map = lambda s: {"pause-1": "ex1"}   # possedee : seule la pause doit l'arreter
        try:
            ventes_auto.drain_accepted(self.db, None)
        finally:
            ventes_auto.api_get, ventes_auto.owned_map = old_get, old_own
        st = self.db.execute("SELECT status FROM proposals WHERE id=1").fetchone()[0]
        self.assertEqual(st, "refusee", "drain ne doit jamais lister une carte en pause de vente")

    def test_drain_refuse_une_carte_en_pause_meme_slots_pleins(self):
        # Regression 07/12 (N64 restee 'accepted' des heures puis vendue 421 wb) :
        # le controle blacklist/pause etait APRES "if slots <= 0: break", donc
        # une carte interdite acceptee n'etait jamais refusee tant que les
        # slots etaient pleins. Le refus doit passer avant la file pleine,
        # sans aucun POST.
        self._pause("pause-1", "Shrek")
        self.db.execute("DROP TABLE IF EXISTS proposals")
        self.db.execute("CREATE TABLE proposals(id INTEGER PRIMARY KEY AUTOINCREMENT, card_id TEXT,"
                        " title TEXT, rarity TEXT, est REAL, conf REAL, base_price REAL,"
                        " duration_min INTEGER, score REAL, proposed_at TEXT, status TEXT,"
                        " final_price REAL, sold_at TEXT, is_shiny INTEGER, prio INTEGER,"
                        " attempts INTEGER, relist INTEGER, peu_fiable INTEGER)")
        self.db.execute("INSERT INTO proposals(id, card_id, title, base_price, duration_min, status)"
                        " VALUES(1, 'pause-1', 'Shrek', 382, 10, 'accepted')")
        self.db.commit()
        old_own, old_fs = ventes_auto.owned_map, ventes_auto.free_slots
        ventes_auto.free_slots = lambda db, s: 0     # slots pleins : exactement le cas du bug
        ventes_auto.owned_map = lambda s: {}
        try:
            ventes_auto.drain_accepted(self.db, None)
        finally:
            ventes_auto.owned_map, ventes_auto.free_slots = old_own, old_fs
        st = self.db.execute("SELECT status FROM proposals WHERE id=1").fetchone()[0]
        self.assertEqual(st, "refusee", "carte en pause acceptee : refusee meme quand slots=0")

    def test_reprise_reautorise_la_vente(self):
        self._pause("pause-2", "Carte Pause")
        self.assertIn("pause-2", ventes_auto.interdits_vente(self.db))
        self.db.execute("DELETE FROM vente_stop WHERE card_id=?", ("pause-2",))
        self.db.commit()
        self.assertNotIn("pause-2", ventes_auto.interdits_vente(self.db),
                         "apres « Reprendre » la carte doit pouvoir etre vendue a nouveau")


class TestStatsEver(unittest.TestCase):
    def setUp(self):
        quiet_logs(stats_ever)
        self.db = wiki_api.connect_db()
        self.db.execute(stats_ever.TABLE_SQL)
        self.db.execute("DELETE FROM stats_ever")
        self.db.commit()

    def tearDown(self):
        try:
            self.db.execute("DROP TABLE IF EXISTS stats_ever")
            self.db.commit()
        finally:
            self.db.close()

    def test_snapshot_un_par_jour(self):
        s = {"tirees": 10, "vendues": 2, "wb_ventes": 50.0, "wb_achats": 10.0,
             "gain_net": 40.0, "solde": 100.0, "patrimoine": 500.0,
             "jours": 1.0, "premier_ts": None, "dernier_ts": None,
             "n_ventes_flux": 2, "n_achats_flux": 1, "wb_ventes_log": 50.0}
        stats_ever.snapshot(self.db, "2026-12-07", s)
        stats_ever.snapshot(self.db, "2026-12-07", s)   # meme jour : ecrase, pas duplique
        stats_ever.snapshot(self.db, "2026-12-06", s)
        h = stats_ever.historique(self.db)
        self.assertEqual(len(h), 2, "un snapshot par jour, pas plus")
        self.assertEqual(h[0][0], "2026-12-07")

    def test_gain_net_est_ventes_moins_achats(self):
        s = {"wb_ventes": 1283.0, "wb_achats": 36.0}
        self.assertEqual(round(s["wb_ventes"] - s["wb_achats"], 1), 1247.0,
                         "gain net = wb gagnes - wb depenses")


# --------------------------------------------------------------------------
# 13. Backoff 429 et ecriture solde resistent a la contention db
#     Regression 08/12 : le 429 de 06:54 n'a jamais pu ecrire rate_backoff
#     ('database is locked' -> backoff_erreur, pause globale jamais posee)
#     et le panneau perdait des ecritures de solde en state_erreur.
# --------------------------------------------------------------------------

class TestBackoffContentionDb(unittest.TestCase):
    def setUp(self):
        self.db = wiki_api.connect_db()
        self.addCleanup(self.db.close)
        wiki_api._backoff_conn().close()   # cree rate_backoff (connect_db ne la cree pas)
        self.db.execute("DELETE FROM rate_backoff")   # etat neutre : les tests
        self.db.commit()                              # 429 d'api_get l'ont nourrie

    def test_backoff_declenche_ecrit_puis_met_a_jour_sans_doublon(self):
        wait1 = wiki_api.backoff_declenche(1.0)
        wait2 = wiki_api.backoff_declenche(2.0)
        self.assertGreater(wait1, 0.0)
        self.assertGreater(wait2, 0.0)
        rows = self.db.execute("SELECT id, pause_until, count "
                               "FROM rate_backoff WHERE id=1").fetchall()
        self.assertEqual(len(rows), 1, "upsert : jamais de doublon sur id=1")
        self.assertEqual(rows[0][2], 2, "2e appel : la ligne est mise a jour, pas dupliquee")
        self.assertGreater(rows[0][1], 0.0, "pause_until pose")

    def test_ecrire_solde_survit_verrou_simule(self):
        db_reel = self.db
        etat = {"verrous": 0}

        class DbVerrouillee:
            "Proxy connexion : la 1re ecriture solde_reel leve 'database is locked'."

            def execute(self, sql, params=()):
                if "solde_reel" in sql and etat["verrous"] == 0:
                    etat["verrous"] += 1
                    raise sqlite3.OperationalError("database is locked")
                return db_reel.execute(sql, params)

            def commit(self):
                return db_reel.commit()

        wiki_api.ecrire_solde(DbVerrouillee(), 4321.0)
        self.assertEqual(etat["verrous"], 1, "une seule erreur simulee : le retry a suffit")
        row = db_reel.execute("SELECT val, ts FROM solde_reel WHERE id=1").fetchone()
        self.assertIsNotNone(row, "ecriture passee grace au retry sur locked")
        self.assertEqual(row[0], 4321.0)


# --------------------------------------------------------------------------
# 14. Contention db : market_scan/ending_scan ne tiennent pas le verrou
#     d'ecriture entre deux pages API. Regression 08/12 soir : les upserts
#     d'une page restaient dans une transaction ouverte pendant l'api_get +
#     sleep de la page suivante ; pendant les scans lents du 08/12 (~2 min,
#     21:04/21:14/21:35), le verrou tenait > 15 s et TOUS les autres
#     ecrivains echouaient malgre busy_timeout=15000 : maj_auction_live
#     (ventes_auto, auction_live_erreur x9), do_validate + ecrire_solde
#     (panneau, post_erreur x18 + state_erreur).
# --------------------------------------------------------------------------

class TestScanVerrouInterPages(unittest.TestCase):
    def setUp(self):
        self.db = wiki_api.connect_db()
        analyse_marche.ensure_tables(self.db)   # colonnes pageviews/q_score
        quiet_logs(analyse_marche)
        self.addCleanup(self.db.close)

    def _constat_scan_2_pages(self, scan):
        """Fait tourner un scan sur 2 pages simulees et observe, AU MOMENT de
        l'appel reseau de la page 2 : l'etat transactionnel du scan, et ce que
        vit un ecrivain concurrent (style panneau/ventes_auto) sur la base."""
        pages = [
            {"auctions": [{"id": "scan-p1-a", "status": "active"},
                          {"id": "scan-p1-b", "status": "active"}],
             "hasMore": True},
            {"auctions": [{"id": "scan-p2-a", "status": "active"}],
             "hasMore": False},
        ]
        constat = {}

        def fake_api_get(session, path, params=None):
            page = (params or {}).get("page", 1)
            if page >= 2:
                constat["txn_ouverte_page2"] = self.db.in_transaction
                autre = sqlite3.connect(wiki_api.DB_FILE, timeout=0.2)
                try:
                    autre.execute("PRAGMA busy_timeout=200")
                    autre.execute("INSERT OR REPLACE INTO auctions_seen(auction_id) "
                                  "VALUES('sonde-concurrente')")
                    autre.commit()
                    constat["ecrivain_concurrent_passe"] = True
                except sqlite3.OperationalError as e:
                    constat["ecrivain_concurrent_passe"] = False
                    constat["erreur_concurrente"] = str(e)
                finally:
                    autre.close()
            return pages[min(page, len(pages)) - 1]

        old = analyse_marche.api_get
        analyse_marche.api_get = fake_api_get
        try:
            scan(self.db, None)
        finally:
            analyse_marche.api_get = old
        return constat

    def test_market_scan_ne_tient_pas_le_verrou_entre_deux_pages(self):
        constat = self._constat_scan_2_pages(analyse_marche.market_scan)
        self.assertFalse(constat.get("txn_ouverte_page2", True),
                         "transaction d'ecriture encore ouverte a l'appel reseau de "
                         "la page 2 : le verrou tient pendant tout le scan ; "
                         "constat=" + str(constat))
        self.assertTrue(constat.get("ecrivain_concurrent_passe", False),
                        "un ecrivain concurrent (busy_timeout 200 ms) doit pouvoir "
                        "ecrire entre deux pages du scan ; constat=" + str(constat))

    def test_ending_scan_ne_tient_pas_le_verrou_entre_deux_pages(self):
        constat = self._constat_scan_2_pages(analyse_marche.ending_scan)
        self.assertFalse(constat.get("txn_ouverte_page2", True),
                         "transaction d'ecriture encore ouverte a l'appel reseau de "
                         "la page 2 ; constat=" + str(constat))
        self.assertTrue(constat.get("ecrivain_concurrent_passe", False),
                        "un ecrivain concurrent (busy_timeout 200 ms) doit pouvoir "
                        "ecrire entre deux pages du scan ; constat=" + str(constat))


# --------------------------------------------------------------------------
# 15. BILAN de verifie_site : toute alerte listee au BILAN doit avoir un
#     conseil. Regression 08/12 soir : l'alerte "watchdog" (verif_chaines,
#     >= 3 watchdog_kill/24 h) n'avait pas de cle dans CONSEILS -> le BILAN
#     affichait "  - watchdog : " vide, aucun conseil pour l'utilisateur.
# --------------------------------------------------------------------------

class TestBilanConseils(unittest.TestCase):
    def test_bilan_watchdog_affiche_un_conseil_non_vide(self):
        from contextlib import redirect_stdout
        import io
        buf = io.StringIO()
        with redirect_stdout(buf):
            verifie_site.affiche_rapport(["watchdog"], {}, court=True)
        lignes = [l for l in buf.getvalue().splitlines() if l.strip().startswith("- watchdog")]
        self.assertEqual(len(lignes), 1, "l'alerte watchdog doit figurer au BILAN")
        conseil = lignes[0].split(" : ", 1)[1].strip()
        self.assertTrue(conseil,
                        "le conseil 'watchdog' est vide : cle absente de CONSEILS")

    def test_chaque_alerte_bilan_a_un_conseil(self):
        import inspect
        import re
        src = inspect.getsource(verifie_site)
        alertes = set(re.findall(r'problemes\.append\("([a-z_0-9]+)"\)', src))
        self.assertTrue(alertes, "au moins une alerte litteraire attendue dans le source")
        for alerte in sorted(alertes):
            self.assertTrue(verifie_site.CONSEILS.get(alerte),
                            "alerte '%s' sans conseil dans CONSEILS" % alerte)


# --------------------------------------------------------------------------
# 16. verifie_site — CARACTERISATION des majeurs de l'audit (chantier M1-M4).
#     Méthode (Michael Feathers) : chaque test pince le comportement ACTUEL
#     (quirk inclus, note « quirk actuel ») AVANT toute modification. Après
#     correction, un quirk qui casse = décision explicite documentée dans le
#     verdict du correcteur, jamais un test affaibli en silence.
#     Aucun réseau : FakeResp seulement ; aucun .env lu ni affiché.
# --------------------------------------------------------------------------

class TestVerifieSiteCaracterisation(unittest.TestCase):

    def _session(self, resp):
        # session factice : session.get(...) -> resp, sans réseau
        return type("FakeS", (), {"get": staticmethod(lambda *a, **k: resp)})()

    def _capture_log(self):
        # capture les evenements w.log sans toucher log.jsonl ; retourne
        # (liste des events, ancien log a restaurer)
        import io as _io
        from contextlib import redirect_stdout as _rs
        events = []
        old = verifie_site.w.log
        verifie_site.w.log = lambda *a, **k: events.append(a[0] if a else "")
        return events, old, _io, _rs

    def test_repro1_401_get_simple_note_auth_ko_pour_recharge_env(self):
        """CONFRONTATION (majeur 1) : ce test pinçait le quirk « le 401 vu par
        get_simple ne pose pas _AUTH_KO_TS » (vert avant fix). Décision
        09/12 : changement VOLONTAIRE — verifie_site n'utilise pas
        wiki_api.api_get (seul poseur du ts, wiki_api.py:498), donc
        auth_ko_recent() restait faux pour toujours et le recharge_env() de
        boucle() était du code mort (.env jamais rechargé, 401 en boucle).
        Nouvel oracle : après un 401, get_simple pose le ts, comme api_get."""
        events, old, io_, rs_ = self._capture_log()
        # isolation d'etat global : _AUTH_KO_TS est partage avec toute la
        # suite (test_erreur_reseau_et_401... pose un 401 < 120 s avant ce
        # test). Protocole : figer a 0.0 -> appeler get_simple -> MESURER
        # l'etat laissé -> restaurer (l'assertion porte sur la mesure, jamais
        # sur l'etat apres restauration).
        _ts = verifie_site.w._AUTH_KO_TS[0]
        verifie_site.w._AUTH_KO_TS[0] = 0.0
        try:
            with rs_(io_.StringIO()):
                verifie_site.get_simple(self._session(FakeResp(status=401)),
                                        "/api/wikibidous")
            ts_apres = verifie_site.w._AUTH_KO_TS[0]
        finally:
            verifie_site.w.log = old
            verifie_site.w._AUTH_KO_TS[0] = _ts
        self.assertGreater(ts_apres, 0.0,
                           "le 401 vu par get_simple doit poser _AUTH_KO_TS (comme api_get)")
        # et un 200 ne doit PAS poser le ts (seul le 401 marque la session ko)
        verifie_site.w._AUTH_KO_TS[0] = 0.0
        try:
            with rs_(io_.StringIO()):
                verifie_site.get_simple(self._session(FakeResp(status=200)),
                                        "/api/wikibidous")
            ts_apres = verifie_site.w._AUTH_KO_TS[0]
        finally:
            verifie_site.w.log = old
            verifie_site.w._AUTH_KO_TS[0] = _ts
        self.assertEqual(ts_apres, 0.0, "un 200 ne doit pas marquer la session comme ko")

    def test_repro2_symbole_unicode_passe_en_sortie_captee_cp1252(self):
        """CONFRONTATION (majeur 2) : ce test pinçait le crash
        UnicodeEncodeError d'un ✓ en sortie cp1252 capturée (vert avant fix).
        Décision 09/12 : changement VOLONTAIRE — _sortie_utf8() reconfigure
        stdout/stderr en UTF-8 (errors=replace) au chargement du module : le
        script doit survivre a une sortie captee (pipe/.bat) et finir avec un
        code retour diagnostic."""
        import io as _io
        import subprocess
        probe = os.path.join(_TMP, "_probe_cp1252.py")
        with open(probe, "w", encoding="utf-8") as f:
            f.write("# -*- coding: utf-8 -*-\n"
                    "import io, sys\n"
                    "sys.stdout = io.TextIOWrapper(sys.stdout.buffer, "
                    "encoding='cp1252', errors='strict')\n"
                    "sys.path.insert(0, %r)\n"
                    "import verifie_site\n"
                    "verifie_site.verdict('\\u2713', 'probe sortie captee')\n"
                    "print('PROBE_OK')\n" % REPO)
        env = {k: v for k, v in os.environ.items()
               if k not in ("PYTHONIOENCODING", "PYTHONUTF8",
                            "PYTHONLEGACYWINDOWSSTDIO")}
        p = subprocess.run([sys.executable, probe], capture_output=True,
                           env=env, cwd=_TMP, timeout=60)
        self.assertEqual(p.returncode, 0,
                         "probe cp1252 doit finir code 0 : " + p.stderr.decode("utf-8", "replace")[:200])
        self.assertIn("PROBE_OK", p.stdout.decode("utf-8", "replace"))
        self.assertIn("\u2713", p.stdout.decode("utf-8", "replace"),
                      "le symbole doit sortir (UTF-8), pas etre avale")

    def test_quirk3_age_heures_depend_du_cwd(self):
        """Quirk pincé puis CONSERVÉ (décision 09/12) : _age_heures reste une
        primitive relative au chemin RECÇU — l'ancrage CWD-independent est
        fait par les appelants via _chemin() (voir
        test_repro3_chemins_ancres_independants_du_cwd)."""
        import io as _io
        from contextlib import redirect_stdout as _rs
        sonde = os.path.join(_TMP, "verifie_probe_cwd.tmp")
        open(sonde, "w").close()
        try:
            # lecture relative au CWD courant (_TMP) : trouvée
            age = verifie_site._age_heures("verifie_probe_cwd.tmp")
            # preuve de dépendance : un autre CWD ne voit plus la sonde
            os.chdir(REPO)
            try:
                age_autre_cwd = verifie_site._age_heures("verifie_probe_cwd.tmp")
            finally:
                os.chdir(_TMP)
        finally:
            os.remove(sonde)
        self.assertIsNotNone(age, "lecture relative au chemin recu (primitive)")
        self.assertIsNone(age_autre_cwd,
                          "primitive : le meme nom n'est pas vu depuis un autre CWD")

    def test_repro3_chemins_ancres_independants_du_cwd(self):
        """Exigence (majeur 3) : tous les fichiers locaux (bot.db, log.jsonl,
        dashboard_data.js, blacklist.txt, logs de chaines, .bat) sont ancrés à
        RACINE (dossier du script, comme wiki_api.BASE_DIR/AUD-23) via
        _chemin()/ _db_ro() — plus aucune dépendance au CWD. Avant fix : pas
        de RACINE/_chemin du tout (AttributeError) et des chemins nus."""
        import io as _io
        from contextlib import redirect_stdout as _rs
        sonde = "verifie_probe_ancrage.tmp"
        open(os.path.join(_TMP, sonde), "w").close()
        _racine = verifie_site.RACINE          # isolation : restaurer l'ancre
        try:
            os.chdir(REPO)                      # CWD ≠ racine des données testées
            try:
                verifie_site.RACINE = _TMP      # surcharge test du point d'ancrage
                age = verifie_site._age_heures(verifie_site._chemin(sonde))
                # l'URI sqlite doit pointer RACINE avec des / (URI sqlite)
                uri = verifie_site._db_ro()
            finally:
                os.chdir(_TMP)
        finally:
            verifie_site.RACINE = _racine
            os.remove(os.path.join(_TMP, sonde))
        self.assertIsNotNone(age, "_chemin doit ancrer à RACINE, pas au CWD")
        self.assertTrue(uri.startswith("file:" + _TMP.replace(os.sep, "/")),
                        "l'URI bot.db doit etre ancrée à RACINE : " + uri)
        self.assertIn("?mode=ro", uri, "l'URI doit rester lecture seule")
        # et les .bat essentiels doivent etre cherchés à RACINE (où ils sont)
        import inspect
        src = inspect.getsource(verifie_site.verif_chaines)
        self.assertIn("_chemin(b)", src, "les .bat essentiels doivent passer par _chemin")

    def test_repro4_429_accueil_est_logge_rate_limit(self):
        """CONFRONTATION (majeur 4) : ce test pinçait le quirk « un 429 sur
        l'accueil retourne 'site' sans AUCUN w.log » (vert avant fix).
        Décision 09/12 : changement VOLONTAIRE — l'accueil logge
        rate_limited (comme verif_session et verif_endpoint) et retourne
        'rate_limit' ; les autres statuts anormaux loggent http_unexpected.
        Sans ca, log.jsonl n'enregistre rien et le panneau ne traduit jamais
        l'evenement pour l'accueil."""
        events, old, io_, rs_ = self._capture_log()
        try:
            with rs_(io_.StringIO()):
                p, ms = verifie_site.verif_site_joignable(
                    self._session(FakeResp(status=429, headers={})))
        finally:
            verifie_site.w.log = old
        self.assertEqual(p, "rate_limit", "429 accueil doit classer rate_limit")
        self.assertIn("rate_limited", events,
                      "429 accueil doit etre logge rate_limited ( Retry-After audible par le panneau)")
        # statut anormal non-429 : loggé http_unexpected, classé site
        events2, old2, io_, rs_ = self._capture_log()
        try:
            with rs_(io_.StringIO()):
                p2, _ = verifie_site.verif_site_joignable(
                    self._session(FakeResp(status=500, headers={})))
        finally:
            verifie_site.w.log = old2
        self.assertEqual(p2, "site")
        self.assertIn("http_unexpected", events2,
                      "statut anormal de l'accueil doit etre loggé http_unexpected")

    def test_repro5_boucle_demarre_le_watchdog_avant_la_boucle(self):
        """CONFRONTATION (majeur 5) : ce test pinçait le quirk « boucle() ne
        démarre jamais start_watchdog » (vert avant fix). Décision 09/12 :
        changement VOLONTAIRE — boucle() démarre le watchdog anti-blocage
        après le verrou OS, calibré ~3x la période (plancher 30 min, doc
        wiki_api.start_watchdog), comme tous les robots."""
        import io as _io
        from contextlib import redirect_stdout as _rs
        stop = os.path.join(_TMP, "stop.txt")   # check_stop() vrai : 0 iteration
        open(stop, "w").close()
        appels = []
        _iu, _sw = verifie_site.w.instance_unique, verifie_site.w.start_watchdog
        verifie_site.w.instance_unique = lambda nom: object()
        verifie_site.w.start_watchdog = lambda *a, **k: appels.append(a)
        try:
            with _rs(_io.StringIO()):
                verifie_site.boucle(10)
        finally:
            verifie_site.w.instance_unique = _iu
            verifie_site.w.start_watchdog = _sw
            os.remove(stop)
        self.assertEqual(len(appels), 1,
                         "boucle() doit demarrer le watchdog une fois, avant la boucle")
        self.assertGreaterEqual(appels[0][0], 30,
                                "seuil watchdog >= 30 min (tour complet pire cas ~4 min)")

    def test_repro6_seuil_refresh_cookie_aligne_sur_45min(self):
        """CONFRONTATION (majeur 6) : ce test pinçait le seuil 7.0 h (vert
        avant fix), hérité de l'époque « chaîne toutes les 6 h ». Décision
        09/12 : changement VOLONTAIRE — demarre_tout.py:22 :
        REFRESH_COOKIE_EVERY = 45*60 s (mesure du 07/12, tokens 40-60 min).
        Nouvel oracle : seuil bloquant entre 1 h (1 cycle) et 2 h (au-delà,
        le token est déjà mort ~5 cycles avant l'alerte)."""
        seuils = [(f, h, bloq) for f, h, bloq in verifie_site.LOGS_CHAINES
                  if f == "refresh_cookie_chaine.log"]
        self.assertEqual(len(seuils), 1)
        _f, seuil, bloq = seuils[0]
        self.assertTrue(bloq, "refresh_cookie muet doit rester bloquant (code retour 1)")
        self.assertGreaterEqual(seuil, 1.0, "au moins 1 cycle complet (45 min) avant alerte")
        self.assertLessEqual(seuil, 2.0,
                             "au-dela de 2 cycles (~90 min) le token est mort : seuil max 2 h")


if __name__ == "__main__":
    print("Repertoire de test :", _TMP)
    unittest.main(verbosity=2)
