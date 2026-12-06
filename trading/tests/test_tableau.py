#!/usr/bin/env python3
"""Sprints 12-13 : serveur du tableau de bord (HTTP, sécurité, données égales à bilan.py, arrêt d'urgence).
Le serveur tourne dans le processus de test, sur un port libre, avec des données et des actions d'arrêt
SIMULÉES : aucun conteneur n'est arrêté, aucun cours n'est lu.
Usage : python3 -I trading/tests/test_tableau.py
"""
import http.client
import json
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commun import TRADING  # noqa: E402

sys.path.insert(0, str(TRADING / "tableau"))
import bilan  # noqa: E402
import serveur  # noqa: E402

SECRETS = re.compile(r"sk-[A-Za-z0-9_-]{16,}|AKIA[0-9A-Z]{16}|PRIVATE KEY|\"(key|secret|password)\"\s*:\s*\"[^\"]+\"")


def bots_simules():
    return [{"nom": "freqtrade-fictif", "titre": "Bot de test", "strategie": "TendanceRsi",
             "conteneur": "freqtrade-fictif", "docker": {"etat": "running", "statut": "Up"}, "dry_run": True,
             "capital": 1000, "mise": 100, "positions_max": 5, "depuis": "2026-10-25T09:56+00:00", "jours": 1.0,
             "bot_pct": 0.0, "panier_pct": -0.1, "btc_pct": -0.2, "realise": 0.0, "latent": 0.0, "fermes": 0,
             "gagnants": 0, "ouverts": [], "derniers": []}]


class Serveur(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="tableau-test-"))
        cls.debats = cls.tmp / "debats"
        cls.debats.mkdir()
        cls.arrets = []
        cls.etat = serveur.Etat(arret_fichier=cls.tmp / "arret.json", debats=cls.debats,
                                arreter_conteneurs=lambda: cls.arrets.append(1) or {"code": 0, "commande": "simulée"},
                                source_bots=bots_simules)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            cls.port = s.getsockname()[1]
        cls.httpd = serveur.creer_serveur(cls.port, cls.etat)
        serveur.Gestionnaire.log_message = lambda *a: None
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def req(self, methode, chemin, corps=None, entetes=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"Host": f"127.0.0.1:{self.port}", **(entetes or {})}
        c.request(methode, chemin, body=corps, headers=h)
        r = c.getresponse()
        donnees = r.read()
        c.close()
        return r.status, dict(r.getheaders()), donnees

    def test_ecoute_locale_seulement(self):
        self.assertEqual(self.httpd.server_address[0], "127.0.0.1")
        try:
            ip_lan = socket.gethostbyname(socket.gethostname())
        except OSError:
            ip_lan = None
        if ip_lan and not ip_lan.startswith("127."):
            with self.assertRaises(OSError):
                socket.create_connection((ip_lan, self.port), timeout=2).close()

    def test_pages_et_api_en_200(self):
        for chemin in ("/", "/debats", "/debat", "/style.css", "/app.js", "/api/sante", "/api/etat",
                       "/api/bots", "/api/debats"):
            code, _, _ = self.req("GET", chemin)
            self.assertEqual(code, 200, chemin)

    def test_host_non_local_403(self):
        for hote in ("evil.example", "192.168.1.10:8765", "127.0.0.1.evil.example"):
            code, _, _ = self.req("GET", "/", entetes={"Host": hote})
            self.assertEqual(code, 403, hote)

    def test_methodes_non_get_405(self):
        for m in ("PUT", "DELETE", "PATCH"):
            self.assertEqual(self.req(m, "/")[0], 405, m)
        for chemin in ("/", "/api/bots", "/api/etat", "/api/verrou", "/api/reel", "/api/lancer"):
            self.assertEqual(self.req("POST", chemin)[0], 405, chemin)

    def test_aucune_route_pour_ouvrir_le_verrou(self):
        for chemin in ("/api/verrou/ouvrir", "/api/reel", "/api/lancer", "/reel", "/api/arret/lever"):
            self.assertIn(self.req("GET", chemin)[0], (404, 405), chemin)
            self.assertIn(self.req("POST", chemin)[0], (403, 404, 405), chemin)
        source = (TRADING / "tableau" / "serveur.py").read_text(encoding="utf-8")
        self.assertNotIn("lever(", source)
        self.assertNotIn("lancer_reel", source)
        self.assertNotIn("docker start", source)

    def test_pas_de_traversee_de_dossier(self):
        for chemin in ("/../serveur.py", "/%2e%2e/serveur.py", "/../../bots.py"):
            self.assertEqual(self.req("GET", chemin)[0], 404, chemin)

    def test_entetes_de_securite(self):
        _, h, _ = self.req("GET", "/")
        self.assertIn("default-src 'none'", h["Content-Security-Policy"])
        self.assertNotIn("http", h["Content-Security-Policy"])
        self.assertEqual(h["X-Frame-Options"], "DENY")

    def test_aucun_secret_dans_les_reponses(self):
        for chemin in ("/", "/app.js", "/api/etat", "/api/bots", "/api/debats"):
            corps = self.req("GET", chemin)[2].decode()
            self.assertIsNone(SECRETS.search(corps), chemin)

    def test_etat_du_verrou_ferme(self):
        e = json.loads(self.req("GET", "/api/etat")[2])
        self.assertFalse(e["verrou"]["ouvert"])
        self.assertTrue(e["verrou"]["motifs"])

    def test_arret_sans_jeton_403(self):
        code, _, _ = self.req("POST", "/api/arret", json.dumps({"confirmation": "ARRÊTER"}),
                              {"Content-Type": "application/json"})
        self.assertEqual(code, 403)
        self.assertFalse((self.tmp / "arret.json").exists())

    def test_arret_origine_externe_403(self):
        code, _, _ = self.req("POST", "/api/arret", json.dumps({"confirmation": "ARRÊTER"}),
                              {"X-Jeton": self.etat.jeton, "Origin": "https://evil.example"})
        self.assertEqual(code, 403)

    def test_arret_host_externe_403(self):
        code, _, _ = self.req("POST", "/api/arret", json.dumps({"confirmation": "ARRÊTER"}),
                              {"X-Jeton": self.etat.jeton, "Host": "evil.example"})
        self.assertEqual(code, 403)

    def test_arret_sans_confirmation_400(self):
        code, _, _ = self.req("POST", "/api/arret", "{}", {"X-Jeton": self.etat.jeton})
        self.assertEqual(code, 400)

    def test_z_arret_avec_jeton(self):  # « z » : en dernier, il pose l'arrêt (fichier de test)
        n = len(self.arrets)
        code, _, corps = self.req("POST", "/api/arret", json.dumps({"confirmation": "ARRÊTER"}),
                                  {"X-Jeton": self.etat.jeton, "Origin": f"http://127.0.0.1:{self.port}"})
        self.assertEqual(code, 200, corps)
        self.assertTrue(json.loads((self.tmp / "arret.json").read_text(encoding="utf-8"))["pose"])
        self.assertEqual(len(self.arrets), n + 1)
        e = json.loads(self.req("GET", "/api/etat")[2])
        self.assertTrue(e["arret"]["pose"])


class Debats(unittest.TestCase):
    def test_liste_et_detail_echappes(self):
        tmp = Path(tempfile.mkdtemp(prefix="tableau-debats-"))
        try:
            d = {"id": "debat-20261026-080500-aaaaaaaa", "date": "2026-10-26T08:05:00+00:00", "moteur": "factice",
                 "appels": 8, "plafond_appels": 12, "duree_s": 0, "cout_usd": 0, "bot": "agents",
                 "entrees": {"gros": "x" * 1000},
                 "messages": [{"role": "decideur", "contenu": {"action": "abstention", "paire": "BTC/USDT",
                                                               "mise_usdt": 0, "justification": "<script>alert(1)</script>"}}],
                 "proposition": {"action": "abstention", "paire": "BTC/USDT", "mise_usdt": 0},
                 "controle": {"statut": "abstention", "motifs": ["abstention : rien à appliquer"]}}
            (tmp / f"{d['id']}.json").write_text(json.dumps(d), encoding="utf-8")
            (tmp / f"{d['id']}.proposition.json").write_text("{}", encoding="utf-8")
            liste = serveur.liste_debats(tmp)
            self.assertEqual(len(liste), 1)
            detail = serveur.debat(tmp, d["id"])
            self.assertNotIn("entrees", detail)
            self.assertIsNone(serveur.debat(tmp, "../../etc/passwd"))
        finally:
            shutil.rmtree(tmp)

    def test_le_rendu_n_utilise_jamais_innerhtml(self):
        js = (TRADING / "tableau" / "statique" / "app.js").read_text(encoding="utf-8")
        for interdit in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
            self.assertNotIn(interdit, js)


class EgalABilan(unittest.TestCase):
    """Les chiffres servis par /api/bots viennent de bilan.calculer : même résultat pour chaque bot."""

    def test_memes_chiffres(self):
        cours_fixes = {p: 100.0 for p in ["BTC/USDT", "ETH/USDT", "SOL/USDT", "BNB/USDT", "XRP/USDT",
                                          "ADA/USDT", "LINK/USDT", "AVAX/USDT"]}
        ancien = bilan.cours_actuels
        bilan.cours_actuels = lambda paires: {p: cours_fixes[p] for p in paires}
        ancien_docker = serveur.conteneurs
        serveur.conteneurs = lambda: {}
        try:
            servis = {b["nom"]: b for b in serveur.bots_depuis_bilan()}
            maintenant = datetime.now(timezone.utc)
            for b in serveur.BOTS:
                c = bilan.calculer(b, maintenant)
                s = servis[b["nom"]]
                self.assertNotIn("erreur", s)
                self.assertAlmostEqual(s["bot_pct"], round(c["bot_pct"], 2))
                self.assertAlmostEqual(s["panier_pct"], round(c["panier_pct"], 2))
                self.assertEqual(s["fermes"], len(c["fermes"]))
                self.assertEqual(len(s["ouverts"]), len(c["ouverts"]))
        finally:
            bilan.cours_actuels = ancien
            serveur.conteneurs = ancien_docker


class Lancement(unittest.TestCase):
    def test_commande_unique_ecoute_en_local(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        p = subprocess.Popen([sys.executable, "-I", str(TRADING / "tableau" / "serveur.py"), "--port", str(port)],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            for _ in range(50):
                try:
                    socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
                    break
                except OSError:
                    import time
                    time.sleep(0.1)
            sortie = subprocess.run(["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN"], capture_output=True,
                                    text=True).stdout
            lignes = [x for x in sortie.splitlines()[1:] if x.strip()]
            self.assertTrue(lignes, sortie)
            for x in lignes:
                self.assertIn(f"127.0.0.1:{port}", x)
        finally:
            p.terminate()
            p.wait(timeout=10)


if __name__ == "__main__":
    unittest.main(verbosity=1)
