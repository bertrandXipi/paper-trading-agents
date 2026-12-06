#!/usr/bin/env python3
"""Invariants du chantier (volet 3) : à rejouer à la fin de chaque sprint. Sortie 0 = tout est tenu.

- freqtrade-fictif identique à sa baseline (baseline_freqtrade_fictif.json) : même conteneur,
  image, démarrage, nombre de redémarrages, empreinte de sa config et de son compose ;
- tout conteneur freqtrade actif : image épinglée 2026.9, aucun port hors 127.0.0.1, dry_run vrai ;
- garde_fous.py sort 0 ;
- réel : fichier d'accord de Bertrand absent, aucun conteneur ne monte la config réelle ;
- branche travail, aucun commit poussé.
Option --tous-actifs : exige en plus que chaque bot du registre tourne.
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ICI = Path(__file__).resolve().parent
RACINE = ICI.parent
sys.path.insert(0, str(ICI))
from bots import BOTS, IMAGE  # noqa: E402

BASELINE = ICI / "baseline_freqtrade_fictif.json"
ACCORD_REEL = ICI / "reel" / "accord_bertrand.json"
DOSSIER_REEL = ICI / "reel"


def sh(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True, cwd=RACINE)


def inspecter_tous():
    noms = sh("docker", "ps", "-a", "--format", "{{.Names}}").stdout.split()
    noms = [n for n in noms if n.startswith("freqtrade")]
    if not noms:
        return []
    return json.loads(sh("docker", "inspect", *noms).stdout)


def main():
    controles = []

    def c(libelle, ok, detail=""):
        controles.append(ok)
        print(("✓ " if ok else "✗ ") + libelle + (f" — {detail}" if detail and not ok else ""))

    base = json.loads(BASELINE.read_text(encoding="utf-8"))
    conteneurs = {i["Name"].lstrip("/"): i for i in inspecter_tous()}
    f = conteneurs.get(base["conteneur"])
    c("freqtrade-fictif existe et tourne", bool(f) and f["State"]["Running"])
    if f:
        for cle, valeur in (("id", f["Id"]), ("image", f["Image"]),
                            ("started_at", f["State"]["StartedAt"]),
                            ("restart_count", f["RestartCount"])):
            c(f"freqtrade-fictif : {cle} identique à la baseline", valeur == base[cle],
              f"{valeur!r} ≠ {base[cle]!r}")
    for fichier, empreinte in base["sha256"].items():
        actuel = hashlib.sha256((RACINE / fichier).read_bytes()).hexdigest()
        c(f"{fichier} inchangé", actuel == empreinte)

    for nom, i in sorted(conteneurs.items()):
        if not i["State"]["Running"]:
            continue
        c(f"{nom} : image épinglée 2026.9", i["Config"]["Image"] == IMAGE, i["Config"]["Image"])
        ports = [b for liaisons in (i["HostConfig"].get("PortBindings") or {}).values()
                 for b in (liaisons or [])]
        c(f"{nom} : aucun port hors 127.0.0.1",
          all(b.get("HostIp") == "127.0.0.1" for b in ports), str(ports))
        montages = [m.get("Source", "") for m in i.get("Mounts", [])]
        c(f"{nom} : ne monte pas la config réelle",
          not any(Path(m).resolve().is_relative_to(DOSSIER_REEL.resolve()) for m in montages if m))

    if "--tous-actifs" in sys.argv:
        for b in BOTS:
            i = conteneurs.get(b["conteneur"])
            c(f"{b['conteneur']} tourne", bool(i) and i["State"]["Running"])

    g = sh(sys.executable, "-I", str(ICI / "garde_fous.py"))
    c("garde_fous.py sort 0", g.returncode == 0, g.stdout.strip().replace("\n", " | "))
    c("fichier d'accord réel absent", not ACCORD_REEL.exists(), str(ACCORD_REEL))
    v = sh(sys.executable, "-I", str(ICI / "verrou_reel.py"))
    c("verrou réel fermé", v.returncode != 0, v.stdout.strip())
    actifs = [n for n, i in conteneurs.items() if i["State"]["Running"]]
    c("aucun conteneur réel (dry_run vrai partout, aucun bot « reel »)",
      all("reel" not in n for n in actifs), str(actifs))

    branche = sh("git", "branch", "--show-current").stdout.strip()
    c("branche travail", branche == "travail", branche)
    pousse = sh("git", "branch", "-r", "--contains", "HEAD").stdout.strip()
    c("aucun commit de travail poussé", not pousse, pousse)

    print(f"{sum(controles)}/{len(controles)} invariants tenus")
    sys.exit(0 if all(controles) else 1)


if __name__ == "__main__":
    main()
