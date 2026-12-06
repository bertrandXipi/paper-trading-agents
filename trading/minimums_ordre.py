#!/usr/bin/env python3
"""Vérifie que la mise d'un bot respecte les minimums d'ordre Binance pour chaque paire.

Lit les règles publiques (exchangeInfo, aucune clé). Reproduit la marge que freqtrade ajoute au
minimum : 5 % + |stoploss| (plafonné à 50 %). Une paire sous le minimum est listée comme à exclure.
Usage : python3 -I trading/minimums_ordre.py [nom_du_bot]   (défaut : cassure-regime) — sortie 0 = conforme.
"""
import json
import os
import ssl
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bots import BOTS, chemin  # noqa: E402

CERTS = "/etc/ssl/cert.pem"
SSL_CTX = ssl.create_default_context(cafile=CERTS if os.path.exists(CERTS) else None)
STOPLOSS = {"CassureRegime": -0.10, "TendanceRsi": -0.10, "ApplicationAgents": -0.10}


def lire(url):
    with urllib.request.urlopen(url, timeout=20, context=SSL_CTX) as r:
        return json.load(r)


def regles(symboles):
    q = urllib.request.quote(json.dumps(symboles, separators=(",", ":")))
    infos = lire("https://api.binance.com/api/v3/exchangeInfo?symbols=" + q)["symbols"]
    prix = {d["symbol"]: float(d["price"])
            for d in lire("https://api.binance.com/api/v3/ticker/price?symbols=" + q)}
    out = {}
    for s in infos:
        f = {x["filterType"]: x for x in s["filters"]}
        notionnel = float((f.get("NOTIONAL") or f.get("MIN_NOTIONAL"))["minNotional"])
        qte = float(f["LOT_SIZE"]["minQty"]) * prix[s["symbol"]]
        out[s["symbol"]] = {"statut": s["status"], "minimum_usdt": max(notionnel, qte)}
    return out


def main():
    nom = sys.argv[1] if len(sys.argv) > 1 else "cassure-regime"
    bot = next(b for b in BOTS if b["nom"] == nom)
    config = json.loads(chemin(bot, "config").read_text(encoding="utf-8"))
    mise, positions = config["stake_amount"], config["max_open_trades"]
    capital = config["dry_run_wallet"]
    marge = min(1 + 0.05 + abs(STOPLOSS.get(bot["strategie"], -0.10)), 1.5)
    paires = config["exchange"]["pair_whitelist"]
    r = regles([p.replace("/", "") for p in paires])
    plafond_ok = mise * positions <= capital
    print(f"{nom} : mise {mise} USDT × {positions} positions = {mise * positions} USDT "
          f"≤ capital {capital} : {'oui' if plafond_ok else 'NON'}")
    exclure = []
    for p in paires:
        x = r[p.replace("/", "")]
        requis = x["minimum_usdt"] * marge
        conforme = x["statut"] == "TRADING" and mise >= requis
        print(f"  {'✓' if conforme else '✗'} {p} : minimum {x['minimum_usdt']:.2f} USDT, "
              f"avec marge freqtrade {requis:.2f} USDT ({x['statut']})")
        if not conforme:
            exclure.append(p)
    print("Paires sous le minimum, à exclure : " + ", ".join(exclure) if exclure
          else "Aucune paire sous le minimum.")
    sys.exit(0 if plafond_ok and not exclure else 1)


if __name__ == "__main__":
    main()
