"""Point d'appel UNIQUE vers le moteur LLM des agents. Aucun autre fichier ne lance de LLM.

Moteurs (choisis par trading/agents/config.json, clé « moteur ») :
- « claude » : `claude -p` en local, mode minimal (--bare : ni CLAUDE.md, ni hooks, ni outils, ni MCP),
  sortie JSON contrainte par un schéma, lancé dans un dossier vide avec un environnement réduit.
- « factice » : réponses pré-enregistrées (dossier `factice.dossier`, un fichier <role>.json),
  déterministe, sans réseau : sert aux tests et aux démonstrations.

Garanties (toute violation lève MoteurErreur, jamais de réponse « interprétée ») :
- données envoyées = liste blanche de clés + détection de chaînes de type clé/secret ;
- réponse = JSON conforme au schéma du rôle, sinon rejet ;
- plafond d'appels et de durée par exécution ;
- journal d'appel en ajout seul : rôle, moteur, durée, empreinte du prompt, coût, statut.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI.parent))
from schema_json import erreurs  # noqa: E402
CONFIG = ICI / "config.json"
JOURNAL = ICI.parent / "sortie" / "agents" / "appels.jsonl"

# Motifs de secrets bloqués avant envoi. Les empreintes sha256 (hexadécimal minuscule) ne sont pas visées.
MOTIFS_SECRETS = [
    re.compile(r"sk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)\b(api[_-]?key|api[_-]?secret|secret|token|password|passphrase|mot de passe)\b\s*[:=]\s*\S{6,}"),
    re.compile(r"(?=[A-Za-z0-9+/_-]*[A-Z])(?=[A-Za-z0-9+/_-]*[a-z])(?=[A-Za-z0-9+/_-]*[0-9])[A-Za-z0-9+/_-]{40,}"),
]
CLES_SENSIBLES = re.compile(r"(?i)(key|secret|token|password|passphrase|credential|private)")

# Cadre ajouté devant les données de chaque appel (prompt hors du code).
CADRE = (ICI / "prompts" / "cadre_donnees.md").read_text(encoding="utf-8")


class MoteurErreur(RuntimeError):
    pass


def _parcourir(valeur, chemin="$"):
    """Énumère (chemin, clé, texte) pour toutes les feuilles d'une structure JSON."""
    if isinstance(valeur, dict):
        for k, v in valeur.items():
            yield f"{chemin}.{k}", str(k), None
            yield from _parcourir(v, f"{chemin}.{k}")
    elif isinstance(valeur, list):
        for i, v in enumerate(valeur):
            yield from _parcourir(v, f"{chemin}[{i}]")
    elif isinstance(valeur, str):
        yield chemin, None, valeur


def verifier_donnees(donnees, autorisees):
    if not isinstance(donnees, dict):
        raise MoteurErreur("données : un objet JSON est attendu")
    hors_liste = sorted(set(donnees) - set(autorisees))
    if hors_liste:
        raise MoteurErreur(f"données hors liste blanche : {hors_liste}")
    for chemin, cle, texte in _parcourir(donnees):
        if cle is not None and CLES_SENSIBLES.search(cle):
            raise MoteurErreur(f"données : clé sensible refusée ({chemin})")
        if texte is not None:
            for motif in MOTIFS_SECRETS:
                if motif.search(texte):
                    raise MoteurErreur(f"données : chaîne de type clé/secret bloquée avant envoi ({chemin})")


class Moteur:
    def __init__(self, config=None, journal=None, moteur=None, dossier_factice=None):
        self.config = json.loads((Path(config) if config else CONFIG).read_text(encoding="utf-8"))
        if moteur:
            self.config["moteur"] = moteur
        if dossier_factice:
            self.config["factice"] = {"dossier": str(dossier_factice)}
        if self.config["moteur"] not in ("claude", "factice"):
            raise MoteurErreur(f"moteur inconnu : {self.config['moteur']}")
        self.journal = Path(journal) if journal else JOURNAL
        self.appels = 0
        self.debut = time.monotonic()
        self.cout_usd = 0.0

    @property
    def nom(self):
        return self.config["moteur"]

    def appeler(self, role, consigne_systeme, donnees, schema):
        """Un appel au moteur pour un rôle. Renvoie l'objet JSON validé par `schema`."""
        if self.appels >= self.config["max_appels_par_execution"]:
            raise MoteurErreur(f"plafond d'appels atteint ({self.config['max_appels_par_execution']})")
        restant = self.config["max_duree_execution_s"] - (time.monotonic() - self.debut)
        if restant <= 0:
            raise MoteurErreur(f"plafond de durée atteint ({self.config['max_duree_execution_s']} s)")
        verifier_donnees(donnees, self.config["donnees_autorisees"])
        message = CADRE + json.dumps(donnees, ensure_ascii=False, indent=1, sort_keys=True)
        empreinte = hashlib.sha256((consigne_systeme + "\n" + message).encode()).hexdigest()
        self.appels += 1
        t0 = time.monotonic()
        entree = {"date": datetime.now(timezone.utc).isoformat(timespec="seconds"), "role": role,
                  "moteur": self.nom, "empreinte_prompt": empreinte, "appel": self.appels}
        try:
            if self.nom == "factice":
                brut, cout = self._factice(role), 0.0
            else:
                brut, cout = self._claude(consigne_systeme, message, schema,
                                          min(self.config["timeout_appel_s"], restant))
            ecarts = erreurs(brut, schema)
            if ecarts:
                raise MoteurErreur(f"{role} : réponse hors schéma : {'; '.join(ecarts[:5])}")
        except MoteurErreur as e:
            self._journaliser({**entree, "duree_s": round(time.monotonic() - t0, 2),
                               "statut": "rejet", "erreur": str(e)[:500]})
            raise
        self.cout_usd += cout
        self._journaliser({**entree, "duree_s": round(time.monotonic() - t0, 2), "statut": "ok",
                           "cout_usd": round(cout, 6),
                           "empreinte_reponse": hashlib.sha256(
                               json.dumps(brut, sort_keys=True).encode()).hexdigest()})
        return brut

    def _factice(self, role):
        dossier = Path(self.config["factice"]["dossier"])
        if not dossier.is_absolute():
            dossier = ICI / dossier
        fichier = dossier / f"{role}.json"
        if not fichier.exists():
            raise MoteurErreur(f"moteur factice : pas de réponse enregistrée pour « {role} » ({fichier})")
        try:
            return json.loads(fichier.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            raise MoteurErreur(f"moteur factice : réponse non JSON pour « {role} » : {e}") from None

    def _claude(self, consigne_systeme, message, schema, timeout):
        cmd = ["claude", "-p", "--bare", "--output-format", "json",
               "--json-schema", json.dumps(schema, ensure_ascii=False),
               "--tools", "", "--strict-mcp-config", "--no-session-persistence",
               "--system-prompt", consigne_systeme]
        if self.config.get("modele"):
            cmd += ["--model", self.config["modele"]]
        env = {k: os.environ[k] for k in self.config["environnement_transmis"] if k in os.environ}
        with tempfile.TemporaryDirectory(prefix="moteur-") as vide:
            try:
                p = subprocess.run(cmd, input=message, capture_output=True, text=True,
                                   timeout=timeout, cwd=vide, env=env)
            except FileNotFoundError:
                raise MoteurErreur("moteur claude : commande `claude` introuvable dans le PATH") from None
            except subprocess.TimeoutExpired:
                raise MoteurErreur(f"moteur claude : délai dépassé ({timeout:.0f} s)") from None
        if p.returncode != 0:
            raise MoteurErreur(f"moteur claude : exit {p.returncode} : {(p.stderr or p.stdout)[-300:]}")
        try:
            enveloppe = json.loads(p.stdout)
        except json.JSONDecodeError:
            raise MoteurErreur(f"moteur claude : sortie non JSON : {p.stdout[:200]!r}") from None
        if not isinstance(enveloppe, dict) or enveloppe.get("is_error"):
            raise MoteurErreur(f"moteur claude : erreur signalée : {str(enveloppe)[:300]}")
        if "structured_output" in enveloppe:
            reponse = enveloppe["structured_output"]
        else:
            try:
                reponse = json.loads(enveloppe.get("result", ""))
            except (json.JSONDecodeError, TypeError):
                raise MoteurErreur("moteur claude : réponse sans JSON exploitable") from None
        return reponse, float(enveloppe.get("total_cost_usd") or 0)

    def _journaliser(self, entree):
        self.journal.parent.mkdir(parents=True, exist_ok=True)
        with open(self.journal, "a", encoding="utf-8") as f:
            f.write(json.dumps(entree, ensure_ascii=False) + "\n")
