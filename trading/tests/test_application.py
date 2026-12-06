#!/usr/bin/env python3
"""Sprint 10 : canal unique d'application (appliquer.py → boîte → stratégie ApplicationAgents).
Sans Docker : la boîte et ses règles sont testées en Python pur ; le bout en bout dry-run réel
(1 trade dans la base du bot agents) est dans trading/tests/essai_application_dryrun.sh.
Usage : python3 -I trading/tests/test_application.py
"""
import ast
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commun import COURS, TRADING, BotJetable, maintenant, proposition  # noqa: E402

sys.path.insert(0, str(TRADING / "bots" / "agents" / "strategies"))
import appliquer  # noqa: E402
import arret_urgence  # noqa: E402
import boite_agents  # noqa: E402
import controle_propositions as cp  # noqa: E402


class Canal(unittest.TestCase):
    def setUp(self):
        self.bot = BotJetable()
        self.boite = self.bot.dossier / "boite"

    def tearDown(self):
        self.bot.nettoyer()

    def controler(self, p):
        return cp.decider(p, self.bot.regles_path, self.bot.journal, self.bot.arret, cours=COURS)

    def deposer(self, p):
        return appliquer.deposer(p, self.bot.journal, self.boite, self.bot.arret)

    def valides(self, **kw):
        return boite_agents.propositions_valides(self.boite, self.bot.journal, self.bot.arret, **kw)

    def test_meme_empreinte_que_le_controle(self):
        p = proposition()
        self.assertEqual(boite_agents.empreinte(p), cp.empreinte(p))

    def test_acceptee_deposee_et_valide(self):
        p = proposition()
        self.assertEqual(self.controler(p)["statut"], "acceptee")
        code, msg = self.deposer(p)
        self.assertEqual(code, 0, msg)
        valides, rejets = self.valides()
        self.assertEqual([x["id"] for x in valides], [p["id"]], rejets)

    def test_refusee_jamais_deposee(self):
        p = proposition(paire="DOGE/USDT")
        self.assertEqual(self.controler(p)["statut"], "refusee")
        code, _ = self.deposer(p)
        self.assertEqual(code, 1)
        self.assertFalse(self.boite.exists())

    def test_non_controlee_jamais_deposee(self):
        code, msg = self.deposer(proposition())
        self.assertEqual(code, 1)
        self.assertIn("aucune acceptation", msg)

    def test_modifiee_apres_acceptation(self):
        p = proposition()
        self.controler(p)
        code, _ = self.deposer({**p, "mise_usdt": 12})
        self.assertEqual(code, 1)
        # Déposée honnêtement puis modifiée dans la boîte : le bot la rejette.
        self.assertEqual(self.deposer(p)[0], 0)
        f = self.boite / f"{p['id']}.json"
        f.write_text(json.dumps({**p, "mise_usdt": 12}), encoding="utf-8")
        valides, rejets = self.valides()
        self.assertEqual(valides, [])
        self.assertTrue(any("même empreinte" in r for r in rejets))

    def test_glissee_dans_la_boite_sans_controle(self):
        self.boite.mkdir()
        p = proposition(id="intrus-0001-zzzz")
        (self.boite / "intrus.json").write_text(json.dumps(p), encoding="utf-8")
        valides, rejets = self.valides()
        self.assertEqual(valides, [])

    def test_journal_altere(self):
        p = proposition()
        self.controler(p)
        self.deposer(p)
        lignes = self.bot.journal.read_text(encoding="utf-8").splitlines()
        e = json.loads(lignes[0])
        e["mise_usdt"] = 12
        self.bot.journal.write_text(json.dumps(e) + "\n", encoding="utf-8")
        valides, rejets = self.valides()
        self.assertEqual(valides, [])
        self.assertIn("altéré", rejets[0])
        self.assertEqual(self.deposer(proposition(id="test-0002-bbbb"))[0], 1)

    def test_arret_pose(self):
        p = proposition()
        self.controler(p)
        self.deposer(p)
        arret_urgence.poser("test", fichier=self.bot.arret, journal=self.bot.dossier / "a.jsonl")
        valides, rejets = self.valides()
        self.assertEqual((valides, rejets), ([], ["arrêt d'urgence posé"]))
        self.assertEqual(self.deposer(proposition(id="test-0003-cccc"))[0], 5)

    def test_appliquee_une_seule_fois(self):
        p = proposition()
        self.controler(p)
        self.deposer(p)
        boite_agents.marquer_appliquee(self.boite, p, "test")
        self.assertEqual(self.valides()[0], [])
        self.assertEqual(self.deposer(p)[0], 1)

    def test_perimee_dans_la_boite(self):
        p = proposition()
        self.controler(p)
        self.deposer(p)
        valides, rejets = self.valides(maintenant=maintenant() + timedelta(minutes=31))
        self.assertEqual(valides, [])
        self.assertTrue(any("périmée" in r for r in rejets))

    def test_abstention_non_applicable(self):
        p = proposition(action="abstention", mise_usdt=0)
        self.assertEqual(self.controler(p)["statut"], "abstention")
        self.assertEqual(self.deposer(p)[0], 1)


class Statique(unittest.TestCase):
    def test_bot_agents_sans_cle_et_fictif(self):
        c = json.loads((TRADING / "bots" / "agents" / "user_data" / "config.json").read_text(encoding="utf-8"))
        self.assertIs(c["dry_run"], True)
        self.assertEqual(c["dry_run_wallet"], 50)
        self.assertEqual((c["exchange"]["key"], c["exchange"]["secret"]), ("", ""))
        self.assertNotIn("api_server", c)
        self.assertNotIn("force_entry_enable", c)

    def test_compose_monte_journal_et_arret_en_lecture_seule(self):
        compose = (TRADING / "bots" / "agents" / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertIn("../../sortie/agents:/freqtrade/user_data/journaux:ro", compose)
        self.assertIn("../../etat:/freqtrade/user_data/etat:ro", compose)
        self.assertNotIn("ports:", compose)
        self.assertNotIn("reel", compose)

    def test_strategie_n_a_aucun_signal_propre(self):
        arbre = ast.parse((TRADING / "bots" / "agents" / "strategies" / "ApplicationAgents.py")
                          .read_text(encoding="utf-8"))
        entree = next(n for n in ast.walk(arbre) if isinstance(n, ast.FunctionDef) and n.name == "populate_entry_trend")
        source = ast.unparse(entree)
        self.assertIn("self._pour(", source)
        self.assertNotIn("rsi", source.lower())

    def test_regles_pointent_le_bot_agents(self):
        regles = json.loads((TRADING / "regles_controle.json").read_text(encoding="utf-8"))
        b = regles["bots"]["agents"]
        self.assertEqual(b["config"], "bots/agents/user_data/config.json")
        self.assertTrue((TRADING / b["config"]).exists())

    def test_garde_fous_couvrent_les_3_bots(self):
        r = subprocess.run([sys.executable, "-I", str(TRADING / "garde_fous.py")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)
        for nom in ("[freqtrade-fictif]", "[cassure-regime]", "[agents]"):
            self.assertIn(nom, r.stdout)

    def test_garde_fous_refusent_une_copie_reelle(self):
        with tempfile.TemporaryDirectory() as d:
            c = json.loads((TRADING / "bots" / "agents" / "user_data" / "config.json").read_text(encoding="utf-8"))
            c["dry_run"] = False
            c["exchange"]["key"] = "CLE-FACTICE-TEST"
            cfg = Path(d) / "config.json"
            cfg.write_text(json.dumps(c), encoding="utf-8")
            shutil.copy(TRADING / "bots" / "agents" / "docker-compose.yml", d)
            r = subprocess.run([sys.executable, "-I", str(TRADING / "garde_fous.py"), "--config", str(cfg),
                                "--compose", str(Path(d) / "docker-compose.yml")], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)

    def test_aucune_planification_automatique(self):
        for f in [TRADING.parent / "scripts" / "hebdo.sh", TRADING.parent / "scripts" /
                  "com.bertrand.veille-repos-finance-ia.plist"]:
            texte = f.read_text(encoding="utf-8")
            self.assertNotIn("debat.py", texte)
            self.assertNotIn("appliquer.py", texte)


if __name__ == "__main__":
    unittest.main(verbosity=1)
