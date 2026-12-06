#!/usr/bin/env python3
"""Lance le serveur du tableau de bord sur des données de démonstration, puis le contrôle navigateur
(trading/tests/navigateur.mjs). Rien de réel : bots simulés, débats copiés dans un dossier temporaire,
arrêt d'urgence et arrêt de conteneurs simulés.
Usage : python3 -I trading/tests/essai_navigateur.py [--fautif]   (--fautif : vérifie que le contrôle
        design échoue bien sur une feuille de test à bordure latérale épaisse)
Prérequis : Node + Playwright (chemin dans PLAYWRIGHT_DIR, défaut ~/Sites/demo-avant-apres/node_modules),
            axe-core (AXE, défaut ~/Sites/btondesign-magazine/node_modules/axe-core/axe.min.js).
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commun import TRADING  # noqa: E402

sys.path.insert(0, str(TRADING / "tableau"))
import serveur  # noqa: E402

ACCUEIL = Path.home() / "Sites"
PLAYWRIGHT = os.environ.get("PLAYWRIGHT_DIR", str(ACCUEIL / "demo-avant-apres" / "node_modules"))
AXE = os.environ.get("AXE", str(ACCUEIL / "btondesign-magazine" / "node_modules" / "axe-core" / "axe.min.js"))
CAPTURES = TRADING / "sortie" / "captures"


def bots_demo():
    return [
        {"nom": "freqtrade-fictif", "titre": "TendanceRsi (bot d'origine, 1000 USDT)", "strategie": "TendanceRsi",
         "conteneur": "freqtrade-fictif", "docker": {"etat": "running", "statut": "Up 1 day"}, "dry_run": True,
         "capital": 1000, "mise": 100, "positions_max": 5, "depuis": "2026-10-25T09:56+00:00", "jours": 1.0,
         "bot_pct": 0.0, "panier_pct": -0.18, "btc_pct": -0.36, "realise": 0.0, "latent": 0.0, "fermes": 0,
         "gagnants": 0, "ouverts": [], "derniers": []},
        {"nom": "agents", "titre": "Agents IA (50 USDT, propositions acceptées par le contrôle uniquement)",
         "strategie": "ApplicationAgents", "conteneur": "freqtrade-agents", "docker": {"etat": "running", "statut": "Up"},
         "dry_run": True, "capital": 50, "mise": 12, "positions_max": 4, "depuis": "2026-10-26T08:10+00:00",
         "jours": 0.1, "bot_pct": -0.12, "panier_pct": 0.05, "btc_pct": 0.02, "realise": 0.0, "latent": -0.06,
         "fermes": 1, "gagnants": 0,
         "ouverts": [{"paire": "BTC/USDT", "ouverte": "2026-10-26 08:12", "prix": 80046.71, "cours": 79998.1,
                      "mise": 10.0, "pct": -0.06}],
         "derniers": [{"paire": "ETH/USDT", "ouvert": "2026-10-26 08:00", "ferme": "2026-10-26 09:00",
                       "pct": -0.4, "motif": "agents:debat-20261026-090000-abcdef12"}]},
    ]


def preparer_debats(dossier):
    """Un débat factice, et une copie dont un message contient <script> (doit s'afficher en texte)."""
    cmd = [sys.executable, "-I", str(TRADING / "agents" / "debat.py"), "--moteur", "factice",
           "--marche", str(TRADING / "tests" / "fixtures" / "marche.json"), "--horloge", "2026-10-26T08:05:00+00:00",
           "--sortie", str(dossier), "--journal-controle", str(dossier / "controle.jsonl"),
           "--journal-appels", str(dossier / "appels.jsonl"), "--arret", str(dossier / "arret.json")]
    subprocess.run(cmd, check=True, capture_output=True)
    f = next(x for x in dossier.glob("debat-*.json") if not x.name.endswith(".proposition.json"))
    d = json.loads(f.read_text(encoding="utf-8"))
    d["id"] = "debat-20261026-090000-hostile1"
    d["date"] = "2026-10-26T09:00:00+00:00"
    d["messages"][0]["contenu"]["synthese"] = "<script>alert('xss')</script><img src=x onerror=alert(1)>"
    (dossier / f"{d['id']}.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return [json.loads(f.read_text(encoding="utf-8"))["id"], d["id"]]


def main():
    fautif = "--fautif" in sys.argv
    tmp = Path(tempfile.mkdtemp(prefix="navigateur-"))
    try:
        ids = preparer_debats(tmp)
        etat = serveur.Etat(arret_fichier=tmp / "arret.json", debats=tmp, source_bots=bots_demo,
                            arreter_conteneurs=lambda: {"code": 0, "commande": "simulée (essai navigateur)"})
        if fautif:
            statique = tmp / "statique"
            shutil.copytree(serveur.STATIQUE, statique)
            with open(statique / "style.css", "a", encoding="utf-8") as css:
                css.write("\n.bot { border-left: 5px solid #c92a2a; }\n")
            serveur.STATIQUE = statique
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        httpd = serveur.creer_serveur(port, etat)
        serveur.Gestionnaire.log_message = lambda *a: None
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        CAPTURES.mkdir(parents=True, exist_ok=True)
        env = {**os.environ, "NODE_PATH": PLAYWRIGHT, "AXE": AXE, "BASE": f"http://127.0.0.1:{port}",
               "DEBATS": ",".join(ids), "CAPTURES": str(CAPTURES if not fautif else tmp / "captures"),
               "FAUTIF": "1" if fautif else ""}
        r = subprocess.run(["node", str(TRADING / "tests" / "navigateur.mjs")], env=env, text=True)
        httpd.shutdown()
        sys.exit(r.returncode)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
