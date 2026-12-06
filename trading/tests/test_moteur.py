#!/usr/bin/env python3
"""Sprint 7 : point d'appel unique vers le moteur LLM (trading/agents/moteur.py).
Tous ces tests tournent sans `claude` (moteur factice ou faux exécutable dans un PATH réduit).
Usage : python3 -I trading/tests/test_moteur.py
Le test réel (aller-retour avec `claude -p`) est à part : trading/tests/essai_moteur_reel.py.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commun import TRADING  # noqa: E402

import moteur as m  # noqa: E402

RACINE = TRADING.parent
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["avis"],
          "properties": {"avis": {"type": "string", "enum": ["haussier", "baissier", "neutre"]}}}


class Dossier(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="moteur-test-"))
        self.journal = self.tmp / "appels.jsonl"
        self.config = json.loads(m.CONFIG.read_text(encoding="utf-8"))

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def config_test(self, **modifs):
        c = {**self.config, **modifs}
        f = self.tmp / "config.json"
        f.write_text(json.dumps(c), encoding="utf-8")
        return f

    def factice(self, reponses):
        d = self.tmp / "factice"
        d.mkdir(exist_ok=True)
        for role, contenu in reponses.items():
            (d / f"{role}.json").write_text(contenu if isinstance(contenu, str) else json.dumps(contenu),
                                            encoding="utf-8")
        return m.Moteur(self.config_test(moteur="factice", factice={"dossier": str(d)}), self.journal)

    def faux_claude(self, script, **modifs):
        """Moteur « claude » dont l'exécutable est un faux script : seul le PATH change."""
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir(exist_ok=True)
        f = bin_dir / "claude"
        f.write_text("#!/bin/sh\n" + script, encoding="utf-8")
        f.chmod(0o755)
        mo = m.Moteur(self.config_test(moteur="claude", **modifs), self.journal)
        return mo, {"PATH": f"{bin_dir}:/usr/bin:/bin"}


class PointUnique(unittest.TestCase):
    def test_claude_p_dans_un_seul_fichier(self):
        suivis = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=RACINE,
                                capture_output=True, text=True).stdout.split()
        motif = re.compile(r"""["']claude["']\s*,\s*["']-p["']|\bclaude\s+-p\b""")
        exclus = {"progress.json"}
        trouves = []
        for f in suivis:
            p = RACINE / f
            if (f in exclus or "/tests/" in f or "/sortie/" in f or "/sauvegardes/" in f
                    or p.suffix not in {".py", ".sh", ".js", ".mjs", ".json", ".yml", ".html"}):
                continue
            if p.exists() and motif.search(p.read_text(encoding="utf-8", errors="ignore")):
                trouves.append(f)
        self.assertEqual(trouves, ["trading/agents/moteur.py"])

    def test_aucun_autre_module_ne_lance_de_processus_llm(self):
        for f in (TRADING / "agents").rglob("*.py"):
            if f.name == "moteur.py":
                continue
            self.assertNotIn("subprocess", f.read_text(encoding="utf-8"), f)


class Factice(Dossier):
    def test_reponse_valide(self):
        mo = self.factice({"analyste": {"avis": "neutre"}})
        self.assertEqual(mo.appeler("analyste", "consigne", {"marche": {"BTC": 1}}, SCHEMA), {"avis": "neutre"})
        e = json.loads(self.journal.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual((e["role"], e["moteur"], e["statut"]), ("analyste", "factice", "ok"))
        self.assertEqual(len(e["empreinte_prompt"]), 64)
        self.assertIn("duree_s", e)

    def test_bascule_par_configuration_seule(self):
        mo = self.factice({"analyste": {"avis": "neutre"}})
        self.assertEqual(mo.nom, "factice")
        defaut = json.loads(m.CONFIG.read_text(encoding="utf-8"))
        self.assertEqual(defaut["moteur"], "claude")

    def test_hors_schema(self):
        mo = self.factice({"analyste": {"avis": "tres haussier"}})
        with self.assertRaisesRegex(m.MoteurErreur, "hors schéma"):
            mo.appeler("analyste", "c", {"marche": {}}, SCHEMA)
        self.assertIn('"statut": "rejet"', self.journal.read_text(encoding="utf-8"))

    def test_champ_en_trop(self):
        mo = self.factice({"analyste": {"avis": "neutre", "ordre": "achète tout"}})
        with self.assertRaisesRegex(m.MoteurErreur, "hors schéma"):
            mo.appeler("analyste", "c", {"marche": {}}, SCHEMA)

    def test_non_json(self):
        mo = self.factice({"analyste": "pas du json"})
        with self.assertRaisesRegex(m.MoteurErreur, "non JSON"):
            mo.appeler("analyste", "c", {"marche": {}}, SCHEMA)

    def test_plafond_appels(self):
        mo = self.factice({"analyste": {"avis": "neutre"}})
        mo.config["max_appels_par_execution"] = 2
        mo.appeler("analyste", "c", {"marche": {}}, SCHEMA)
        mo.appeler("analyste", "c", {"marche": {}}, SCHEMA)
        with self.assertRaisesRegex(m.MoteurErreur, "plafond d'appels"):
            mo.appeler("analyste", "c", {"marche": {}}, SCHEMA)

    def test_plafond_duree(self):
        mo = self.factice({"analyste": {"avis": "neutre"}})
        mo.config["max_duree_execution_s"] = 0
        with self.assertRaisesRegex(m.MoteurErreur, "plafond de durée"):
            mo.appeler("analyste", "c", {"marche": {}}, SCHEMA)


class ListeBlanche(Dossier):
    def setUp(self):
        super().setUp()
        self.mo = self.factice({"analyste": {"avis": "neutre"}})

    def bloque(self, donnees, mot):
        with self.assertRaisesRegex(m.MoteurErreur, mot):
            self.mo.appeler("analyste", "c", donnees, SCHEMA)
        self.assertFalse(self.journal.exists() and '"statut": "ok"' in self.journal.read_text(encoding="utf-8"))

    def test_cle_hors_liste(self):
        self.bloque({"marche": {}, "env": {"HOME": "/x"}}, "hors liste blanche")

    def test_chaine_type_cle_api(self):
        self.bloque({"marche": {"note": "voici sk-" + "ant-api03-ABCDEFGHIJKLMNOPQRSTUV"}}, "clé/secret")

    def test_affectation_secret(self):
        self.bloque({"bots": {"note": "api_key = " + "8f7a6b5c4d3e2f1a"}}, "clé/secret")

    def test_cle_aws(self):
        self.bloque({"bots": ["AKIAABCDEFGHIJKLMNOP"]}, "clé/secret")

    def test_cle_privee(self):
        self.bloque({"bots": "-----BEGIN RSA PRIVATE KEY-----"}, "clé/secret")

    def test_jeton_long(self):
        self.bloque({"marche": "Zx81kLmN0pQrStUvWxYz12AbCdEfGhIjKlMnOpQrStUv"}, "clé/secret")

    def test_nom_de_champ_sensible(self):
        self.bloque({"bots": {"api_secret": ""}}, "clé sensible")

    def test_empreinte_sha256_acceptee(self):
        self.mo.appeler("analyste", "c", {"debat": {"empreinte": "a" * 64, "id": "debat-2026-10-26"}}, SCHEMA)


class FauxClaude(Dossier):
    def appeler(self, script, env_supp=None):
        mo, env = self.faux_claude(script)
        ancien = dict(os.environ)
        try:
            os.environ.clear()
            os.environ.update({**env, "HOME": ancien.get("HOME", "/tmp"), **(env_supp or {})})
            return mo, mo.appeler("analyste", "consigne", {"marche": {"BTC": 1}}, SCHEMA)
        finally:
            os.environ.clear()
            os.environ.update(ancien)

    def test_sortie_structuree(self):
        _, r = self.appeler("""cat >/dev/null; echo '{"is_error":false,"structured_output":{"avis":"haussier"},"total_cost_usd":0.01}'""")
        self.assertEqual(r, {"avis": "haussier"})

    def test_exit_non_nul(self):
        with self.assertRaisesRegex(m.MoteurErreur, "exit 3"):
            self.appeler("echo boum >&2; exit 3")

    def test_sortie_non_json(self):
        with self.assertRaisesRegex(m.MoteurErreur, "non JSON"):
            self.appeler("echo 'Bien sûr ! Voici mon avis'")

    def test_hors_schema(self):
        with self.assertRaisesRegex(m.MoteurErreur, "hors schéma"):
            self.appeler("""echo '{"is_error":false,"structured_output":{"avis":"achète"}}'""")

    def test_erreur_signalee(self):
        with self.assertRaisesRegex(m.MoteurErreur, "erreur signalée"):
            self.appeler("""echo '{"is_error":true,"result":"quota"}'""")

    def test_timeout(self):
        mo, env = self.faux_claude("sleep 5", timeout_appel_s=1)
        ancien = dict(os.environ)
        try:
            os.environ["PATH"] = env["PATH"]
            with self.assertRaisesRegex(m.MoteurErreur, "délai dépassé"):
                mo.appeler("analyste", "c", {"marche": {}}, SCHEMA)
        finally:
            os.environ.clear()
            os.environ.update(ancien)

    def test_claude_absent_du_path(self):
        mo = m.Moteur(self.config_test(moteur="claude"), self.journal)
        ancien = os.environ.get("PATH")
        try:
            os.environ["PATH"] = str(self.tmp)
            with self.assertRaisesRegex(m.MoteurErreur, "introuvable"):
                mo.appeler("analyste", "c", {"marche": {}}, SCHEMA)
        finally:
            os.environ["PATH"] = ancien

    def test_environnement_reduit(self):
        sortie = self.tmp / "env.txt"
        script = (f"env > {sortie}; pwd >> {sortie}; cat >/dev/null; "
                  """echo '{"is_error":false,"structured_output":{"avis":"neutre"}}'""")
        self.appeler(script, {"TWILIO_API_SECRET": "ne-doit-" "pas-passer", "GEMINI_API_KEY": "non",
                              "AWS_SECRET_ACCESS_KEY": "non", "CLAUDE_CODE_SESSION_ID": "non"})
        contenu = sortie.read_text(encoding="utf-8")
        for interdit in ("TWILIO", "GEMINI", "AWS_SECRET", "CLAUDE_CODE_SESSION"):
            self.assertNotIn(interdit, contenu)
        self.assertNotIn(str(RACINE), contenu.splitlines()[-1])  # lancé hors du dépôt

    def test_options_minimales(self):
        sortie = self.tmp / "args.txt"
        script = (f'printf "%s\\n" "$@" > {sortie}; cat >/dev/null; '
                  """echo '{"is_error":false,"structured_output":{"avis":"neutre"}}'""")
        self.appeler(script)
        args = sortie.read_text(encoding="utf-8").splitlines()
        for attendu in ("-p", "--bare", "--json-schema", "--strict-mcp-config", "--no-session-persistence"):
            self.assertIn(attendu, args)
        self.assertEqual(args[args.index("--tools") + 1], "")


class SansClaude(unittest.TestCase):
    def test_suite_sans_claude_dans_le_path(self):
        """Rejoue les tests factices dans un sous-processus dont le PATH ne contient pas `claude`."""
        if os.environ.get("TEST_SANS_CLAUDE"):
            self.skipTest("déjà dans le sous-processus")
        env = {"PATH": "/usr/bin:/bin", "HOME": os.environ.get("HOME", "/tmp"), "TEST_SANS_CLAUDE": "1"}
        self.assertNotEqual(subprocess.run(["/bin/sh", "-c", "command -v claude"], env=env,
                                           capture_output=True).returncode, 0)
        r = subprocess.run([sys.executable, "-I", __file__], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])


if __name__ == "__main__":
    unittest.main(verbosity=1)
