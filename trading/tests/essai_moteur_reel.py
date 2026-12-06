#!/usr/bin/env python3
"""Sprint 7 : aller-retour RÉEL avec `claude -p` via le point d'appel unique.
Coûte un appel au moteur (quelques centimes). Hors suite automatique : à lancer à la main.
Usage : python3 -I trading/tests/essai_moteur_reel.py
"""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "agents"))
import moteur as m  # noqa: E402

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["avis", "raison"],
          "properties": {"avis": {"type": "string", "enum": ["haussier", "baissier", "neutre"]},
                         "raison": {"type": "string", "maxLength": 300}}}

journal = Path(tempfile.gettempdir()) / "essai_moteur_reel.jsonl"
journal.unlink(missing_ok=True)
mo = m.Moteur(journal=journal)
r = mo.appeler("essai", "Tu es un analyste de marché prudent. Donne ton avis sur BTC à court terme, "
               "avec une raison courte, en une phrase.",
               {"marche": {"BTC/USDT": {"variation_24h_pct": -0.4, "variation_7j_pct": 3.1}}}, SCHEMA)
print("réponse :", json.dumps(r, ensure_ascii=False))
e = json.loads(journal.read_text(encoding="utf-8").splitlines()[-1])
print("journal :", json.dumps(e, ensure_ascii=False))
ok = e["statut"] == "ok" and e["moteur"] == "claude" and r["avis"] in ("haussier", "baissier", "neutre")
journal.unlink()
sys.exit(0 if ok else 1)
