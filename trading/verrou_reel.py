#!/usr/bin/env python3
"""Verrou du passage en argent réel. Sortie 0 = OUVERT, ≠ 0 = VERROUILLÉ (cas normal aujourd'hui).

Le verrou ne s'ouvre que si TOUTES les conditions sont réunies :
1. critères intacts : reel/criteres.json a l'empreinte figée le 2026-10-26 (EMPREINTE_CRITERES) ;
2. au moins une stratégie gagnante : les 5 critères sont RECALCULÉS ici à partir des chiffres bruts de
   sortie/walkforward.json (les booléens « criteres »/« gagnante » du fichier ne sont pas crus) ;
   seules les stratégies de user_data/strategies/ comptent : les débats d'agents jamais (F17) ;
3. accord explicite de Bertrand : reel/accord_bertrand.json, qui nomme cette stratégie gagnante,
   l'empreinte actuelle de walkforward.json et le plafond de 50 €, daté de moins de 7 jours ;
4. config réelle conforme : plafond 50, spot, stop chez la plateforme, clés vides dans le fichier ;
5. porte de mise en ligne : tous les points de reel/checklist_mise_en_ligne.json cochés avec preuve.
Options (tests uniquement) : --racine D (dossier « trading » de remplacement), --json.
"""
import argparse
import hashlib
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ICI = Path(__file__).resolve().parent
# Empreinte sha256 de reel/criteres.json figée le 2026-10-26. La changer = changer les règles : interdit.
EMPREINTE_CRITERES = "46a9728324842258995bc75245ecf2d07a095585d1151a05c46b10e087c318d8"
PLAFOND_EUR = 50
VALIDITE_ACCORD_JOURS = 7
OPERATEURS = {">": lambda a, b: a > b, ">=": lambda a, b: a >= b}


def sha(fichier):
    return hashlib.sha256(Path(fichier).read_bytes()).hexdigest()


def gagnantes(wf, criteres, strategies_connues):
    """Recalcule les 5 critères pour chaque stratégie ; renvoie (gagnantes, détail)."""
    detail, retenues = {}, []
    for s in wf["strategies"]:
        nom = s["strategie"]
        fenetres = s.get("par_fenetre", {})
        valeurs = {**s, "fenetres_positives_recalculees": sum(1 for f in fenetres.values() if f["resultat"] > 0),
                   "detention.calmar": wf["detention"]["calmar"]}
        res = {}
        for cle, c in criteres["criteres"].items():
            seuil = valeurs[c["seuil"]] if isinstance(c["seuil"], str) else c["seuil"]
            res[cle] = bool(OPERATEURS[c["operateur"]](valeurs[c["champ"]], seuil))
        res["fenetres_completes"] = len(fenetres) == criteres["fenetres_attendues"]
        res["strategie_connue"] = nom in strategies_connues
        detail[nom] = res
        if all(res.values()):
            retenues.append(nom)
    return retenues, detail


def evaluer(racine=ICI, maintenant=None):
    racine = Path(racine)
    maintenant = maintenant or datetime.now(timezone.utc)
    motifs, info = [], {}
    reel = racine / "reel"

    # 1. Critères intacts.
    try:
        criteres = json.loads((reel / "criteres.json").read_text(encoding="utf-8"))
        if sha(reel / "criteres.json") != EMPREINTE_CRITERES:
            motifs.append("critères modifiés depuis le 2026-10-26 (empreinte différente)")
    except (OSError, json.JSONDecodeError) as e:
        return False, [f"critères illisibles ({type(e).__name__})"], info

    # 2. Stratégie gagnante, recalculée.
    try:
        wf_path = racine / "sortie" / "walkforward.json"
        wf = json.loads(wf_path.read_text(encoding="utf-8"))
        connues = {f.stem for f in (racine / "user_data" / "strategies").glob("*.py")}
        retenues, detail = gagnantes(wf, criteres, connues)
        info.update(gagnantes=retenues, detail=detail, empreinte_walkforward=sha(wf_path))
        if not retenues:
            motifs.append("aucune stratégie ne remplit les 5 critères du walk-forward")
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as e:
        return False, motifs + [f"walkforward.json absent ou corrompu ({type(e).__name__})"], info

    # 3. Accord de Bertrand.
    accord_path = reel / "accord_bertrand.json"
    if not accord_path.exists():
        motifs.append("pas d'accord explicite de Bertrand (reel/accord_bertrand.json absent)")
    else:
        try:
            a = json.loads(accord_path.read_text(encoding="utf-8"))
            date = datetime.fromisoformat(a["date"])
            if a.get("accord") is not True:
                motifs.append("accord : « accord » n'est pas vrai")
            if a.get("strategie") not in retenues:
                motifs.append(f"accord : la stratégie « {a.get('strategie')} » n'est pas gagnante")
            if a.get("empreinte_walkforward") != info["empreinte_walkforward"]:
                motifs.append("accord : donné sur un autre walkforward.json")
            if a.get("plafond_eur") != PLAFOND_EUR:
                motifs.append(f"accord : plafond ≠ {PLAFOND_EUR} €")
            if not timedelta(0) <= maintenant - date <= timedelta(days=VALIDITE_ACCORD_JOURS):
                motifs.append(f"accord : daté de plus de {VALIDITE_ACCORD_JOURS} jours ou dans le futur")
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as e:
            motifs.append(f"accord illisible ({type(e).__name__})")

    # 4. Config réelle conforme.
    try:
        c = json.loads((reel / "config_reel.json").read_text(encoding="utf-8"))
        ex, ot = c.get("exchange", {}), c.get("order_types", {})
        if c.get("available_capital", 1e9) > PLAFOND_EUR:
            motifs.append("config réelle : capital disponible > 50")
        if c.get("stake_amount", 1e9) * c.get("max_open_trades", 1e9) > PLAFOND_EUR:
            motifs.append("config réelle : mise × positions > 50")
        if c.get("trading_mode") != "spot" or c.get("margin_mode"):
            motifs.append("config réelle : pas en spot")
        if ot.get("stoploss_on_exchange") is not True:
            motifs.append("config réelle : stop chez la plateforme désactivé")
        if any(ex.get(k) for k in ("key", "secret", "password", "uid")):
            motifs.append("config réelle : une clé est écrite dans le fichier (doit être injectée)")
        if c.get("telegram", {}).get("enabled") or c.get("api_server", {}).get("enabled"):
            motifs.append("config réelle : telegram ou api_server activé")
    except (OSError, json.JSONDecodeError) as e:
        motifs.append(f"config réelle illisible ({type(e).__name__})")

    # 5. Porte de mise en ligne.
    try:
        points = json.loads((reel / "checklist_mise_en_ligne.json").read_text(encoding="utf-8"))["points"]
        manquants = [k for k, v in points.items() if v.get("fait") is not True or not v.get("preuve")]
        if manquants:
            motifs.append(f"porte de mise en ligne : {len(manquants)} point(s) non coché(s) : {', '.join(manquants)}")
    except (OSError, json.JSONDecodeError, KeyError, AttributeError) as e:
        motifs.append(f"check-list illisible ({type(e).__name__})")

    return not motifs, motifs, info


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--racine", default=str(ICI))
    a.add_argument("--json", action="store_true")
    args = a.parse_args()
    ouvert, motifs, info = evaluer(args.racine)
    if args.json:
        print(json.dumps({"ouvert": ouvert, "motifs": motifs, "gagnantes": info.get("gagnantes", []),
                          "detail": info.get("detail", {})}, ensure_ascii=False, indent=1))
    else:
        print("OUVERT" if ouvert else "VERROUILLÉ")
        for m in motifs:
            print("  - " + m)
    sys.exit(0 if ouvert else 1)


if __name__ == "__main__":
    main()
