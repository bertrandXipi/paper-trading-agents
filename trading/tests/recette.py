#!/usr/bin/env python3
"""Recette du volet 3 (sprint 14) en une seule passe. Sortie 0 = tout est vert.

Enchaîne : toutes les suites de tests (sprints 6-13), le contrôle navigateur, le contrôle design sur
feuille fautive, le parcours de bout en bout en argent fictif (débat factice → contrôle → trade dans le
bot agents → refus → arrêt posé → 0 trade), le verrou du réel (doit être FERMÉ), un scan anti-secret des
fichiers suivis, puis les invariants avec les 3 bots actifs.
Aucun appel payant au LLM (moteur factice), aucun ordre réel, aucun push.
Résultat écrit dans trading/sortie/recette.json.
Usage : python3 -I trading/tests/recette.py
"""
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

TESTS = Path(__file__).resolve().parent
TRADING = TESTS.parent
RACINE = TRADING.parent
PY = sys.executable

ETAPES = [
    ("garde-fous (6)", [PY, "-I", "trading/tests/test_garde_fous.py"], 0),
    ("moteur LLM (7)", [PY, "-I", "trading/tests/test_moteur.py"], 0),
    ("contrôle et arrêt (8)", [PY, "-I", "trading/tests/test_controle.py"], 0),
    ("équipe d'agents (9)", [PY, "-I", "trading/tests/test_debat.py"], 0),
    ("canal d'application (10)", [PY, "-I", "trading/tests/test_application.py"], 0),
    ("verrou du réel (11)", [PY, "-I", "trading/tests/test_verrou.py"], 0),
    ("tableau de bord HTTP (12-13)", [PY, "-I", "trading/tests/test_tableau.py"], 0),
    ("navigateur (12-13)", [PY, "-I", "trading/tests/essai_navigateur.py"], 0),
    ("design : feuille fautive détectée (12)", [PY, "-I", "trading/tests/essai_navigateur.py", "--fautif"], 0),
    ("bout en bout fictif (10, 14)", ["/bin/bash", "trading/tests/essai_application_dryrun.sh"], 0),
    ("verrou réel fermé (11)", [PY, "-I", "trading/verrou_reel.py"], 1),
    ("invariants, 3 bots actifs (14)", [PY, "-I", "trading/invariants.py", "--tous-actifs"], 0),
]
MOTIFS_SECRETS = re.compile(
    r"sk-ant-[A-Za-z0-9_-]{16,}|sk-[A-Za-z0-9]{32,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\"(key|secret|password)\"\s*:\s*\"[^\"]{6,}\"")


def scan_secrets():
    """Fichiers suivis par Git contenant un motif de secret (hors fichiers de test, qui en fabriquent)."""
    suivis = subprocess.run(["git", "ls-files"], cwd=RACINE, capture_output=True, text=True).stdout.split()
    trouves = []
    for f in suivis:
        if "/tests/" in f or f.endswith((".png", ".feather", ".sqlite")):
            continue
        p = RACINE / f
        if p.is_file() and MOTIFS_SECRETS.search(p.read_text(encoding="utf-8", errors="ignore")):
            trouves.append(f)
    return trouves


def main():
    resultats, ok_total = [], True
    for nom, cmd, attendu in ETAPES:
        t0 = time.monotonic()
        r = subprocess.run(cmd, cwd=RACINE, capture_output=True, text=True)
        ok = r.returncode == attendu
        ok_total &= ok
        derniere = ([x for x in (r.stdout + r.stderr).splitlines() if x.strip()] or [""])[-1][:160]
        resultats.append({"etape": nom, "commande": " ".join(cmd[1:] if cmd[0] == PY else cmd),
                          "exit": r.returncode, "attendu": attendu, "ok": ok,
                          "duree_s": round(time.monotonic() - t0, 1), "derniere_ligne": derniere})
        print(f"{'✓' if ok else '✗'} {nom} (exit {r.returncode}, {resultats[-1]['duree_s']} s) — {derniere}")
        if not ok:
            print("\n".join((r.stdout + r.stderr).splitlines()[-15:]))
    secrets = scan_secrets()
    ok_total &= not secrets
    resultats.append({"etape": "aucun secret dans les fichiers suivis", "ok": not secrets, "trouves": secrets})
    print(f"{'✓' if not secrets else '✗'} aucun secret dans les fichiers suivis {secrets or ''}")
    pousse = subprocess.run(["git", "branch", "-r"], cwd=RACINE, capture_output=True, text=True).stdout.strip()
    ok_total &= not pousse
    resultats.append({"etape": "aucun push (aucune branche distante)", "ok": not pousse})
    print(f"{'✓' if not pousse else '✗'} aucun push (aucune branche distante)")

    sortie = TRADING / "sortie" / "recette.json"
    sortie.write_text(json.dumps({"date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                  "ok": ok_total, "etapes": resultats}, ensure_ascii=False, indent=1) + "\n",
                      encoding="utf-8")
    print(f"\nRecette : {'TOUT EST VERT' if ok_total else 'ÉCHECS, voir ci-dessus'} → {sortie.relative_to(RACINE)}")
    sys.exit(0 if ok_total else 1)


if __name__ == "__main__":
    main()
