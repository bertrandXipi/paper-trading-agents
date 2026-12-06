"""Boîte aux lettres du bot « agents » : seules les propositions ACCEPTÉES par le contrôle y sont lues.

Python pur, sans freqtrade : utilisé dans le conteneur par la stratégie ApplicationAgents et testé
sur le Mac. Une proposition n'est valide que si :
- l'arrêt d'urgence n'est pas posé (fichier illisible = posé) ;
- le journal du contrôle est intact (chaîne d'empreintes) ;
- il contient une acceptation de MÊME identifiant et de MÊME empreinte que la proposition en boîte ;
- elle a moins de DELAI_MAX_MIN minutes et n'a pas déjà été appliquée.
"""
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

DELAI_MAX_MIN = 30
APPLIQUEES = "appliquees.jsonl"


def empreinte(proposition):
    """Identique à controle_propositions.empreinte (vérifié par les tests)."""
    return hashlib.sha256(json.dumps(proposition, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def arret_pose(fichier):
    fichier = Path(fichier)
    if not fichier.exists():
        return False
    try:
        return json.loads(fichier.read_text(encoding="utf-8")).get("pose") is True
    except (OSError, ValueError, AttributeError):
        return True


def acceptations(journal):
    """{(id, empreinte): entrée} des propositions acceptées ; None si le journal est altéré."""
    journal = Path(journal)
    if not journal.exists():
        return {}
    precedente, acc = "0" * 64, {}
    for ligne in journal.read_text(encoding="utf-8").splitlines():
        if not ligne.strip():
            continue
        try:
            e = json.loads(ligne)
        except ValueError:
            return None
        attendu = e.pop("empreinte_entree", None)
        calcule = hashlib.sha256(json.dumps(e, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        if e.get("precedente") != precedente or attendu != calcule:
            return None
        precedente = attendu
        if e.get("statut") == "acceptee":
            acc[(e.get("id"), e.get("empreinte_proposition"))] = e
    return acc


def deja_appliquees(boite):
    f = Path(boite) / APPLIQUEES
    if not f.exists():
        return set()
    return {json.loads(x)["id"] for x in f.read_text(encoding="utf-8").splitlines() if x.strip()}


def propositions_valides(boite, journal, arret, maintenant=None):
    """Liste des propositions applicables maintenant, et motifs des rejets (pour les journaux du bot)."""
    maintenant = maintenant or datetime.now(timezone.utc)
    if maintenant.tzinfo is None:
        maintenant = maintenant.replace(tzinfo=timezone.utc)
    if arret_pose(arret):
        return [], ["arrêt d'urgence posé"]
    acc = acceptations(journal)
    if acc is None:
        return [], ["journal du contrôle altéré : rien n'est appliqué"]
    faites = deja_appliquees(boite)
    valides, rejets = [], []
    for f in sorted(Path(boite).glob("*.json")):
        try:
            p = json.loads(f.read_text(encoding="utf-8"))
            ident = p["id"]
            cree = datetime.fromisoformat(p["cree_le"].replace("Z", "+00:00"))
        except (OSError, ValueError, KeyError, TypeError):
            rejets.append(f"{f.name} : illisible")
            continue
        if ident in faites:
            continue
        if (ident, empreinte(p)) not in acc:
            rejets.append(f"{ident} : aucune acceptation de même identifiant et même empreinte")
        elif maintenant - cree > timedelta(minutes=DELAI_MAX_MIN):
            rejets.append(f"{ident} : périmée (plus de {DELAI_MAX_MIN} min)")
        elif p.get("action") not in ("acheter", "vendre"):
            rejets.append(f"{ident} : action {p.get('action')} non applicable")
        else:
            valides.append(p)
    return valides, rejets


def marquer_appliquee(boite, proposition, detail, maintenant=None):
    maintenant = maintenant or datetime.now(timezone.utc)
    with open(Path(boite) / APPLIQUEES, "a", encoding="utf-8") as f:
        f.write(json.dumps({"date": maintenant.isoformat(timespec="seconds"), "id": proposition["id"],
                            "empreinte_proposition": empreinte(proposition), "detail": detail},
                           ensure_ascii=False) + "\n")
