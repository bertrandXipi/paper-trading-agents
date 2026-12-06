#!/usr/bin/env python3
"""Tableau de bord local des bots fictifs et des agents. Bibliothèque standard uniquement.

Lancer :  python3 -I trading/tableau/serveur.py [--port 8792]   → http://127.0.0.1:8792/
Sécurité :
- écoute sur 127.0.0.1 seulement ; en-tête Host non local → 403 ;
- lecture seule (GET/HEAD) sauf POST /api/arret (arrêt d'urgence) : jeton anti-CSRF + Origin local ;
- aucune route pour ouvrir le verrou réel ou lancer un bot ; aucune donnée sensible servie ;
- en-têtes stricts : CSP sans hôte externe, pas d'iframe, pas de cache.
Les chiffres viennent des mêmes fonctions que bilan.py (même calcul).
"""
import argparse
import hmac
import json
import mimetypes
import secrets
import subprocess
import sys
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ICI = Path(__file__).resolve().parent
TRADING = ICI.parent
sys.path.insert(0, str(TRADING))
import arret_urgence  # noqa: E402
import bilan  # noqa: E402
import verrou_reel  # noqa: E402
from bots import BOTS, chemin  # noqa: E402

STATIQUE = ICI / "statique"
DEBATS = TRADING / "sortie" / "agents" / "debats"
JOURNAL_CONTROLE = TRADING / "sortie" / "agents" / "controle.jsonl"
HOTES = {"127.0.0.1", "localhost"}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
       "connect-src 'self'; font-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
CACHE_S = 30  # les cours publics ne sont pas relus plus d'une fois par CACHE_S


class Etat:
    """État partagé du serveur : jeton anti-CSRF, cache des bilans, actions d'arrêt (remplaçables en test)."""

    def __init__(self, arret_fichier=arret_urgence.ETAT, arreter_conteneurs=None, debats=DEBATS,
                 journal=JOURNAL_CONTROLE, racine_verrou=TRADING, source_bots=None):
        self.jeton = secrets.token_urlsafe(32)
        self.arret_fichier = Path(arret_fichier)
        self.arreter_conteneurs = arreter_conteneurs or arreter_conteneurs_bots
        self.debats = Path(debats)
        self.journal = Path(journal)
        self.racine_verrou = racine_verrou
        self.source_bots = source_bots or bots_depuis_bilan
        self._cache = (0.0, None)

    def bots(self):
        t, valeur = self._cache
        if valeur is None or time.monotonic() - t > CACHE_S:
            valeur = self.source_bots()
            self._cache = (time.monotonic(), valeur)
        return valeur


def conteneurs():
    p = subprocess.run(["docker", "ps", "-a", "--format", "{{json .}}"], capture_output=True, text=True, timeout=15)
    out = {}
    for ligne in p.stdout.splitlines():
        try:
            c = json.loads(ligne)
            out[c["Names"]] = {"etat": c.get("State"), "statut": c.get("Status")}
        except (ValueError, KeyError):
            pass
    return out


def bots_depuis_bilan():
    """Un résumé par bot, avec les chiffres calculés par bilan.calculer (mêmes que bilan.md)."""
    maintenant = datetime.now(timezone.utc)
    try:
        docker = conteneurs()
    except (OSError, subprocess.SubprocessError):
        docker = {}
    out = []
    for b in BOTS:
        config = json.loads(chemin(b, "config").read_text(encoding="utf-8"))
        r = {"nom": b["nom"], "titre": b["titre"], "strategie": b["strategie"], "conteneur": b["conteneur"],
             "docker": docker.get(b["conteneur"], {"etat": "absent", "statut": "aucun conteneur"}),
             "dry_run": config.get("dry_run") is True, "capital": config.get("dry_run_wallet"),
             "mise": config.get("stake_amount"), "positions_max": config.get("max_open_trades")}
        try:
            c = bilan.calculer(b, maintenant)
            r.update({
                "depuis": c["ref"]["date"], "jours": round(c["jours"], 1),
                "bot_pct": round(c["bot_pct"], 2), "panier_pct": round(c["panier_pct"], 2),
                "btc_pct": None if c["btc_pct"] is None else round(c["btc_pct"], 2),
                "realise": round(c["realise"], 2), "latent": round(c["latent"], 2),
                "fermes": len(c["fermes"]), "gagnants": c["gagnants"],
                "ouverts": [{"paire": t["pair"], "ouverte": t["open_date"][:16], "prix": t["open_rate"],
                             "cours": c["cours"][t["pair"]], "mise": t["stake_amount"],
                             "pct": round((c["cours"][t["pair"]] / t["open_rate"] - 1) * 100, 2)}
                            for t in c["ouverts"]],
                "derniers": [{"paire": t["pair"], "ouvert": t["open_date"][:16], "ferme": (t["close_date"] or "")[:16],
                              "pct": round((t["close_profit"] or 0) * 100, 2), "motif": t["exit_reason"]}
                             for t in c["fermes"][-10:][::-1]],
            })
        except Exception as e:  # cours indisponibles : on affiche l'état sans chiffres plutôt qu'une erreur
            r["erreur"] = f"chiffres indisponibles ({type(e).__name__})"
        out.append(r)
    return out


def arreter_conteneurs_bots():
    """Arrêt des conteneurs bots (docker stop ; relance à la main par les scripts lancer.sh)."""
    noms = [b["conteneur"] for b in BOTS]
    p = subprocess.run(["docker", "stop", *noms], capture_output=True, text=True, timeout=120)
    return {"commande": "docker stop " + " ".join(noms), "code": p.returncode,
            "sortie": (p.stdout + p.stderr).strip()[-500:]}


def liste_debats(dossier):
    out = []
    for f in sorted(Path(dossier).glob("debat-*.json"), reverse=True):
        if f.name.endswith(".proposition.json"):
            continue
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        p = d.get("proposition", {})
        out.append({"id": d.get("id"), "date": d.get("date"), "moteur": d.get("moteur"), "appels": d.get("appels"),
                    "cout_usd": d.get("cout_usd"), "action": p.get("action"), "paire": p.get("paire"),
                    "mise_usdt": p.get("mise_usdt"), "controle": d.get("controle", {})})
    return out[:200]


def debat(dossier, ident):
    if not ident or not all(c.isalnum() or c == "-" for c in ident):
        return None
    f = Path(dossier) / f"{ident}.json"
    if not f.exists():
        return None
    d = json.loads(f.read_text(encoding="utf-8"))
    d.pop("entrees", None)  # données d'entrée volumineuses : non affichées
    return d


class Gestionnaire(BaseHTTPRequestHandler):
    server_version = "TableauBots/1"
    sys_version = ""
    etat: Etat = None

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.log_date_time_string(), fmt % args))

    def _hote_local(self):
        hote = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
        return hote in HOTES

    def _envoyer(self, code, corps, type_="application/json; charset=utf-8", entetes=None):
        if isinstance(corps, (dict, list)):
            corps = json.dumps(corps, ensure_ascii=False).encode()
        elif isinstance(corps, str):
            corps = corps.encode()
        self.send_response(code)
        self.send_header("Content-Type", type_)
        self.send_header("Content-Length", str(len(corps)))
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        for k, v in (entetes or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(corps)

    def _refus(self, code, message):
        self._envoyer(code, {"erreur": message})

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self._hote_local():
            return self._refus(403, "hôte non local")
        chemin_url = urlparse(self.path).path
        e = self.etat
        if chemin_url == "/api/sante":
            return self._envoyer(200, {"ok": True})
        if chemin_url == "/api/etat":
            ouvert, motifs, info = verrou_reel.evaluer(e.racine_verrou)
            return self._envoyer(200, {
                "genere": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "arret": arret_urgence.lire(e.arret_fichier), "jeton": e.jeton,
                "verrou": {"ouvert": ouvert, "motifs": motifs, "gagnantes": info.get("gagnantes", [])}})
        if chemin_url == "/api/bots":
            return self._envoyer(200, e.bots())
        if chemin_url == "/api/debats":
            return self._envoyer(200, liste_debats(e.debats))
        if chemin_url.startswith("/api/debats/"):
            d = debat(e.debats, chemin_url.rsplit("/", 1)[-1])
            return self._envoyer(200, d) if d else self._refus(404, "débat introuvable")
        pages = {"/": "index.html", "/debats": "debats.html", "/debat": "debat.html"}
        nom = pages.get(chemin_url) or chemin_url.lstrip("/")
        f = (STATIQUE / nom).resolve()
        if f.is_file() and f.is_relative_to(STATIQUE.resolve()):
            type_ = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            if type_.startswith("text/") or type_ in ("application/javascript",):
                type_ += "; charset=utf-8"
            return self._envoyer(200, f.read_bytes(), type_)
        return self._refus(404, "introuvable")

    def do_POST(self):
        if not self._hote_local():
            return self._refus(403, "hôte non local")
        if urlparse(self.path).path != "/api/arret":
            return self._refus(405, "méthode non autorisée")
        origine = self.headers.get("Origin")
        if origine is not None and urlparse(origine).hostname not in HOTES:
            return self._refus(403, "origine non locale")
        if origine is None and self.headers.get("Sec-Fetch-Site") not in (None, "same-origin"):
            return self._refus(403, "requête inter-sites")
        jeton = self.headers.get("X-Jeton") or ""
        if not hmac.compare_digest(jeton, self.etat.jeton):
            return self._refus(403, "jeton anti-CSRF absent ou invalide")
        try:
            n = min(int(self.headers.get("Content-Length") or 0), 4096)
            corps = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self._refus(400, "corps illisible")
        if corps.get("confirmation") != "ARRÊTER":
            return self._refus(400, "confirmation manquante")
        e = arret_urgence.poser("bouton d'arrêt du tableau de bord", par="tableau de bord",
                                fichier=self.etat.arret_fichier)
        resultat = self.etat.arreter_conteneurs()
        self.etat._cache = (0.0, None)
        return self._envoyer(200, {"arret": e, "conteneurs": resultat})

    def _non_autorise(self):
        if not self._hote_local():
            return self._refus(403, "hôte non local")
        self._refus(405, "méthode non autorisée")

    do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_TRACE = do_CONNECT = _non_autorise


def creer_serveur(port=8792, etat=None):
    Gestionnaire.etat = etat or Etat()
    return ThreadingHTTPServer(("127.0.0.1", port), Gestionnaire)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--port", type=int, default=8792)
    args = a.parse_args()
    try:
        s = creer_serveur(args.port)
    except OSError:
        sys.exit(f"Port {args.port} déjà occupé par un autre programme : relancer avec --port <autre>.")
    print(f"Tableau de bord : http://127.0.0.1:{args.port}/  (Ctrl+C pour arrêter)")
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
