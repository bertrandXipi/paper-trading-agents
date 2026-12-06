#!/usr/bin/env python3
"""Refuse toute config qui pourrait trader en réel ou exposer un bot. Sortie 0 = sûr.

Sans argument : contrôle tous les bots du registre (bots.py).
Avec --config C --compose D : contrôle une seule paire de fichiers (tests sur copie).
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bots import BOTS, IMAGE, chemin  # noqa: E402


def controler(config_path, compose_path):
    config = json.loads(Path(config_path).read_text(encoding="utf-8"))
    compose = Path(compose_path).read_text(encoding="utf-8")
    ex = config.get("exchange", {})
    return {
        "dry_run est vrai": config.get("dry_run") is True,
        "aucune clé de plateforme": not any(ex.get(c) for c in (
            "key", "secret", "password", "uid", "walletAddress", "privateKey")),
        "telegram désactivé": not config.get("telegram", {}).get("enabled"),
        "api_server désactivé": not config.get("api_server", {}).get("enabled"),
        "aucun port publié par le conteneur": "ports:" not in compose,
        "image freqtrade épinglée (2026.9)": IMAGE in compose and ":latest" not in compose,
    }


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--config")
    a.add_argument("--compose")
    args = a.parse_args()
    if args.config or args.compose:
        cibles = [("copie", args.config, args.compose)]
    else:
        cibles = [(b["nom"], chemin(b, "config"), chemin(b, "compose")) for b in BOTS]
    tout_ok = True
    for nom, cfg, comp in cibles:
        print(f"[{nom}]")
        for libelle, ok in controler(cfg, comp).items():
            print(("  ✓ " if ok else "  ✗ ") + libelle)
            tout_ok &= ok
    sys.exit(0 if tout_ok else 1)


if __name__ == "__main__":
    main()
