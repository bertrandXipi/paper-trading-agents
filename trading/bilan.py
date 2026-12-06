#!/usr/bin/env python3
"""Bilan des bots en argent fictif, chacun comparé à la simple détention depuis son démarrage.

Lit chaque base de bot en lecture seule et les cours publics Binance (aucune clé).
Au premier lancement pour un bot, fige ses cours de référence (fichier `reference` du registre).
Usage : python3 -I trading/bilan.py
"""
import json
import os
import sqlite3
import ssl
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))
from bots import BOTS, chemin  # noqa: E402

BILAN = ICI / "sortie" / "bilan.md"
# Le Python de python.org sur macOS n'embarque pas de certificats : on prend ceux du système.
CERTS_SYSTEME = "/etc/ssl/cert.pem"
SSL_CTX = ssl.create_default_context(
    cafile=CERTS_SYSTEME if os.path.exists(CERTS_SYSTEME) else None)


def cours_actuels(paires):
    symboles = json.dumps([p.replace("/", "") for p in paires], separators=(",", ":"))
    url = "https://api.binance.com/api/v3/ticker/price?symbols=" + urllib.request.quote(symboles)
    with urllib.request.urlopen(url, timeout=20, context=SSL_CTX) as r:
        prix = {d["symbol"]: float(d["price"]) for d in json.load(r)}
    return {p: prix[p.replace("/", "")] for p in paires}


def charger_reference(fichier, config, maintenant, cours):
    if fichier.exists():
        return json.loads(fichier.read_text(encoding="utf-8"))
    ref = {"date": maintenant.isoformat(timespec="minutes"),
           "capital": config["dry_run_wallet"], "cours": cours}
    fichier.parent.mkdir(exist_ok=True)
    fichier.write_text(json.dumps(ref, indent=1), encoding="utf-8")
    return ref


def lire_trades(base):
    if not base.exists():
        return []
    con = sqlite3.connect(f"file:{base}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute("SELECT * FROM trades ORDER BY open_date")]
    except sqlite3.OperationalError:  # base créée mais tables pas encore écrites
        return []
    finally:
        con.close()


def calculer(bot, maintenant):
    """Chiffres d'un bot : même calcul pour le bilan Markdown et le tableau de bord."""
    config = json.loads(chemin(bot, "config").read_text(encoding="utf-8"))
    if config.get("dry_run") is not True:
        sys.exit(f"{bot['nom']} : dry_run n'est pas vrai : bilan refusé.")
    paires = config["exchange"]["pair_whitelist"]
    cours = cours_actuels(paires)
    ref = charger_reference(chemin(bot, "reference"), config, maintenant, cours)
    capital = ref["capital"]

    trades = lire_trades(chemin(bot, "base"))
    fermes = [t for t in trades if not t["is_open"]]
    ouverts = [t for t in trades if t["is_open"]]
    realise = sum(t["close_profit_abs"] or 0 for t in fermes)
    latent = sum((cours[t["pair"]] - t["open_rate"]) * t["amount"] for t in ouverts)
    variations = {p: (cours[p] / ref["cours"][p] - 1) * 100 for p in paires if p in ref["cours"]}
    return {
        "bot": bot, "ref": ref, "capital": capital, "cours": cours,
        "fermes": fermes, "ouverts": ouverts, "realise": realise, "latent": latent,
        "bot_pct": (realise + latent) / capital * 100,
        "gagnants": sum(1 for t in fermes if (t["close_profit_abs"] or 0) > 0),
        "panier_pct": sum(variations.values()) / len(variations),
        "btc_pct": variations.get("BTC/USDT"),
        "jours": (maintenant - datetime.fromisoformat(ref["date"])).total_seconds() / 86400,
    }


def section(c):
    l = [f"## {c['bot']['titre']}", "",
         f"Démarrage de référence : {c['ref']['date'][:16].replace('T', ' ')} UTC "
         f"({c['jours']:.1f} jours). Capital fictif : {c['capital']} USDT. Argent réel engagé : 0.", "",
         "| | résultat |", "|---|---|",
         f"| Bot (réalisé + latent) | {c['bot_pct']:+.2f} % ({c['realise'] + c['latent']:+.2f} USDT) |",
         f"| Détention du panier (8 paires à parts égales) | {c['panier_pct']:+.2f} % |"]
    if c["btc_pct"] is not None:
        l.append(f"| Détention de BTC seul | {c['btc_pct']:+.2f} % |")
    l += ["", f"Trades : {len(c['fermes'])} fermés ({c['gagnants']} gagnants), {len(c['ouverts'])} ouverts. "
          f"Réalisé {c['realise']:+.2f} USDT, latent {c['latent']:+.2f} USDT.", ""]
    if c["jours"] < 28:
        l += ["⚠ Moins de 4 semaines de recul : aucune conclusion à tirer pour l'instant.", ""]
    if c["fermes"]:
        l += ["### Derniers trades fermés", "", "| paire | ouvert | fermé | résultat | motif |",
              "|---|---|---|---|---|"]
        for t in c["fermes"][-15:]:
            l.append(f"| {t['pair']} | {t['open_date'][:16]} | {t['close_date'][:16]} "
                     f"| {t['close_profit'] * 100:+.2f} % | {t['exit_reason']} |")
        l.append("")
    if c["ouverts"]:
        l += ["### Positions ouvertes", "", "| paire | ouverte le | prix d'entrée | cours | latent |",
              "|---|---|---|---|---|"]
        for t in c["ouverts"]:
            cours = c["cours"][t["pair"]]
            l.append(f"| {t['pair']} | {t['open_date'][:16]} | {t['open_rate']:g} "
                     f"| {cours:g} | {(cours / t['open_rate'] - 1) * 100:+.2f} % |")
        l.append("")
    return l


def main():
    maintenant = datetime.now(timezone.utc)
    l = [f"# Bilan des bots fictifs — {maintenant:%d/%m/%Y %H:%M} UTC", ""]
    for bot in BOTS:
        c = calculer(bot, maintenant)
        l += section(c)
        print(f"{bot['nom']} : bot {c['bot_pct']:+.2f} % / panier {c['panier_pct']:+.2f} % "
              f"({len(c['fermes']) + len(c['ouverts'])} trades, {c['jours']:.1f} j)")
    BILAN.write_text("\n".join(l), encoding="utf-8")
    print("bilan.md écrit")


if __name__ == "__main__":
    main()
