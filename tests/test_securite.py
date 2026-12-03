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
import os
import sys
import tempfile
import threading
import time
import unittest

import requests

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_TMP = tempfile.mkdtemp(prefix="wikimaster_tests_")
os.chdir(_TMP)                      # bot.db / log.jsonl / stop.txt -> repertoire temporaire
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
import panneau                      # noqa: E402
import dashboard                     # noqa: E402

wiki_api.human_sleep = lambda *a, **k: None      # pas d'attente reelle dans les tests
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
        self.db.commit()
        self.old = (sniper.BID_OK, sniper.ALLOW_WRITES)
        sniper.BID_OK = False
        sniper.ALLOW_WRITES = False

    def tearDown(self):
        sniper.BID_OK, sniper.ALLOW_WRITES = self.old
        self.db.close()

    def test_opt_in_desactive_par_defaut(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "sniper_defaut", os.path.join(REPO, "sniper.py"))
        mod = importlib.util.module_from_spec(spec)
        old_env = dict(os.environ)
        os.environ.pop("SNIPER_BID_OK", None)
        try:
            spec.loader.exec_module(mod)
            self.assertFalse(mod.BID_OK, "sniper desactive par defaut meme si .env absent")
        finally:
            os.environ.clear()
            os.environ.update(old_env)

    def test_mise_max_reserve(self):
        self.assertEqual(sniper.mise_max(105), 5)      # plafond SNIPER_MAX_BID
        self.assertEqual(sniper.mise_max(100), 0)      # reserve intacte
        self.assertEqual(sniper.mise_max(90), 0)       # sous le portillon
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
        sniper.BID_OK = True
        sniper.ALLOW_WRITES = True
        sniper.solde_wb = lambda s: 200
        sniper.scan_finissantes = lambda s: self._cible()
        sniper.estimate_card = lambda *a, **k: {"estimate": 100, "confidence": 0.9}
        appels = []
        sniper.api_post = lambda s, p, payload=None: appels.append((p, payload)) or {"ok": True}
        sniper.api_get = lambda s, p, params=None: {"auction": {"status": "active"}}
        sniper.tick(self.db, None)
        self.assertEqual(len(appels), 1)
        self.assertEqual(appels[0][0], "/api/marketplace/auction1/bid")
        self.assertLessEqual(appels[0][1]["amount"], sniper.mise_max(200))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM sniper_seen").fetchone()[0], 1)
        sniper.tick(self.db, None)
        self.assertEqual(len(appels), 1, "pas de deuxieme mise sur la meme enchere")

    def test_stop_txt_bloque_la_mise(self):
        sniper.BID_OK = True
        sniper.ALLOW_WRITES = True
        sniper.solde_wb = lambda s: 200
        sniper.scan_finissantes = lambda s: self._cible()
        sniper.estimate_card = lambda *a, **k: {"estimate": 100, "confidence": 0.9}

        def interdit(*a, **k):
            raise AssertionError("POST envoye alors que stop.txt existe")
        sniper.api_post = interdit
        open(wiki_api.STOP_FILE, "w").close()
        try:
            sniper.tick(self.db, None)
        finally:
            os.remove(wiki_api.STOP_FILE)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM sniper_seen").fetchone()[0], 0)

    def test_enchere_stale_pas_de_mise(self):
        sniper.BID_OK = True
        sniper.ALLOW_WRITES = True
        sniper.solde_wb = lambda s: 200
        sniper.scan_finissantes = lambda s: self._cible()
        sniper.estimate_card = lambda *a, **k: {"estimate": 100, "confidence": 0.9}
        sniper.api_get = lambda s, p, params=None: {"auction": {"status": "settled"}}

        def interdit(*a, **k):
            raise AssertionError("POST envoye sur une enchere deja terminee")
        sniper.api_post = interdit
        sniper.tick(self.db, None)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM sniper_seen").fetchone()[0], 0)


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

    def test_trade_en_cours_pas_de_doublon(self):
        tresorie.TREASURY_AUTO = True
        tresorie.ALLOW_WRITES = True
        tresorie.trades_en_attente = lambda s: (1, True)
        tresorie.tick(None)
        self.assertEqual(self.envoye, [])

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

    def tearDown(self):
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
        self.db.execute("CREATE TABLE IF NOT EXISTS proposals("
                        "id TEXT PRIMARY KEY, card_id TEXT, titre TEXT, rarity TEXT,"
                        " is_shiny INTEGER DEFAULT 0, est REAL, prix REAL, prio INTEGER,"
                        " status TEXT, final_price REAL, sold_at TEXT, created_at TEXT)")
        self.db.execute("CREATE TABLE IF NOT EXISTS rarity_fails("
                        "rarity TEXT PRIMARY KEY, fails INTEGER)")
        self.db.execute("DELETE FROM listings")
        self.db.execute("DELETE FROM proposals")
        from datetime import datetime, timedelta, timezone
        vieux = (datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat()
        self.db.execute("INSERT INTO listings(auction_id, card_id, listed_at, base_price,"
                        " duration_min, status) VALUES('a1','c1',?,10,60,'active')", (vieux,))
        self.db.execute("INSERT INTO proposals(id, card_id, titre, rarity, status)"
                        " VALUES('p1','c1','Carte 1','R','listed')")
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
        res = panneau.action_robot("sniper", "robot_stop")
        self.assertNotIn("err", res)            # script existant, whitelist OK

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
        self.db.execute("CREATE TABLE IF NOT EXISTS proposals("
                        "id TEXT PRIMARY KEY, card_id TEXT, titre TEXT, rarity TEXT,"
                        " is_shiny INTEGER DEFAULT 0, est REAL, prix REAL, score REAL,"
                        " prio INTEGER, status TEXT, final_price REAL, sold_at TEXT,"
                        " base_price REAL, duration_min INTEGER, title TEXT, created_at TEXT)")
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
        captcha = {"event": "drain_stopped_human_check", "ts": "2026-01-01T10:00:00"}
        post = {"event": "post_done", "status": 200, "ts": "2026-01-01T10:05:00"}
        recupere = panneau._human_state([post, captcha])
        self.assertEqual(recupere, "10:00:00",
                         "un post_done generique ne doit pas faire disparaitre l'incident")
        ouvert = {"event": "pack_opened", "ts": "2026-01-01T10:05:00"}
        self.assertEqual(panneau._human_state([ouvert, captcha]), "",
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


if __name__ == "__main__":
    print("Repertoire de test :", _TMP)
    unittest.main(verbosity=2)
