#!/usr/bin/env python3
"""Génère les 3 pages HTML du tableau de bord à partir d'un seul gabarit (bandeau commun).
Usage : python3 -I trading/tableau/generer_pages.py   (à relancer après modification du gabarit)
"""
from pathlib import Path

ICI = Path(__file__).resolve().parent
SORTIE = ICI / "statique"

GABARIT = """<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{titre}</title>
<link rel="stylesheet" href="/style.css">
<script src="/app.js" defer></script>
</head>
<body data-page="{page}">
<div class="page">
  <header class="pupitre">
    <div>
      <h1>Pupitre des bots</h1>
      <nav aria-label="Pages">
        <a href="/"{cur_accueil}>Bots</a>
        <a href="/debats"{cur_debats}>Débats des agents</a>
      </nav>
    </div>
    <div class="voyants">
      <span class="pastille ok" id="verrou-badge">Réel : …</span>
      <div class="arret">
        <button type="button" class="arret-bouton" id="arret-bouton" aria-controls="arret-confirmation">
          <span>Arrêt d'urgence</span>
        </button>
      </div>
    </div>
  </header>
  <div id="etat-arret" aria-live="assertive"></div>
  <section class="confirmation" id="arret-confirmation" hidden aria-labelledby="arret-titre">
    <p id="arret-titre"><strong>Arrêter tous les bots ?</strong> L'arrêt d'urgence est posé (plus aucune proposition
      acceptée, aucun débat ne démarre) et les conteneurs des bots sont arrêtés. La levée se fait en ligne de commande.</p>
    <div class="actions">
      <button type="button" class="btn danger" id="arret-confirmer">Oui, tout arrêter</button>
      <button type="button" class="btn" id="arret-annuler">Annuler</button>
    </div>
  </section>
  <p class="note" id="arret-statut" aria-live="polite"></p>
  <p class="bandeau-fictif"><strong>Argent fictif uniquement.</strong> Les décisions des agents IA ne sont pas
    validées statistiquement : leurs débats ne peuvent pas être rejoués sur l'historique (walk-forward).
    Le passage en réel reste verrouillé tant qu'une stratégie ne remplit pas les 5 critères et sans accord de Bertrand.</p>
{contenu}
</div>
</body>
</html>
"""

PAGES = {
    "index.html": ("Pupitre des bots", "accueil", """  <section class="verrou" id="verrou-detail" aria-live="polite"></section>
  <h2 class="section-titre">Bots en argent fictif</h2>
  <div class="bots" id="bots"><p class="vide">Chargement des bots…</p></div>
  <h2 class="section-titre">Derniers débats des agents</h2>
  <div id="debats-recents"><p class="vide">Chargement…</p></div>"""),
    "debats.html": ("Débats des agents — Pupitre des bots", "debats", """  <h2 class="section-titre">Débats des agents</h2>
  <div id="debats"><p class="vide">Chargement…</p></div>"""),
    "debat.html": ("Débat — Pupitre des bots", "debat", """  <p><a href="/debats">← Tous les débats</a></p>
  <div id="debat" class="messages"><p class="vide">Chargement…</p></div>"""),
}

for nom, (titre, page, contenu) in PAGES.items():
    (SORTIE / nom).write_text(GABARIT.format(
        titre=titre, page=page, contenu=contenu,
        cur_accueil=' aria-current="page"' if page == "accueil" else "",
        cur_debats=' aria-current="page"' if page in ("debats", "debat") else ""), encoding="utf-8")
    print("écrit", nom)
