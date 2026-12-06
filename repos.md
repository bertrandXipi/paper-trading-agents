# Dépôts suivis — finance + IA

Source : tweet de @gusik4ever du 24/10/2026 (https://x.com/gusik4ever/status/2114001885413716163),
fiche `fiches-veille/fiches/2026-10/2026-10-25-tweet-de-gusik4ever-…md`.
Seuls les 13 dépôts cités dans la fiche figurent ici ; propriétaire résolu via l'API GitHub le 25/10/2026.

Ce tableau est lu par `veille.py` : une ligne = un dépôt. Colonnes éditables à la main :
`pertinence` (1 = faible, 3 = forte pour Xipirons) et `piste d'usage`.

| dépôt | vérification | pertinence | piste d'usage |
|---|---|---|---|
| mvanhorn/last30days-skill | nom + description identiques au tweet | 3 | Outil interne : brancher sur `fiches-veille` pour enrichir chaque sujet avec Reddit / X / YouTube / HN des 30 derniers jours. |
| ZhuLinsen/daily_stock_analysis | nom + description identiques au tweet | 3 | Script : reprendre le schéma « rapport LLM quotidien + push Discord/Telegram » pour un bilan quotidien de boutique (ventes, stock, erreurs). |
| TauricResearch/TradingAgents | nom + ~113K étoiles, comme dans le tweet | 3 | Inspiration harnais : le débat contradictoire analystes / risque avant décision, transposable en revue avant MEP (generator vs evaluator). |
| Jakeschincariol/day-trader-skill | nom + « 11 Claude skills », comme dans le tweet | 2 | Référence de packaging de skills Claude (11 skills, mode simulé par défaut) pour structurer nos propres skills. |
| shy3130/tick-stock-panel | nom + mention MCP / LLM, comme dans le tweet | 2 | Modèle d'architecture : API auto-hébergée + serveur MCP, à transposer pour exposer les données d'une boutique PrestaShop à un agent. |
| LosaLosSantos/aurelio-finance | nom + description identiques ; ⚠ étoiles bien inférieures au +2 388 annoncé | 2 | Outil interne : suivi de trésorerie Xipirons en local, conseiller IA optionnel. À tester en conteneur. |
| openbq-org/OpenBB | ex-`OpenBB-finance/OpenBB` (redirection GitHub, même dépôt créé en 2020) | 2 | Démo : serveur MCP de données financières (`pip install`) pour montrer un agent qui interroge des données réelles. |
| HKUDS/Vibe-Trading | nom + auteur HKUDS, comme dans le tweet | 1 | Référence : agent configurable en une commande avec support MCP ; à lire pour l'installation « une ligne ». |
| Fincept-Corporation/FinceptTerminal | nom + « Bloomberg-style terminal », comme dans le tweet | 1 | Inspiration UI : tableau de bord dense type terminal pour le cockpit. |
| shiyu-coder/Kronos | nom + « foundation model », comme dans le tweet | 1 | Démo / curiosité : prévision de séries temporelles ; test éventuel sur un historique de ventes, sans garantie de pertinence. |
| freqtrade/freqtrade | dépôt officiel | 1 | Pattern : pilotage d'un bot par Telegram, réutilisable pour piloter un script de maintenance. |
| OpenByteInc/QuantDinger | nom + « AI Trading OS », comme dans le tweet | 1 | Peu d'usage direct : à lire seulement pour son pipeline idée → script Python → test. |
| nautechsystems/nautilus_trader | dépôt officiel | 1 | Hors besoin Xipirons : moteur de trading Rust ; à garder en veille uniquement. |
