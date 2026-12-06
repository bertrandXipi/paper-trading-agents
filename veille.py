#!/usr/bin/env python3
"""Veille hebdo des dépôts GitHub finance + IA.

Lit repos.md, interroge l'API publique GitHub (lecture seule), écrit sortie/fiche.md
et garde un instantané daté dans data/historique.json pour mesurer la croissance
d'une semaine sur l'autre.

Usage : python3 -I veille.py
Jeton facultatif (relève la limite de 60 à 5000 requêtes/h) : variable GITHUB_TOKEN,
injectée par wrapper (bws run / op run), jamais écrite dans un fichier.
"""
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parent
REPOS_MD = RACINE / "repos.md"
FICHE = RACINE / "sortie" / "fiche.md"
HISTORIQUE = RACINE / "data" / "historique.json"
API = "https://api.github.com"
# Le Python de python.org sur macOS n'embarque pas de certificats : on prend ceux du système.
CERTS_SYSTEME = "/etc/ssl/cert.pem"
SSL_CTX = ssl.create_default_context(
    cafile=CERTS_SYSTEME if os.path.exists(CERTS_SYSTEME) else None)


def lire_repos():
    """Extrait les lignes du tableau de repos.md : dépôt, vérification, pertinence, piste."""
    repos = []
    for ligne in REPOS_MD.read_text(encoding="utf-8").splitlines():
        cellules = [c.strip() for c in ligne.strip().strip("|").split("|")]
        if len(cellules) != 4 or not re.fullmatch(r"[\w.-]+/[\w.-]+", cellules[0]):
            continue
        nom, verif, pertinence, piste = cellules
        repos.append({"nom": nom, "verification": verif,
                      "pertinence": int(pertinence), "piste": piste})
    if not repos:
        sys.exit("repos.md : aucun dépôt lu, vérifier le tableau.")
    return repos


def api(chemin):
    entetes = {"Accept": "application/vnd.github+json", "User-Agent": "veille-repos-finance-ia"}
    jeton = os.environ.get("GITHUB_TOKEN")
    if jeton:
        entetes["Authorization"] = f"Bearer {jeton}"
    requete = urllib.request.Request(API + chemin, headers=entetes)
    with urllib.request.urlopen(requete, timeout=20, context=SSL_CTX) as reponse:
        return json.load(reponse)


def date_iso(texte):
    return datetime.fromisoformat(texte.replace("Z", "+00:00"))


def relever(repo, maintenant):
    info = api(f"/repos/{repo['nom']}")
    commits = api(f"/repos/{repo['nom']}/commits?per_page=1")
    dernier_commit = commits[0]["commit"]["committer"]["date"] if commits else None
    cree = date_iso(info["created_at"])
    age_jours = max((maintenant - cree).days, 1)
    return {
        **repo,
        "nom_actuel": info["full_name"],
        "url": info["html_url"],
        "description": info.get("description") or "",
        "langage": info.get("language") or "—",
        "etoiles": info["stargazers_count"],
        "forks": info["forks_count"],
        "cree_le": info["created_at"][:10],
        "age_jours": age_jours,
        "etoiles_par_jour": round(info["stargazers_count"] / age_jours, 1),
        "dernier_push": info["pushed_at"][:10],
        "dernier_commit": dernier_commit[:10] if dernier_commit else "—",
        "archive": info.get("archived", False),
    }


def charger_historique():
    if HISTORIQUE.exists():
        return json.loads(HISTORIQUE.read_text(encoding="utf-8"))
    return []


def precedent_instantane(historique, aujourdhui):
    """Dernier instantané d'un autre jour (une relance le même jour ne fausse pas le delta)."""
    anciens = [h for h in historique if h["date"] != aujourdhui]
    return anciens[-1] if anciens else None


def ecrire_fiche(releves, erreurs, precedent, maintenant):
    aujourdhui = maintenant.date().isoformat()
    for r in releves:
        avant = precedent["etoiles"].get(r["nom"]) if precedent else None
        r["delta"] = r["etoiles"] - avant if avant is not None else None

    if precedent:
        base = f"gain d'étoiles depuis le relevé du {precedent['date']}"
        par_croissance = sorted(releves, key=lambda r: (r["delta"] is None, -(r["delta"] or 0)))
    else:
        base = ("moyenne d'étoiles par jour depuis la création (premier relevé : le gain "
                "hebdomadaire apparaîtra au prochain lancement)")
        par_croissance = sorted(releves, key=lambda r: -r["etoiles_par_jour"])
    par_pertinence = sorted(releves, key=lambda r: (-r["pertinence"], -r["etoiles"]))

    l = [f"# Veille dépôts finance + IA — {aujourdhui}", "",
         f"{len(releves)} dépôts relevés via l'API GitHub le {maintenant:%d/%m/%Y à %H:%M} UTC. "
         "Tous les chiffres viennent de l'API ; aucun n'est repris du tweet.", "",
         "## Classement par croissance", "", f"Critère : {base}.", "",
         "| # | dépôt | gain | ★/jour | étoiles | langage | dernier commit |",
         "|---|---|---|---|---|---|---|"]
    for i, r in enumerate(par_croissance, 1):
        gain = f"+{r['delta']}" if r["delta"] is not None else "—"
        l.append(f"| {i} | [{r['nom_actuel']}]({r['url']}) | {gain} | {r['etoiles_par_jour']} "
                 f"| {r['etoiles']} | {r['langage']} | {r['dernier_commit']} |")

    l += ["", "## Fiches par pertinence pour Xipirons", ""]
    for r in par_pertinence:
        l += [f"### {r['nom_actuel']} — pertinence {r['pertinence']}/3", "",
              f"- **Description** : {r['description'] or '—'}",
              f"- **Langage** : {r['langage']}",
              f"- **Étoiles** : {r['etoiles']} ({r['etoiles_par_jour']}/jour en moyenne)"
              + (f", +{r['delta']} depuis le {precedent['date']}" if r["delta"] is not None else ""),
              f"- **Créé le** : {r['cree_le']} ({r['age_jours']} jours)",
              f"- **Dernière activité** : commit le {r['dernier_commit']}, push le {r['dernier_push']}"
              + (" — ⚠ archivé" if r["archive"] else ""),
              f"- **Vérification** : {r['verification']}",
              f"- **Piste d'usage** : {r['piste']}", ""]

    if erreurs:
        l += ["## Dépôts non relevés", ""] + [f"- {nom} : {msg}" for nom, msg in erreurs] + [""]

    FICHE.parent.mkdir(exist_ok=True)
    FICHE.write_text("\n".join(l), encoding="utf-8")


def main():
    maintenant = datetime.now(timezone.utc)
    aujourdhui = maintenant.date().isoformat()
    releves, erreurs = [], []
    for repo in lire_repos():
        try:
            releves.append(relever(repo, maintenant))
        except (urllib.error.URLError, KeyError, ValueError) as e:
            erreurs.append((repo["nom"], str(e)))

    historique = charger_historique()
    precedent = precedent_instantane(historique, aujourdhui)
    ecrire_fiche(releves, erreurs, precedent, maintenant)

    if not releves:
        print("Aucun dépôt relevé : historique inchangé.", file=sys.stderr)
        return 1
    historique = [h for h in historique if h["date"] != aujourdhui]
    historique.append({"date": aujourdhui,
                       "etoiles": {r["nom"]: r["etoiles"] for r in releves}})
    HISTORIQUE.parent.mkdir(exist_ok=True)
    HISTORIQUE.write_text(json.dumps(historique, indent=1, ensure_ascii=False), encoding="utf-8")

    print(f"{len(releves)} dépôts relevés, {len(erreurs)} erreur(s) → {FICHE.relative_to(RACINE)}")
    for nom, msg in erreurs:
        print(f"  ✗ {nom} : {msg}", file=sys.stderr)
    return 1 if erreurs else 0


if __name__ == "__main__":
    sys.exit(main())
