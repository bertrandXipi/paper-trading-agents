#!/usr/bin/env python3
"""Débat de l'équipe d'agents → une proposition soumise au contrôle déterministe. Aucun ordre passé ici.

Déroulé (ordre et rôles dans equipe.json, un prompt et un schéma par rôle) :
analyste tendance, analyste volatilité → avocat haussier, avocat baissier → répliques croisées →
gestionnaire de risque → décideur. La décision devient une proposition (schemas/proposition.json)
qui passe TOUJOURS par controle_propositions.decider ; le débat et la décision du contrôle sont écrits
dans sortie/agents/debats/<id>.json (+ .md lisible).

Usage :
  python3 -I trading/agents/debat.py                       # moteur de config.json, marché en direct
  python3 -I trading/agents/debat.py --moteur factice --marche trading/tests/fixtures/marche.json \
          --horloge 2026-10-26T08:00:00+00:00             # déterministe, sans réseau ni LLM
Sortie : 0 débat terminé (quelle que soit la décision) ; 5 arrêt d'urgence posé (aucun appel) ;
         6 erreur du moteur (débat abandonné, rien n'est soumis).
"""
import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ICI = Path(__file__).resolve().parent
TRADING = ICI.parent
sys.path.insert(0, str(TRADING))
sys.path.insert(0, str(ICI))
import arret_urgence  # noqa: E402
import controle_propositions as controle  # noqa: E402
from moteur import Moteur, MoteurErreur  # noqa: E402

EQUIPE = ICI / "equipe.json"
SORTIE = TRADING / "sortie" / "agents" / "debats"


class Horloge:
    """Heure réelle, ou figée (--horloge) pour des débats rejouables à l'identique."""

    def __init__(self, figee=None):
        self.figee = datetime.fromisoformat(figee) if figee else None

    def maintenant(self):
        return self.figee or datetime.now(timezone.utc).replace(microsecond=0)

    def chrono(self):
        return 0.0 if self.figee else time.monotonic()


def etat_du_bot(regles, nom_bot, marche):
    regle = regles["bots"][nom_bot]
    config_path = controle.REGLES.parent / regle["config"]
    config = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
    cours = {p: v["prix"] for p, v in marche["paires"].items()}
    etat = controle.etat_bot({**regle, "base": str(controle.REGLES.parent / regle["base"])}, cours)
    return {"nom": nom_bot, "fictif": config.get("dry_run") is True,
            "capital_usdt": config.get("dry_run_wallet"),
            "positions_ouvertes": etat["positions_ouvertes"],
            "resultat_cumule_usdt": round(etat["resultat_cumule_usdt"], 2)}


def regles_publiques(regles, nom_bot):
    r = regles["bots"][nom_bot]
    return {"mise_min_usdt": r["mise_min_usdt"], "mise_max_usdt": r["mise_max_usdt"],
            "positions_max": r["positions_max"], "paires_autorisees": r["paires"],
            "perte_cumulee_max_pct": regles["perte_cumulee_max_pct"],
            "spot_seulement": True, "vente": "ferme toute une position ouverte, jamais de vente à découvert"}


def debattre(moteur, marche, horloge, regles_path=None, journal_controle=None, arret=None, sortie=SORTIE):
    equipe = json.loads(EQUIPE.read_text(encoding="utf-8"))
    arret = arret or arret_urgence.ETAT
    if arret_urgence.est_pose(arret):
        raise ArretPose(arret_urgence.lire(arret).get("motif", "arrêt posé"))
    regles = json.loads(Path(regles_path or controle.REGLES).read_text(encoding="utf-8"))
    nom_bot = equipe["bot"]
    debut = horloge.chrono()
    date = horloge.maintenant()
    contexte = {"marche": marche, "bots": etat_du_bot(regles, nom_bot, marche),
                "regles": regles_publiques(regles, nom_bot)}
    empreinte_entrees = hashlib.sha256(json.dumps(contexte, sort_keys=True).encode()).hexdigest()
    ident = f"debat-{date:%Y%m%d-%H%M%S}-{empreinte_entrees[:8]}"

    messages = []
    for r in equipe["roles"]:
        consigne = (ICI / "prompts" / r["prompt"]).read_text(encoding="utf-8")
        schema = json.loads((ICI / "schemas" / r["schema"]).read_text(encoding="utf-8"))
        donnees = {k: contexte[k] for k in r["voit"] if k in contexte}
        if "debat" in r["voit"]:
            donnees["debat"] = [{"role": m["role"], "contenu": m["contenu"]} for m in messages]
        contenu = moteur.appeler(r["role"], consigne, donnees, schema)
        messages.append({"role": r["role"], "contenu": contenu})

    decision = messages[-1]["contenu"]
    proposition = {"id": ident, "cree_le": date.isoformat(), "bot": nom_bot, "action": decision["action"],
                   "paire": decision["paire"], "mise_usdt": decision["mise_usdt"],
                   "justification": decision["justification"], "source": "agents", "debat": ident}
    d = controle.decider(proposition, regles_path or controle.REGLES, journal_controle or controle.JOURNAL,
                         arret, maintenant=date, cours={p: v["prix"] for p, v in marche["paires"].items()})
    resultat = {
        "id": ident, "date": date.isoformat(), "bot": nom_bot, "moteur": moteur.nom,
        "appels": moteur.appels, "plafond_appels": moteur.config["max_appels_par_execution"],
        "duree_s": round(horloge.chrono() - debut, 1), "cout_usd": round(moteur.cout_usd, 4),
        "empreinte_entrees": empreinte_entrees, "entrees": contexte, "messages": messages,
        "proposition": proposition,
        "controle": {"statut": d["statut"], "motifs": d["motifs"],
                     "empreinte_proposition": d["empreinte_proposition"]},
        "avertissement": "Décision d'agents IA non validée statistiquement (aucun walk-forward possible) : "
                         "argent fictif uniquement.",
    }
    sortie = Path(sortie)
    sortie.mkdir(parents=True, exist_ok=True)
    (sortie / f"{ident}.json").write_text(json.dumps(resultat, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (sortie / f"{ident}.md").write_text(rendu(resultat), encoding="utf-8")
    proposition_path = sortie / f"{ident}.proposition.json"
    proposition_path.write_text(json.dumps(proposition, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return resultat


class ArretPose(RuntimeError):
    pass


def rendu(r):
    l = [f"# Débat {r['id']}", "",
         f"{r['date'][:16].replace('T', ' ')} UTC — moteur {r['moteur']}, {r['appels']} appels, "
         f"{r['duree_s']} s, {r['cout_usd']} USD. Bot cible : {r['bot']} (fictif).", "",
         f"> {r['avertissement']}", ""]
    for m in r["messages"]:
        l += [f"## {m['role']}", "", "```json", json.dumps(m["contenu"], ensure_ascii=False, indent=1), "```", ""]
    p, c = r["proposition"], r["controle"]
    l += ["## Proposition et contrôle", "",
          f"Proposition : **{p['action']}** {p['paire']} {p['mise_usdt']} USDT.", "",
          f"Contrôle : **{c['statut']}**", ""] + [f"- {m}" for m in c["motifs"]] + [""]
    return "\n".join(l)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--moteur", choices=["claude", "factice"])
    a.add_argument("--factice", help="dossier des réponses du moteur factice")
    a.add_argument("--marche", help="fichier JSON de marché (sinon : cours publics en direct)")
    a.add_argument("--horloge", help="heure figée ISO 8601 (débat rejouable)")
    a.add_argument("--sortie", default=str(SORTIE))
    a.add_argument("--regles")
    a.add_argument("--journal-controle")
    a.add_argument("--journal-appels")
    a.add_argument("--arret")
    args = a.parse_args()

    arret = args.arret or arret_urgence.ETAT
    if arret_urgence.est_pose(arret):  # avant tout : ni réseau, ni moteur
        print(f"Arrêt d'urgence posé : le débat ne démarre pas ({arret_urgence.lire(arret).get('motif')}).")
        sys.exit(5)
    if args.marche:
        marche = json.loads(Path(args.marche).read_text(encoding="utf-8"))
    else:
        import donnees_marche
        regles = json.loads(Path(args.regles or controle.REGLES).read_text(encoding="utf-8"))
        marche = donnees_marche.resume(regles["bots"]["agents"]["paires"])
    moteur = Moteur(moteur=args.moteur, dossier_factice=args.factice, journal=args.journal_appels)
    try:
        r = debattre(moteur, marche, Horloge(args.horloge), args.regles, args.journal_controle, arret, args.sortie)
    except ArretPose as e:
        print(f"Arrêt d'urgence posé : le débat ne démarre pas ({e}).")
        sys.exit(5)
    except MoteurErreur as e:
        print(f"Débat abandonné, rien n'est soumis : {e}")
        sys.exit(6)
    p, c = r["proposition"], r["controle"]
    print(f"{r['id']} : {p['action']} {p['paire']} {p['mise_usdt']} USDT → contrôle {c['statut'].upper()} "
          f"({r['appels']} appels, {r['duree_s']} s, {r['cout_usd']} USD)")
    for m in c["motifs"]:
        print("  - " + m)
    print(f"→ {Path(args.sortie) / (r['id'] + '.json')}")


if __name__ == "__main__":
    main()
