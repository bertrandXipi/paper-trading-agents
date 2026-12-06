#!/usr/bin/env python3
"""Contrôle déterministe des propositions de trade. Aucun LLM : seul ce script accepte ou refuse.

Usage : python3 -I trading/controle_propositions.py <proposition.json>
        [--regles F] [--journal F] [--arret F]      (autres fichiers : tests uniquement)
Sortie : 0 = acceptée ; 1 = refusée ; 4 = abstention valide (rien à appliquer) ; 2 = erreur d'usage.

Règles (toutes vérifiées, chaque échec donne un motif lisible) :
- proposition conforme au schéma strict schemas/proposition.json (champ inconnu, manquant, type faux) ;
- arrêt d'urgence levé ;
- bot cible listé dans regles_controle.json, config présente, dry_run vrai, aucune clé ;
- paire dans la liste blanche du bot ; spot seulement : « acheter » ouvre, « vendre » ne fait que
  fermer une position ouverte (ni short ni levier) ;
- mise entre mise_min et mise_max ; positions ouvertes < positions_max ;
- exposition totale (positions ouvertes + mise) ≤ capital fictif du bot ;
- perte cumulée du bot (réalisé + latent) < perte_cumulee_max_pct du capital, sinon tout est refusé ;
- proposition fraîche (moins de peremption_minutes, pas datée dans le futur).
Chaque décision est ajoutée au journal sortie/agents/controle.jsonl, chaîné par empreintes :
une entrée réécrite casse la chaîne (verifier_journal).
"""
import argparse
import hashlib
import json
import os
import sqlite3
import ssl
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))
from arret_urgence import ETAT as ARRET, est_pose  # noqa: E402
from schema_json import erreurs  # noqa: E402

SCHEMA = ICI / "schemas" / "proposition.json"
REGLES = ICI / "regles_controle.json"
JOURNAL = ICI / "sortie" / "agents" / "controle.jsonl"
CERTS = "/etc/ssl/cert.pem"
EXIT = {"acceptee": 0, "refusee": 1, "abstention": 4}


def empreinte(proposition):
    """Empreinte canonique d'une proposition : la même que celle relue par l'applicateur."""
    return hashlib.sha256(json.dumps(proposition, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def etat_bot(regle_bot, cours=None):
    """Positions ouvertes et résultat cumulé du bot, lus dans sa base en lecture seule."""
    base = ICI / regle_bot["base"]
    trades = []
    if base.exists():
        con = sqlite3.connect(f"file:{base}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        try:
            trades = [dict(r) for r in con.execute(
                "SELECT pair, is_open, stake_amount, open_rate, amount, close_profit_abs FROM trades")]
        except sqlite3.OperationalError:
            trades = []
        finally:
            con.close()
    ouverts = [t for t in trades if t["is_open"]]
    realise = sum(t["close_profit_abs"] or 0 for t in trades if not t["is_open"])
    if ouverts and cours is None:
        cours = cours_publics(sorted({t["pair"] for t in ouverts}))
    latent = sum((cours[t["pair"]] - t["open_rate"]) * t["amount"] for t in ouverts)
    return {"positions_ouvertes": [{"paire": t["pair"], "mise_usdt": t["stake_amount"]} for t in ouverts],
            "resultat_cumule_usdt": realise + latent}


def cours_publics(paires):
    ctx = ssl.create_default_context(cafile=CERTS if os.path.exists(CERTS) else None)
    q = urllib.request.quote(json.dumps([p.replace("/", "") for p in paires], separators=(",", ":")))
    with urllib.request.urlopen("https://api.binance.com/api/v3/ticker/price?symbols=" + q,
                                timeout=20, context=ctx) as r:
        prix = {d["symbol"]: float(d["price"]) for d in json.load(r)}
    return {p: prix[p.replace("/", "")] for p in paires}


def controler(proposition, regles, config_bot, etat, maintenant, arret_pose):
    """Décision pure, sans effet de bord : (statut, motifs). statut ∈ acceptee | refusee | abstention."""
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    ecarts = erreurs(proposition, schema)
    if ecarts:
        return "refusee", ["schéma : " + e for e in ecarts]
    m = []
    if arret_pose:
        m.append("arrêt d'urgence posé : tout est refusé")
    p = proposition
    regle = regles["bots"].get(p["bot"])
    if regle is None:
        m.append(f"bot « {p['bot']} » non ouvert aux propositions (absent de regles_controle.json)")
        return "refusee", m
    if config_bot is None:
        m.append(f"config du bot « {p['bot']} » introuvable")
        return "refusee", m
    ex = config_bot.get("exchange", {})
    if config_bot.get("dry_run") is not True:
        m.append("bot cible non fictif : dry_run n'est pas vrai")
    if any(ex.get(c) for c in ("key", "secret", "password", "uid", "walletAddress", "privateKey")):
        m.append("bot cible avec une clé de plateforme")
    if config_bot.get("trading_mode", "spot") != "spot" or config_bot.get("margin_mode"):
        m.append("bot cible hors spot (levier ou marge)")

    cree = datetime.fromisoformat(p["cree_le"].replace("Z", "+00:00"))
    if maintenant - cree > timedelta(minutes=regles["peremption_minutes"]):
        m.append(f"proposition périmée (créée le {p['cree_le']}, plus de {regles['peremption_minutes']} min)")
    if cree - maintenant > timedelta(seconds=regles["avance_max_secondes"]):
        m.append("proposition datée dans le futur")

    capital = config_bot.get("dry_run_wallet", 0)
    perte_max = capital * regles["perte_cumulee_max_pct"] / 100
    if etat["resultat_cumule_usdt"] <= -perte_max:
        m.append(f"perte cumulée {etat['resultat_cumule_usdt']:.2f} USDT ≥ {regles['perte_cumulee_max_pct']} % "
                 f"du capital : tout est refusé")

    if p["action"] == "abstention":
        return ("refusee", m) if m else ("abstention", ["abstention : rien à appliquer"])

    if p["paire"] not in regle["paires"] or p["paire"] not in ex.get("pair_whitelist", []):
        m.append(f"paire {p['paire']} hors liste blanche du bot")
    ouvertes = etat["positions_ouvertes"]
    if p["action"] == "acheter":
        if not regle["mise_min_usdt"] <= p["mise_usdt"] <= regle["mise_max_usdt"]:
            m.append(f"mise {p['mise_usdt']} USDT hors plage [{regle['mise_min_usdt']} ; "
                     f"{regle['mise_max_usdt']}] par position")
        if len(ouvertes) >= regle["positions_max"]:
            m.append(f"trop de positions ouvertes ({len(ouvertes)}/{regle['positions_max']})")
        if any(o["paire"] == p["paire"] for o in ouvertes):
            m.append(f"position déjà ouverte sur {p['paire']} (pas de renforcement)")
        expo = sum(o["mise_usdt"] for o in ouvertes) + p["mise_usdt"]
        if expo > capital:
            m.append(f"exposition totale {expo:.2f} USDT > capital fictif {capital} USDT")
    else:  # vendre : fermeture d'une position longue existante uniquement (spot, pas de short)
        if not any(o["paire"] == p["paire"] for o in ouvertes):
            m.append(f"vente sans position ouverte sur {p['paire']} : short interdit (spot seulement)")
        if p["mise_usdt"] != 0:
            m.append("vente : mise_usdt doit valoir 0 (on ferme toute la position)")
    return ("refusee", m) if m else ("acceptee", ["toutes les règles sont respectées"])


def _derniere_empreinte(journal):
    if not journal.exists():
        return "0" * 64
    dernier = None
    with open(journal, encoding="utf-8") as f:
        for ligne in f:
            if ligne.strip():
                dernier = ligne
    return json.loads(dernier)["empreinte_entree"] if dernier else "0" * 64


def journaliser(entree, journal=JOURNAL):
    """Ajout seul, chaîné : chaque entrée porte l'empreinte de la précédente."""
    journal = Path(journal)
    journal.parent.mkdir(parents=True, exist_ok=True)
    entree = {**entree, "precedente": _derniere_empreinte(journal)}
    entree["empreinte_entree"] = hashlib.sha256(
        json.dumps(entree, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    with open(journal, "a", encoding="utf-8") as f:
        f.write(json.dumps(entree, ensure_ascii=False) + "\n")
    return entree


def verifier_journal(journal=JOURNAL):
    """Liste des ruptures de chaîne (vide = journal intact)."""
    journal = Path(journal)
    if not journal.exists():
        return []
    ruptures, precedente = [], "0" * 64
    for n, ligne in enumerate(journal.read_text(encoding="utf-8").splitlines(), 1):
        if not ligne.strip():
            continue
        try:
            e = json.loads(ligne)
        except json.JSONDecodeError:
            ruptures.append(f"ligne {n} : JSON illisible")
            continue
        attendu = e.pop("empreinte_entree", None)
        calcule = hashlib.sha256(json.dumps(e, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        if e.get("precedente") != precedente:
            ruptures.append(f"ligne {n} : chaîne rompue (précédente ≠ empreinte de la ligne {n - 1})")
        if attendu != calcule:
            ruptures.append(f"ligne {n} : contenu modifié après écriture")
        precedente = attendu
    return ruptures


def decider(proposition, regles_path=REGLES, journal=JOURNAL, arret=ARRET, maintenant=None, cours=None):
    """Contrôle complet d'une proposition + journalisation. Renvoie l'entrée de journal."""
    maintenant = maintenant or datetime.now(timezone.utc)
    regles = json.loads(Path(regles_path).read_text(encoding="utf-8"))
    base_regles = Path(regles_path).resolve().parent
    pose = est_pose(arret)
    regle = regles["bots"].get(proposition.get("bot")) if isinstance(proposition, dict) else None
    config, etat = None, {"positions_ouvertes": [], "resultat_cumule_usdt": 0.0}
    motifs_lecture = []
    if regle:
        fichier = base_regles / regle["config"]
        if fichier.exists():
            config = json.loads(fichier.read_text(encoding="utf-8"))
        try:
            etat = etat_bot({**regle, "base": str(base_regles / regle["base"])}, cours)
        except Exception as e:  # cours ou base illisibles : on refuse plutôt que de deviner
            motifs_lecture.append(f"état du bot illisible ({type(e).__name__}) : refus par sécurité")
    if isinstance(proposition, dict):
        statut, motifs = controler(proposition, regles, config, etat, maintenant, pose)
    else:
        statut, motifs = "refusee", ["schéma : un objet JSON est attendu"]
    if motifs_lecture and statut == "acceptee":
        statut, motifs = "refusee", motifs_lecture
    p = proposition if isinstance(proposition, dict) else {}
    return journaliser({
        "date": maintenant.isoformat(timespec="seconds"), "id": p.get("id"), "debat": p.get("debat"),
        "empreinte_proposition": empreinte(proposition), "bot": p.get("bot"), "action": p.get("action"),
        "paire": p.get("paire"), "mise_usdt": p.get("mise_usdt"), "statut": statut, "motifs": motifs,
        "arret_pose": pose, "positions_ouvertes": len(etat["positions_ouvertes"]),
        "resultat_cumule_usdt": round(etat["resultat_cumule_usdt"], 4)}, journal)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("proposition")
    a.add_argument("--regles", default=str(REGLES))
    a.add_argument("--journal", default=str(JOURNAL))
    a.add_argument("--arret", default=str(ARRET))
    args = a.parse_args()
    try:
        proposition = json.loads(Path(args.proposition).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        proposition = f"illisible : {type(e).__name__}"
    d = decider(proposition, args.regles, args.journal, args.arret)
    print(f"{d['statut'].upper()} — {d['id']} ({d['action']} {d['paire']} {d['mise_usdt']} USDT, bot {d['bot']})")
    for motif in d["motifs"]:
        print("  - " + motif)
    sys.exit(EXIT[d["statut"]])


if __name__ == "__main__":
    main()
