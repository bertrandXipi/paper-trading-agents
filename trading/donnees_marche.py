#!/usr/bin/env python3
"""Données de marché pour les agents : indicateurs calculés ici, de façon déterministe, à partir des
bougies 1 h publiques de Binance (aucune clé). Les agents ne reçoivent que ce résumé chiffré.

Usage : python3 -I trading/donnees_marche.py [--sortie F]   (affiche le résumé JSON)
"""
import argparse
import json
import math
import os
import ssl
import statistics
import urllib.request
from datetime import datetime, timezone

CERTS = "/etc/ssl/cert.pem"
SSL_CTX = ssl.create_default_context(cafile=CERTS if os.path.exists(CERTS) else None)


def bougies(paire, limite=1000):
    url = (f"https://api.binance.com/api/v3/klines?symbol={paire.replace('/', '')}"
           f"&interval=1h&limit={limite}")
    with urllib.request.urlopen(url, timeout=20, context=SSL_CTX) as r:
        brut = json.load(r)
    # La dernière bougie est en cours : on ne garde que les bougies closes.
    return [{"t": b[0], "h": float(b[2]), "l": float(b[3]), "c": float(b[4]), "v": float(b[5])}
            for b in brut[:-1]]


def indicateurs(b):
    c = [x["c"] for x in b]
    var = lambda h: round((c[-1] / c[-1 - h] - 1) * 100, 2)  # noqa: E731
    sma = lambda n: sum(c[-n:]) / n  # noqa: E731
    rend = [math.log(c[i] / c[i - 1]) for i in range(len(c) - 24, len(c))]
    haut = max(x["h"] for x in b[-168:])
    bas = min(x["l"] for x in b[-168:])
    vol24 = sum(x["v"] for x in b[-24:])
    vol7 = sum(x["v"] for x in b[-168:]) / 7
    return {
        "prix": c[-1],
        "variation_24h_pct": var(24), "variation_7j_pct": var(168), "variation_30j_pct": var(720),
        "ecart_moyenne_200h_pct": round((c[-1] / sma(200) - 1) * 100, 2),
        "ecart_moyenne_720h_pct": round((c[-1] / sma(720) - 1) * 100, 2),
        "volatilite_24h_pct": round(statistics.pstdev(rend) * math.sqrt(24) * 100, 2),
        "haut_7j": haut, "bas_7j": bas,
        "position_dans_fourchette_7j_pct": round((c[-1] - bas) / (haut - bas) * 100, 1) if haut > bas else 50.0,
        "volume_24h_sur_moyenne_7j": round(vol24 / vol7, 2) if vol7 else None,
    }


def resume(paires):
    data = {p: bougies(p) for p in paires}
    derniere = max(b[-1]["t"] for b in data.values())
    return {
        "source": "Binance, bougies 1 h publiques, indicateurs calculés par trading/donnees_marche.py",
        "derniere_bougie_close_utc": datetime.fromtimestamp(derniere / 1000 + 3600, timezone.utc)
        .isoformat(timespec="minutes"),
        "paires": {p: indicateurs(b) for p, b in data.items()},
    }


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--sortie")
    a.add_argument("--paires", default="BTC/USDT,ETH/USDT,SOL/USDT,BNB/USDT,XRP/USDT,ADA/USDT,LINK/USDT,AVAX/USDT")
    args = a.parse_args()
    r = resume(args.paires.split(","))
    texte = json.dumps(r, ensure_ascii=False, indent=1)
    if args.sortie:
        with open(args.sortie, "w", encoding="utf-8") as f:
            f.write(texte + "\n")
    print(texte)


if __name__ == "__main__":
    main()
