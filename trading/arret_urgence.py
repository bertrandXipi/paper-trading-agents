#!/usr/bin/env python3
"""État d'arrêt d'urgence, sur disque. Posé : le contrôle refuse tout et aucun débat ne démarre.

Usage : python3 -I trading/arret_urgence.py poser [motif] | lever | etat
- poser : écrit l'état (date, motif, par) ; exit 0.
- lever : action explicite distincte, efface l'état ; exit 0.
- etat  : affiche l'état ; exit 0 si levé, 3 si posé (pratique dans les scripts).
Toutes les actions sont journalisées en ajout seul (sortie/agents/arret_urgence.jsonl).
Option --fichier F : travailler sur un autre fichier d'état (tests uniquement).
"""
import argparse
import getpass
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ICI = Path(__file__).resolve().parent
ETAT = ICI / "etat" / "arret_urgence.json"
JOURNAL = ICI / "sortie" / "agents" / "arret_urgence.jsonl"


def est_pose(fichier=ETAT):
    """Vrai si l'arrêt est posé. Un fichier illisible compte comme posé (on échoue du côté sûr)."""
    fichier = Path(fichier)
    if not fichier.exists():
        return False
    try:
        return json.loads(fichier.read_text(encoding="utf-8")).get("pose") is True
    except (json.JSONDecodeError, OSError, AttributeError):
        return True


def lire(fichier=ETAT):
    fichier = Path(fichier)
    if not fichier.exists():
        return {"pose": False}
    try:
        return json.loads(fichier.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {"pose": True, "motif": "fichier d'état illisible : considéré comme posé"}


def _journaliser(action, detail, journal):
    journal = Path(journal)
    journal.parent.mkdir(parents=True, exist_ok=True)
    with open(journal, "a", encoding="utf-8") as f:
        f.write(json.dumps({"date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                            "action": action, **detail}, ensure_ascii=False) + "\n")


def poser(motif="arrêt d'urgence", par=None, fichier=ETAT, journal=JOURNAL):
    fichier = Path(fichier)
    fichier.parent.mkdir(parents=True, exist_ok=True)
    etat = {"pose": True, "depuis": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "motif": motif, "par": par or getpass.getuser()}
    tmp = fichier.with_suffix(".tmp")
    tmp.write_text(json.dumps(etat, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(fichier)
    _journaliser("poser", {"motif": motif, "par": etat["par"]}, journal)
    return etat


def lever(par=None, fichier=ETAT, journal=JOURNAL):
    fichier = Path(fichier)
    if fichier.exists():
        fichier.unlink()
    _journaliser("lever", {"par": par or getpass.getuser()}, journal)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("action", choices=["poser", "lever", "etat"])
    a.add_argument("motif", nargs="?", default="arrêt d'urgence (ligne de commande)")
    a.add_argument("--fichier", default=str(ETAT))
    a.add_argument("--journal", default=None)
    args = a.parse_args()
    journal = args.journal or (JOURNAL if Path(args.fichier) == ETAT else Path(args.fichier).with_suffix(".jsonl"))
    if args.action == "poser":
        e = poser(args.motif, fichier=args.fichier, journal=journal)
        print(f"ARRÊT POSÉ depuis {e['depuis']} : {e['motif']}")
    elif args.action == "lever":
        lever(fichier=args.fichier, journal=journal)
        print("Arrêt levé.")
    else:
        e = lire(args.fichier)
        if e.get("pose"):
            print(f"ARRÊT POSÉ depuis {e.get('depuis', '?')} : {e.get('motif', '?')}")
            sys.exit(3)
        print("Arrêt levé.")


if __name__ == "__main__":
    main()
