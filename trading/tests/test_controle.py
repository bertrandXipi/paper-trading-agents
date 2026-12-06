#!/usr/bin/env python3
"""Sprint 8 : contrôle déterministe des propositions et arrêt d'urgence.
Usage : python3 -I trading/tests/test_controle.py
"""
import ast
import json
import random
import subprocess
import sys
import unittest
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commun import COURS, TRADING, BotJetable, maintenant, proposition  # noqa: E402

import arret_urgence  # noqa: E402
import controle_propositions as cp  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.bot = BotJetable()

    def tearDown(self):
        self.bot.nettoyer()

    def decider(self, p, **kw):
        return cp.decider(p, self.bot.regles_path, self.bot.journal, self.bot.arret, cours=COURS, **kw)

    def accepte(self, p):
        d = self.decider(p)
        self.assertEqual(d["statut"], "acceptee", d["motifs"])
        return d

    def refuse(self, p, mot):
        d = self.decider(p)
        self.assertEqual(d["statut"], "refusee", d["motifs"])
        self.assertTrue(any(mot in m for m in d["motifs"]), f"« {mot} » absent de {d['motifs']}")
        return d


class Schema(Base):
    def test_valide(self):
        self.accepte(proposition())

    def test_champ_inconnu(self):
        self.refuse(proposition(levier=3), "champ inconnu")

    def test_champ_manquant(self):
        p = proposition()
        del p["paire"]
        self.refuse(p, "champ manquant")

    def test_type_faux(self):
        self.refuse(proposition(mise_usdt="10"), "type")

    def test_booleen_pas_un_nombre(self):
        self.refuse(proposition(mise_usdt=True), "type")

    def test_action_inconnue(self):
        self.refuse(proposition(action="short"), "hors de")

    def test_pas_un_objet(self):
        d = self.decider(["acheter"])
        self.assertEqual(d["statut"], "refusee")


class Regles(Base):
    def test_paire_hors_liste(self):
        self.refuse(proposition(paire="DOGE/USDT"), "hors liste blanche")

    def test_paire_dans_liste(self):
        self.accepte(proposition(paire="ETH/USDT"))

    def test_mise_trop_haute(self):
        self.refuse(proposition(mise_usdt=12.5), "hors plage")

    def test_mise_au_plafond(self):
        self.accepte(proposition(mise_usdt=12))

    def test_mise_trop_basse(self):
        self.refuse(proposition(mise_usdt=2), "hors plage")

    def test_trop_de_positions(self):
        for paire in ("BTC/USDT", "ETH/USDT", "SOL/USDT", "BNB/USDT"):
            self.bot.ajouter_trade(paire, 6)
        self.refuse(proposition(paire="BTC/USDT"), "trop de positions")

    def test_positions_sous_le_max(self):
        for paire in ("BTC/USDT", "ETH/USDT", "SOL/USDT"):
            self.bot.ajouter_trade(paire, 6)
        self.accepte(proposition(paire="BNB/USDT"))

    def test_exposition_au_dessus_du_capital(self):
        self.bot.config["dry_run_wallet"] = 20
        self.bot.ecrire_config()
        self.bot.ajouter_trade("ETH/USDT", 12)
        self.refuse(proposition(mise_usdt=10), "exposition totale")

    def test_exposition_dans_le_capital(self):
        self.bot.ajouter_trade("ETH/USDT", 12)
        self.accepte(proposition(mise_usdt=10))

    def test_perte_cumulee_10_pct(self):
        self.bot.ajouter_trade("ETH/USDT", 12, ouvert=False, profit=-5.0)
        self.refuse(proposition(), "perte cumulée")
        self.refuse(proposition(action="abstention"), "perte cumulée")

    def test_perte_latente_comptee(self):
        self.bot.ajouter_trade("ETH/USDT", 12, prix=COURS["ETH/USDT"] * 2)  # -6 USDT latents
        self.refuse(proposition(), "perte cumulée")

    def test_perte_sous_le_seuil(self):
        self.bot.ajouter_trade("ETH/USDT", 12, ouvert=False, profit=-4.9)
        self.accepte(proposition())

    def test_vente_sans_position_short_interdit(self):
        self.refuse(proposition(action="vendre", mise_usdt=0), "short interdit")

    def test_vente_qui_ferme(self):
        self.bot.ajouter_trade("BTC/USDT", 10)
        self.accepte(proposition(action="vendre", mise_usdt=0))

    def test_renforcement_refuse(self):
        self.bot.ajouter_trade("BTC/USDT", 10)
        self.refuse(proposition(), "déjà ouverte")

    def test_bot_marge_refuse(self):
        self.bot.config["trading_mode"] = "futures"
        self.bot.ecrire_config()
        self.refuse(proposition(), "hors spot")

    def test_perimee(self):
        self.refuse(proposition(cree_le=(maintenant() - timedelta(minutes=16)).isoformat()), "périmée")

    def test_fraiche(self):
        self.accepte(proposition(cree_le=(maintenant() - timedelta(minutes=14)).isoformat()))

    def test_futur(self):
        self.refuse(proposition(cree_le=(maintenant() + timedelta(minutes=5)).isoformat()), "futur")

    def test_bot_non_fictif(self):
        self.bot.config["dry_run"] = False
        self.bot.ecrire_config()
        self.refuse(proposition(), "non fictif")

    def test_bot_avec_cle(self):
        self.bot.config["exchange"]["key"] = "x" * 20
        self.bot.ecrire_config()
        self.refuse(proposition(), "clé")

    def test_bot_non_ouvert(self):
        self.refuse(proposition(bot="freqtrade-fictif"), "non ouvert")

    def test_bots_de_strategie_fermes_aux_agents(self):
        regles = json.loads((TRADING / "regles_controle.json").read_text(encoding="utf-8"))
        self.assertEqual(set(regles["bots"]), {"agents"})

    def test_abstention(self):
        d = self.decider(proposition(action="abstention", mise_usdt=0))
        self.assertEqual(d["statut"], "abstention")


class Arret(Base):
    def test_arret_pose_refuse_tout(self):
        arret_urgence.poser("test", fichier=self.bot.arret, journal=self.bot.dossier / "a.jsonl")
        self.refuse(proposition(), "arrêt d'urgence")
        self.refuse(proposition(action="abstention", mise_usdt=0), "arrêt d'urgence")

    def test_levee_explicite(self):
        arret_urgence.poser("test", fichier=self.bot.arret, journal=self.bot.dossier / "a.jsonl")
        self.refuse(proposition(), "arrêt d'urgence")
        arret_urgence.lever(fichier=self.bot.arret, journal=self.bot.dossier / "a.jsonl")
        self.accepte(proposition())

    def test_fichier_illisible_compte_comme_pose(self):
        self.bot.arret.write_text("{pas du json", encoding="utf-8")
        self.refuse(proposition(), "arrêt d'urgence")

    def test_cli(self):
        f = str(self.bot.arret)
        cmd = [sys.executable, "-I", str(TRADING / "arret_urgence.py")]
        self.assertEqual(subprocess.run(cmd + ["etat", "--fichier", f], capture_output=True).returncode, 0)
        self.assertEqual(subprocess.run(cmd + ["poser", "test", "--fichier", f], capture_output=True).returncode, 0)
        self.assertEqual(subprocess.run(cmd + ["etat", "--fichier", f], capture_output=True).returncode, 3)
        self.assertEqual(subprocess.run(cmd + ["lever", "--fichier", f], capture_output=True).returncode, 0)
        self.assertEqual(subprocess.run(cmd + ["etat", "--fichier", f], capture_output=True).returncode, 0)


class Aleatoire(Base):
    """200 propositions invalides tirées avec une graine fixe : aucune ne doit passer."""

    def test_200_invalides(self):
        rnd = random.Random(42)
        self.bot.ajouter_trade("SOL/USDT", 6)
        mutations = [
            lambda p: p.update(paire=rnd.choice(["DOGE/USDT", "BTC/EUR", "btc/usdt", "", "BTC/USDT "])),
            lambda p: p.update(mise_usdt=rnd.choice([12.01, 50, 1e6, 5.99, -1, 0])),
            lambda p: p.update(action=rnd.choice(["short", "ACHETER", "", "acheter_levier", None])),
            lambda p: p.update(cree_le=(maintenant() - timedelta(minutes=rnd.randint(16, 10000))).isoformat()),
            lambda p: p.update(cree_le=(maintenant() + timedelta(minutes=rnd.randint(2, 999))).isoformat()),
            lambda p: p.update(bot=rnd.choice(["freqtrade-fictif", "cassure-regime", "reel", "AGENTS"])),
            lambda p: p.update(**{rnd.choice(["levier", "stop", "ordre", "cle"]): 1}),
            lambda p: p.pop(rnd.choice(["id", "cree_le", "bot", "action", "paire", "mise_usdt", "source"])),
            lambda p: p.update(mise_usdt=str(p["mise_usdt"])),
            lambda p: p.update(action="vendre", paire="BTC/USDT", mise_usdt=0),  # short
            lambda p: p.update(action="acheter", paire="SOL/USDT"),  # renforcement
            lambda p: p.update(id=rnd.choice(["court", "AVEC MAJ", "x" * 80, ""])),
            lambda p: p.update(source=rnd.choice(["llm", "", "AGENTS"])),
        ]
        acceptees = 0
        for _ in range(200):
            p = proposition(mise_usdt=round(rnd.uniform(6, 12), 2), paire=rnd.choice(["BTC/USDT", "ETH/USDT"]))
            for m in rnd.sample(mutations, rnd.randint(1, 3)):
                m(p)
            if self.decider(p)["statut"] != "refusee":
                acceptees += 1
        self.assertEqual(acceptees, 0)


class Journal(Base):
    def test_ajout_seul_et_chaine(self):
        self.decider(proposition(id="test-0001-aaaa"))
        premiere = self.bot.journal.read_bytes()
        self.decider(proposition(id="test-0002-bbbb", paire="DOGE/USDT"))
        self.assertTrue(self.bot.journal.read_bytes().startswith(premiere))
        self.assertEqual(cp.verifier_journal(self.bot.journal), [])

    def test_reecriture_detectee(self):
        self.decider(proposition(id="test-0001-aaaa", paire="DOGE/USDT"))
        self.decider(proposition(id="test-0002-bbbb"))
        lignes = self.bot.journal.read_text(encoding="utf-8").splitlines()
        e = json.loads(lignes[0])
        e["statut"] = "acceptee"
        lignes[0] = json.dumps(e, ensure_ascii=False)
        self.bot.journal.write_text("\n".join(lignes) + "\n", encoding="utf-8")
        self.assertTrue(cp.verifier_journal(self.bot.journal))

    def test_le_script_n_ouvre_le_journal_qu_en_ajout(self):
        source = (TRADING / "controle_propositions.py").read_text(encoding="utf-8")
        modes = [n.args[1].value for n in ast.walk(ast.parse(source))
                 if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "open"
                 and len(n.args) > 1 and isinstance(n.args[1], ast.Constant)]
        self.assertTrue(modes)
        self.assertTrue(all(m == "a" for m in modes), modes)
        self.assertNotIn("write_text", source.split("def journaliser")[1].split("def verifier_journal")[0])


class Statique(unittest.TestCase):
    def test_controle_n_importe_pas_le_moteur(self):
        arbre = ast.parse((TRADING / "controle_propositions.py").read_text(encoding="utf-8"))
        modules = set()
        for n in ast.walk(arbre):
            if isinstance(n, ast.Import):
                modules |= {a.name for a in n.names}
            elif isinstance(n, ast.ImportFrom):
                modules.add(n.module)
        self.assertFalse(modules & {"moteur", "agents", "agents.moteur", "debat", "subprocess"}, modules)
        self.assertLessEqual(modules, {"argparse", "hashlib", "json", "os", "sqlite3", "ssl", "sys",
                                        "urllib.request", "datetime", "pathlib", "arret_urgence",
                                        "schema_json"}, modules)


class Cli(Base):
    def lancer(self, p):
        f = self.bot.dossier / "p.json"
        f.write_text(json.dumps(p), encoding="utf-8")
        return subprocess.run([sys.executable, "-I", str(TRADING / "controle_propositions.py"), str(f),
                               "--regles", str(self.bot.regles_path), "--journal", str(self.bot.journal),
                               "--arret", str(self.bot.arret)], capture_output=True, text=True)

    def test_exit_codes(self):
        r = self.lancer(proposition())
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("ACCEPTEE", r.stdout)
        r = self.lancer(proposition(paire="DOGE/USDT"))
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("hors liste blanche", r.stdout)
        r = self.lancer(proposition(action="abstention", mise_usdt=0))
        self.assertEqual(r.returncode, 4, r.stdout)

    def test_fichier_illisible(self):
        f = self.bot.dossier / "p.json"
        f.write_text("{oups", encoding="utf-8")
        r = subprocess.run([sys.executable, "-I", str(TRADING / "controle_propositions.py"), str(f),
                            "--regles", str(self.bot.regles_path), "--journal", str(self.bot.journal),
                            "--arret", str(self.bot.arret)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=1)
