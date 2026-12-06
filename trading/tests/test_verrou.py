#!/usr/bin/env python3
"""Sprint 11 : verrou du réel, config réelle, wrapper de secrets, lanceur.
Tous les cas « ouvert » se font sur des copies temporaires hors dépôt.
Usage : python3 -I trading/tests/test_verrou.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commun import TRADING  # noqa: E402

import verrou_reel as v  # noqa: E402

RACINE = TRADING.parent


class Copie(unittest.TestCase):
    """Copie minimale du dossier trading/ : reel/, sortie/walkforward.json, user_data/strategies/."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="verrou-test-"))
        self.assertFalse(self.tmp.resolve().is_relative_to(RACINE.resolve()))
        shutil.copytree(TRADING / "reel", self.tmp / "reel")
        (self.tmp / "sortie").mkdir()
        shutil.copy(TRADING / "sortie" / "walkforward.json", self.tmp / "sortie")
        shutil.copytree(TRADING / "user_data" / "strategies", self.tmp / "user_data" / "strategies")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def wf(self):
        return json.loads((self.tmp / "sortie" / "walkforward.json").read_text(encoding="utf-8"))

    def ecrire_wf(self, wf):
        (self.tmp / "sortie" / "walkforward.json").write_text(json.dumps(wf), encoding="utf-8")

    def rendre_gagnante(self, nom="CassureRegime"):
        """Walk-forward simulé où `nom` passe les 5 critères (résultats de fenêtres tous positifs)."""
        wf = self.wf()
        s = next(x for x in wf["strategies"] if x["strategie"] == nom)
        for f in s["par_fenetre"].values():
            f["resultat"] = abs(f["resultat"]) + 1
        s.update(resultat=50.0, calmar=1.0, proba_bootstrap=0.95, sans_top3=10.0, fenetres_positives=10)
        self.ecrire_wf(wf)

    def accord(self, nom="CassureRegime", **modifs):
        a = {"accord": True, "strategie": nom, "plafond_eur": 50,
             "empreinte_walkforward": v.sha(self.tmp / "sortie" / "walkforward.json"),
             "date": datetime.now(timezone.utc).isoformat(timespec="seconds"), "par": "Bertrand (test)"}
        a.update(modifs)
        (self.tmp / "reel" / "accord_bertrand.json").write_text(json.dumps(a), encoding="utf-8")

    def cocher(self):
        f = self.tmp / "reel" / "checklist_mise_en_ligne.json"
        c = json.loads(f.read_text(encoding="utf-8"))
        for p in c["points"].values():
            p.update(fait=True, preuve="test")
        f.write_text(json.dumps(c), encoding="utf-8")

    def tout_reunir(self):
        self.rendre_gagnante()
        self.accord()
        self.cocher()

    def ferme(self, mot):
        ouvert, motifs, _ = v.evaluer(self.tmp)
        self.assertFalse(ouvert)
        self.assertTrue(any(mot in m for m in motifs), f"« {mot} » absent de {motifs}")


class Verrou(Copie):
    def test_depot_actuel_verrouille(self):
        r = subprocess.run([sys.executable, "-I", str(TRADING / "verrou_reel.py")], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("VERROUILLÉ", r.stdout)
        self.assertIn("aucune stratégie ne remplit les 5 critères", r.stdout)
        self.assertIn("pas d'accord", r.stdout)

    def test_recalcul_conforme_au_rapport(self):
        """Le recalcul donne les mêmes verdicts que walkforward.json (aucune gagnante, mêmes critères)."""
        wf = self.wf()
        criteres = json.loads((self.tmp / "reel" / "criteres.json").read_text(encoding="utf-8"))
        retenues, detail = v.gagnantes(wf, criteres, {s["strategie"] for s in wf["strategies"]})
        self.assertEqual(retenues, [])
        for s in wf["strategies"]:
            for cle, val in s["criteres"].items():
                self.assertEqual(detail[s["strategie"]][cle], val, (s["strategie"], cle))

    def test_tout_reuni_ouvre(self):
        self.tout_reunir()
        ouvert, motifs, info = v.evaluer(self.tmp)
        self.assertTrue(ouvert, motifs)
        self.assertEqual(info["gagnantes"], ["CassureRegime"])

    def test_gagnante_sans_accord(self):
        self.rendre_gagnante()
        self.cocher()
        self.ferme("pas d'accord")

    def test_accord_sans_gagnante(self):
        self.accord()
        self.cocher()
        self.ferme("aucune stratégie")

    def test_booleens_du_fichier_ignores(self):
        wf = self.wf()
        for s in wf["strategies"]:
            s["gagnante"] = True
            s["criteres"] = {k: True for k in s["criteres"]}
        self.ecrire_wf(wf)
        self.accord()
        self.cocher()
        self.ferme("aucune stratégie")

    def test_criteres_modifies(self):
        self.tout_reunir()
        f = self.tmp / "reel" / "criteres.json"
        c = json.loads(f.read_text(encoding="utf-8"))
        c["criteres"]["3_au_moins_6_fenetres_positives"]["seuil"] = 4
        f.write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding="utf-8")
        self.ferme("critères modifiés")

    def test_walkforward_absent(self):
        self.tout_reunir()
        (self.tmp / "sortie" / "walkforward.json").unlink()
        self.ferme("absent ou corrompu")

    def test_walkforward_corrompu(self):
        self.tout_reunir()
        (self.tmp / "sortie" / "walkforward.json").write_text("{tronqué", encoding="utf-8")
        self.ferme("absent ou corrompu")

    def test_criteres_absents(self):
        (self.tmp / "reel" / "criteres.json").unlink()
        self.ferme("critères illisibles")

    def test_accord_corrompu(self):
        self.rendre_gagnante()
        self.cocher()
        (self.tmp / "reel" / "accord_bertrand.json").write_text("oui", encoding="utf-8")
        self.ferme("accord illisible")

    def test_accord_perime(self):
        self.rendre_gagnante()
        self.cocher()
        self.accord(date=(datetime.now(timezone.utc) - timedelta(days=8)).isoformat())
        self.ferme("plus de 7 jours")

    def test_accord_autre_walkforward(self):
        self.rendre_gagnante()
        self.accord()
        self.cocher()
        wf = self.wf()
        wf["genere"] = "autre"
        self.ecrire_wf(wf)
        self.ferme("autre walkforward")

    def test_accord_autre_strategie(self):
        self.rendre_gagnante()
        self.accord(nom="FiltreTendance")
        self.cocher()
        self.ferme("n'est pas gagnante")

    def test_checklist_incomplete(self):
        self.rendre_gagnante()
        self.accord()
        self.ferme("porte de mise en ligne")

    def test_trades_des_agents_ne_comptent_pas(self):
        """Une « stratégie » agents gagnante dans walkforward.json n'ouvre rien : elle n'est pas une stratégie connue."""
        wf = self.wf()
        faux = json.loads(json.dumps(wf["strategies"][0]))
        faux["strategie"] = "agents"
        for f in faux["par_fenetre"].values():
            f["resultat"] = 5
        faux.update(resultat=80.0, calmar=2.0, proba_bootstrap=0.99, sans_top3=30.0)
        wf["strategies"].append(faux)
        self.ecrire_wf(wf)
        self.accord(nom="agents")
        self.cocher()
        ouvert, motifs, info = v.evaluer(self.tmp)
        self.assertFalse(ouvert)
        self.assertNotIn("agents", info["gagnantes"])
        source = (TRADING / "verrou_reel.py").read_text(encoding="utf-8")
        for mot in ("controle.jsonl", "debats", "bots/agents", "tradesv3"):
            self.assertNotIn(mot, source)

    def test_config_reelle_avec_cle(self):
        self.tout_reunir()
        f = self.tmp / "reel" / "config_reel.json"
        c = json.loads(f.read_text(encoding="utf-8"))
        c["exchange"]["key"] = "CLE-FACTICE"
        f.write_text(json.dumps(c), encoding="utf-8")
        self.ferme("clé est écrite")

    def test_config_reelle_au_dessus_du_plafond(self):
        self.tout_reunir()
        f = self.tmp / "reel" / "config_reel.json"
        c = json.loads(f.read_text(encoding="utf-8"))
        c["available_capital"] = 500
        f.write_text(json.dumps(c), encoding="utf-8")
        self.ferme("capital disponible")


class ConfigReelle(unittest.TestCase):
    def test_conforme_et_montee_par_aucun_conteneur(self):
        c = json.loads((TRADING / "reel" / "config_reel.json").read_text(encoding="utf-8"))
        self.assertLessEqual(c["available_capital"], 50)
        self.assertLessEqual(c["stake_amount"] * c["max_open_trades"], 50)
        self.assertLessEqual(c["max_open_trades"], 4)
        self.assertEqual(c["trading_mode"], "spot")
        self.assertTrue(c["order_types"]["stoploss_on_exchange"])
        self.assertEqual((c["exchange"]["key"], c["exchange"]["secret"]), ("", ""))
        self.assertTrue(c["exchange"]["pair_whitelist"])
        for compose in TRADING.rglob("docker-compose*.yml"):
            self.assertNotIn("reel", compose.read_text(encoding="utf-8"), compose)

    def test_stop_global_10_pct_dans_les_regles(self):
        regles = json.loads((TRADING / "regles_controle.json").read_text(encoding="utf-8"))
        self.assertEqual(regles["perte_cumulee_max_pct"], 10)


class Lanceurs(Copie):
    def test_secrets_sans_gestionnaire(self):
        """Sans bws/op configurés : exit 10, message clair, commande jamais lancée, aucun .env lu."""
        temoin = self.tmp / "lance"
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.tmp)}
        (self.tmp / ".env").write_text("FREQTRADE__EXCHANGE__KEY=ne-doit-pas-etre-lu\n", encoding="utf-8")
        r = subprocess.run(["/bin/bash", str(TRADING / "reel" / "secrets.sh"), "/usr/bin/touch", str(temoin)],
                           env=env, cwd=self.tmp, capture_output=True, text=True)
        self.assertEqual(r.returncode, 10, r.stderr)
        self.assertIn("Aucun gestionnaire de secrets", r.stderr)
        self.assertFalse(temoin.exists())
        source = (TRADING / "reel" / "secrets.sh").read_text(encoding="utf-8")
        for interdit in ("source ", ". ./", "cat ", "credentials"):
            self.assertNotIn(interdit, source)
        self.assertNotIn(".env\"", source)

    def lancer(self, racine):
        trace = self.tmp / "docker.log"
        faux = self.tmp / "faux-docker"
        faux.write_text(f"#!/bin/sh\necho \"$@\" >> {trace}\n", encoding="utf-8")
        faux.chmod(0o755)
        env = {**os.environ, "VERROU_RACINE": str(racine), "DOCKER": str(faux), "PYTHON": sys.executable}
        r = subprocess.run(["/bin/bash", str(TRADING / "reel" / "lancer_reel.sh")], env=env,
                           capture_output=True, text=True)
        return r, trace

    def test_verrou_ferme_aucune_commande_docker(self):
        r, trace = self.lancer(TRADING)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("FERMÉ", r.stderr)
        self.assertFalse(trace.exists())

    def test_verrou_ouvert_sur_copie_passe_le_verrou(self):
        self.tout_reunir()
        r, trace = self.lancer(self.tmp)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertTrue(trace.exists())

    def test_seul_lanceur(self):
        """Seuls le verrou (qui la lit) et le lanceur (qui passe par le verrou) mentionnent la config réelle."""
        autorises = {"verrou_reel.py", "lancer_reel.sh", "invariants.py"}
        for f in TRADING.rglob("*"):
            if (f.is_file() and f.suffix in {".sh", ".py", ".yml", ".yaml"} and f.name not in autorises
                    and "tests" not in f.parts and "sauvegardes" not in f.parts):
                self.assertNotIn("config_reel", f.read_text(encoding="utf-8", errors="ignore"), f)
        lanceur = (TRADING / "reel" / "lancer_reel.sh").read_text(encoding="utf-8")
        self.assertLess(lanceur.index("verrou_reel.py"), lanceur.index('"$DOCKER"'))


if __name__ == "__main__":
    unittest.main(verbosity=1)
