"""Analyse de la marche avant — tourne DANS le conteneur freqtrade (pandas, numpy).

Lit /freqtrade/sortie/walkforward_runs.json, met bout à bout les fenêtres de test de chaque
stratégie et de la détention, applique les 5 critères fixés dans README.md, écrit le rapport.
"""
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

UD = Path("/freqtrade/user_data")
SORTIE = Path("/freqtrade/sortie")
RUNS = json.loads((SORTIE / "walkforward_runs.json").read_text())
CONFIG = json.loads((UD / "config.json").read_text())
PAIRES = CONFIG["exchange"]["pair_whitelist"]
CAPITAL = 1000.0
HEURES_AN = 24 * 365.25
FENETRES_MIN = 6
PROBA_MIN = 0.90


def date(sec):
    return pd.Timestamp(sec, unit="s", tz="UTC")


def lire_backtest(nom, fichier):
    with zipfile.ZipFile(UD / "backtest_results" / fichier) as z:
        noms = z.namelist()
        stats = json.loads(z.read(next(n for n in noms if n.endswith(".json")
                                       and not n.endswith("_config.json"))))["strategy"][nom]
        with z.open(next(n for n in noms if n.endswith(f"{nom}_wallet.feather"))) as w:
            wallet = pd.read_feather(w)
    equity = wallet.groupby("date")["total_quote"].sum().sort_index()
    return stats, equity


def detention(debut, fin):
    """Panier à parts égales acheté au premier cours de la fenêtre, conservé jusqu'au bout."""
    series = []
    for p in PAIRES:
        df = pd.read_feather(UD / "data" / "binance" / f"{p.replace('/', '_')}-1h.feather")
        s = df.set_index("date")["close"].loc[debut:fin]
        if len(s):
            series.append(s / s.iloc[0])
    return pd.concat(series, axis=1).ffill().mean(axis=1)


def mesures(courbe):
    total = courbe.iloc[-1] / courbe.iloc[0] - 1
    annees = (courbe.index[-1] - courbe.index[0]).total_seconds() / 3600 / HEURES_AN
    cagr = (1 + total) ** (1 / annees) - 1 if total > -1 else -1.0
    perte_max = float((1 - courbe / courbe.cummax()).max())
    return {"resultat": total * 100, "cagr": cagr * 100, "perte_max": perte_max * 100,
            "calmar": cagr / perte_max if perte_max > 0 else float("inf")}


def chainer(morceaux):
    """Met des courbes bout à bout : chaque morceau repart du niveau final du précédent."""
    niveau, parts = 1.0, []
    for m in morceaux:
        m = m / m.iloc[0] * niveau
        parts.append(m)
        niveau = m.iloc[-1]
    return pd.concat(parts)


def main():
    fenetres = RUNS["fenetres"]
    det_morceaux, det_par_fenetre = [], {}
    for f in fenetres:
        d = detention(date(f["test"][0]), date(f["test"][1]))
        det_morceaux.append(d)
        det_par_fenetre[f["nom"]] = (d.iloc[-1] - 1) * 100
    det = mesures(chainer(det_morceaux))

    resultats = []
    for nom, par_fenetre in RUNS["backtests"].items():
        morceaux, trades, fins = [], [], []
        lignes = {}
        for f in fenetres:
            stats, equity = lire_backtest(nom, par_fenetre[f["nom"]])
            morceaux.append(equity)
            for t in stats["trades"]:
                trades.append({"fenetre": f["nom"], "profit_abs": t["profit_abs"],
                               "profit_ratio": t["profit_ratio"], "paire": t["pair"]})
            fins.append(CAPITAL * (1 + stats["profit_total"]))
            lignes[f["nom"]] = {"resultat": stats["profit_total"] * 100,
                                "trades": stats["total_trades"],
                                "detention": det_par_fenetre[f["nom"]]}
        m = mesures(chainer(morceaux))

        # Sans les 3 meilleurs trades : on retire leur gain du capital final de leur fenêtre.
        tdf = pd.DataFrame(trades)
        fins_sans = dict(zip([f["nom"] for f in fenetres], fins))
        for _, t in tdf.nlargest(3, "profit_abs").iterrows():
            fins_sans[t["fenetre"]] -= t["profit_abs"]
        sans_top3 = (np.prod([v / CAPITAL for v in fins_sans.values()]) - 1) * 100

        # Bootstrap des trades hors échantillon : proba que le gain moyen par trade soit > 0.
        rng = np.random.default_rng(42)
        r = tdf["profit_ratio"].to_numpy()
        tirages = rng.choice(r, size=(10_000, len(r)), replace=True).mean(axis=1)
        proba = float((tirages > 0).mean())

        positives = sum(1 for v in lignes.values() if v["resultat"] > 0)
        criteres = {
            "1_resultat_positif": m["resultat"] > 0,
            "2_calmar_superieur_detention": m["calmar"] > det["calmar"],
            f"3_au_moins_{FENETRES_MIN}_fenetres_positives": positives >= FENETRES_MIN,
            f"4_bootstrap_{int(PROBA_MIN * 100)}pct": proba >= PROBA_MIN,
            "5_positif_sans_3_meilleurs_trades": sans_top3 > 0,
        }
        criteres = {k: bool(v) for k, v in criteres.items()}  # numpy.bool_ n'est pas sérialisable
        resultats.append({"strategie": nom, **m, "trades": len(r), "fenetres_positives": positives,
                          "sans_top3": sans_top3, "proba_bootstrap": proba,
                          "par_fenetre": lignes, "criteres": criteres,
                          "gagnante": all(criteres.values())})

    rapport = {"genere": datetime.now(timezone.utc).isoformat(timespec="minutes"),
               "detention": det, "detention_par_fenetre": det_par_fenetre,
               "strategies": resultats}
    (SORTIE / "walkforward.json").write_text(json.dumps(rapport, indent=1, ensure_ascii=False))
    ecrire_md(rapport, fenetres)
    gagnantes = [x["strategie"] for x in resultats if x["gagnante"]]
    print(f"Détention : {det['resultat']:+.1f} %, perte max {det['perte_max']:.1f} %, Calmar {det['calmar']:.2f}")
    for x in resultats:
        print(f"{x['strategie']:16} {x['resultat']:+8.1f} %  perte max {x['perte_max']:5.1f} %  "
              f"Calmar {x['calmar']:.2f}  → {'GAGNANTE' if x['gagnante'] else 'non'}")
    print("Gagnante(s) : " + (", ".join(gagnantes) if gagnantes else "aucune"))


def ecrire_md(rap, fenetres):
    det = rap["detention"]
    oui = lambda b: "✓" if b else "✗"
    l = ["# Validation en marche avant (walk-forward)", "",
         f"Généré le {rap['genere'][:16].replace('T', ' ')} UTC. Réglage sur les 12 mois précédant chaque "
         "fenêtre, test sur 6 mois jamais vus, fenêtres mises bout à bout de 2022-01 à 2026-10.",
         "Capital fictif 1000 USDT, 8 positions de 1/8 réinvesties, frais Binance 0,1 % par ordre. "
         "Détention : panier des 8 paires à parts égales, sans frais.", "",
         "## Courbe hors échantillon, fenêtres mises bout à bout", "",
         "| | résultat | rendement/an | perte max | Calmar | trades | fenêtres > 0 | sans 3 meilleurs | bootstrap P(gain>0) | verdict |",
         "|---|---|---|---|---|---|---|---|---|---|",
         f"| **Détention** | {det['resultat']:+.1f} % | {det['cagr']:+.1f} % | {det['perte_max']:.1f} % "
         f"| {det['calmar']:.2f} | — | {sum(1 for v in rap['detention_par_fenetre'].values() if v > 0)}/10 | — | — | référence |"]
    for x in sorted(rap["strategies"], key=lambda x: -x["calmar"]):
        l.append(f"| {x['strategie']} | {x['resultat']:+.1f} % | {x['cagr']:+.1f} % | {x['perte_max']:.1f} % "
                 f"| {x['calmar']:.2f} | {x['trades']} | {x['fenetres_positives']}/10 | {x['sans_top3']:+.1f} % "
                 f"| {x['proba_bootstrap'] * 100:.0f} % | {'**GAGNANTE**' if x['gagnante'] else 'non'} |")
    l += ["", "## Les 5 critères (fixés avant les résultats)", "",
          "| stratégie | 1 résultat > 0 | 2 Calmar > détention | 3 ≥ 6 fenêtres > 0 | 4 bootstrap ≥ 90 % | 5 > 0 sans 3 meilleurs |",
          "|---|---|---|---|---|---|"]
    for x in rap["strategies"]:
        c = list(x["criteres"].values())
        l.append(f"| {x['strategie']} | " + " | ".join(oui(b) for b in c) + " |")
    l += ["", "## Fenêtre par fenêtre (résultat de la fenêtre de test)", "",
          "| fenêtre | détention | " + " | ".join(x["strategie"] for x in rap["strategies"]) + " |",
          "|---|---|" + "---|" * len(rap["strategies"])]
    for f in fenetres:
        n = f["nom"]
        l.append(f"| {n} | {rap['detention_par_fenetre'][n]:+.1f} % | " + " | ".join(
            f"{x['par_fenetre'][n]['resultat']:+.1f} % ({x['par_fenetre'][n]['trades']})"
            for x in rap["strategies"]) + " |")
    gagnantes = [x["strategie"] for x in rap["strategies"] if x["gagnante"]]
    l += ["", "Entre parenthèses : nombre de trades.", "", "## Conclusion", "",
          (f"Gagnante(s) selon les 5 critères : **{', '.join(gagnantes)}**. Étape suivante : 3 mois "
           "d'incubation en argent fictif dans le bot, sans argent réel." if gagnantes else
           "**Aucune stratégie ne remplit les 5 critères.** On ne les retouche pas pour les faire passer : "
           "il faut une autre idée, testée avec la même méthode."), ""]
    (SORTIE / "walkforward.md").write_text("\n".join(l), encoding="utf-8")


if __name__ == "__main__":
    main()
