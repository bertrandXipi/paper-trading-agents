"""Registre des bots en argent fictif : une entrée par bot, lue par garde_fous, bilan, invariants.

Chemins relatifs au dossier trading/. Ajouter un bot = ajouter une entrée ici.
"""
from pathlib import Path

ICI = Path(__file__).resolve().parent

BOTS = [
    {
        "nom": "freqtrade-fictif",
        "titre": "TendanceRsi (bot d'origine, 1000 USDT)",
        "strategie": "TendanceRsi",
        "conteneur": "freqtrade-fictif",
        "projet_compose": "trading",
        "compose": "docker-compose.yml",
        "config": "user_data/config.json",
        "base": "user_data/tradesv3.dryrun.sqlite",
        "reference": "sortie/reference.json",
    },
    {
        "nom": "cassure-regime",
        "titre": "CassureRegime (incubation, 50 USDT, mises comme en réel)",
        "strategie": "CassureRegime",
        "conteneur": "freqtrade-cassure-regime",
        "projet_compose": "trading-cassure-regime",
        "compose": "bots/cassure-regime/docker-compose.yml",
        "config": "bots/cassure-regime/user_data/config.json",
        "base": "bots/cassure-regime/user_data/tradesv3.dryrun.sqlite",
        "reference": "sortie/reference_cassure-regime.json",
    },
    {
        "nom": "agents",
        "titre": "Agents IA (50 USDT, propositions acceptées par le contrôle uniquement)",
        "strategie": "ApplicationAgents",
        "conteneur": "freqtrade-agents",
        "projet_compose": "trading-agents",
        "compose": "bots/agents/docker-compose.yml",
        "config": "bots/agents/user_data/config.json",
        "base": "bots/agents/user_data/tradesv3.dryrun.sqlite",
        "reference": "sortie/reference_agents.json",
    },
]

# Image freqtrade 2026.9, épinglée par empreinte : tout conteneur freqtrade doit l'utiliser.
IMAGE = "freqtradeorg/freqtrade@sha256:9d67afb8eb5f4e1210f4fb067efcbd5e005bd4f1c27f6f3888b8b9fc7f9b5199"


def chemin(bot, cle):
    return ICI / bot[cle]
