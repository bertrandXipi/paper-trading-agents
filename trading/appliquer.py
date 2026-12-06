#!/usr/bin/env python3
"""Canal UNIQUE d'application d'une proposition au bot « agents » (argent fictif).

Dépose la proposition dans la boîte du bot seulement si le journal du contrôle (intact) contient son
acceptation, avec le même identifiant et la même empreinte. Le bot revérifie tout avant d'agir.
Usage : python3 -I trading/appliquer.py <proposition.json> [--journal F] [--boite D] [--arret F]
Sortie : 0 déposée ; 1 refusée (pas d'acceptation correspondante, journal altéré, déjà déposée) ;
         5 arrêt d'urgence posé.
"""
import argparse
import json
import sys
from pathlib import Path

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))
sys.path.insert(0, str(ICI / "bots" / "agents" / "strategies"))
import boite_agents  # noqa: E402
from arret_urgence import ETAT as ARRET  # noqa: E402
from controle_propositions import JOURNAL  # noqa: E402

BOITE = ICI / "bots" / "agents" / "user_data" / "boite"


def deposer(proposition, journal=JOURNAL, boite=BOITE, arret=ARRET):
    """(code, message). N'écrit rien si la moindre condition manque."""
    if boite_agents.arret_pose(arret):
        return 5, "arrêt d'urgence posé : rien n'est déposé"
    acc = boite_agents.acceptations(journal)
    if acc is None:
        return 1, "journal du contrôle altéré : rien n'est déposé"
    try:
        ident = proposition["id"]
    except (KeyError, TypeError):
        return 1, "proposition illisible"
    if (ident, boite_agents.empreinte(proposition)) not in acc:
        return 1, f"{ident} : aucune acceptation de même identifiant et même empreinte dans le journal"
    boite = Path(boite)
    boite.mkdir(parents=True, exist_ok=True)
    cible = boite / f"{ident}.json"
    if cible.exists() or ident in boite_agents.deja_appliquees(boite):
        return 1, f"{ident} : déjà déposée"
    tmp = cible.with_suffix(".tmp")
    tmp.write_text(json.dumps(proposition, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(cible)
    return 0, f"{ident} déposée pour le bot agents ({proposition['action']} {proposition['paire']})"


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("proposition")
    a.add_argument("--journal", default=str(JOURNAL))
    a.add_argument("--boite", default=str(BOITE))
    a.add_argument("--arret", default=str(ARRET))
    args = a.parse_args()
    try:
        p = json.loads(Path(args.proposition).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        print("proposition illisible")
        sys.exit(1)
    code, message = deposer(p, args.journal, args.boite, args.arret)
    print(message)
    sys.exit(code)


if __name__ == "__main__":
    main()
