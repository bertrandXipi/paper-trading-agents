#!/usr/bin/env python3
"""Test négatif des garde-fous : une copie temporaire du bot cassure-regime passée en réel
(dry_run false + clé factice) doit être refusée (exit 1). La copie est supprimée à la fin.
Usage : python3 -I trading/tests/test_garde_fous.py — sortie 0 = test réussi.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

TRADING = Path(__file__).resolve().parent.parent
BOT = TRADING / "bots" / "cassure-regime"


def lancer(config, compose):
    return subprocess.run([sys.executable, "-I", str(TRADING / "garde_fous.py"),
                           "--config", str(config), "--compose", str(compose)],
                          capture_output=True, text=True).returncode


def main():
    ok = True
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        compose = d / "docker-compose.yml"
        compose.write_text((BOT / "docker-compose.yml").read_text(encoding="utf-8"), encoding="utf-8")
        cas = {
            "copie intacte acceptée": ({}, 0),
            "dry_run false + clé refusé": ({"dry_run": False, "key": "CLE-FACTICE-TEST"}, 1),
            "dry_run false seul refusé": ({"dry_run": False}, 1),
            "clé seule refusée": ({"key": "CLE-FACTICE-TEST"}, 1),
            "api_server activé refusé": ({"api_server": {"enabled": True}}, 1),
        }
        for libelle, (modif, attendu) in cas.items():
            c = json.loads((BOT / "user_data" / "config.json").read_text(encoding="utf-8"))
            if "key" in modif:
                c["exchange"]["key"] = modif.pop("key")
            c.update(modif)
            cfg = d / "config.json"
            cfg.write_text(json.dumps(c), encoding="utf-8")
            code = lancer(cfg, compose)
            bon = code == attendu
            ok &= bon
            print(f"{'✓' if bon else '✗'} {libelle} (exit {code}, attendu {attendu})")
        compose.write_text(compose.read_text(encoding="utf-8").replace(
            "    restart:", "    ports:\n      - \"8080:8080\"\n    restart:"), encoding="utf-8")
        code = lancer(BOT / "user_data" / "config.json", compose)
        ok &= code == 1
        print(f"{'✓' if code == 1 else '✗'} port publié refusé (exit {code}, attendu 1)")
    print("copie temporaire supprimée :", not d.exists())
    sys.exit(0 if ok and not d.exists() else 1)


if __name__ == "__main__":
    main()
