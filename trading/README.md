# Volet 2 — Agent de trading en argent fictif (freqtrade)

## Objectif
Avoir un bot de trading crypto qui tourne en continu en **argent fictif** (dry-run), avec un bilan
chiffré qui permet de juger, après plusieurs semaines, s'il bat la simple détention (buy & hold).
C'est l'étape 3 du parcours ; l'argent réel n'est pas au programme.

## Lignes rouges (décision Bertrand du 25/10/2026)
- `dry_run: true` toujours. Aucune clé de plateforme d'échange, aucun compte, aucun wallet.
- Données publiques de la plateforme uniquement (lecture des cours).
- Tout tourne dans un conteneur Docker ; rien n'est installé sur le Mac.
- Pas de Telegram ni d'API web exposée dans cette version (pas de secret à gérer).
- Passer en réel = nouveau chantier, accord explicite, porte de mise en ligne complète.

## Parcours complet (pour mémoire)
1. Choisir l'outil → freqtrade (fait, 25/10/2026).
2. Installer isolé → conteneur Docker.
3. Argent fictif plusieurs semaines → bilan hebdo.
4. Juger : résultat du bot vs buy & hold, perte maximale, nombre de trades, sur ≥ 4 semaines.
5. (Plus tard, si décidé) réel avec petite somme, plafonds, bouton d'arrêt, clé sans droit de retrait.

## Definition of Done (volet 2, étapes 2-3)
1. `python3 -I trading/garde_fous.py` sort 0 : `dry_run` vrai, champs `key`/`secret` vides, pas de
   Telegram ni d'api_server activés.
2. Un backtest sur 90 jours tourne dans le conteneur sans erreur et ses résultats (dont la variation du
   marché sur la période) sont enregistrés dans `trading/sortie/backtest.md`.
3. Le bot tourne en dry-run dans un conteneur (`docker ps` le montre « Up »), redémarre seul, et ses
   journaux montrent « Dry run is enabled ».
4. `python3 -I trading/bilan.py` produit `trading/sortie/bilan.md` (trades, gain/perte, comparaison
   avec la détention de BTC depuis le démarrage), sans erreur, même avec zéro trade.
5. Commit local sur `travail`, aucun secret indexé.

## Volet 2b — Comparer des stratégies (tâche du 25/10/2026, mode direct + evaluator)

### Méthode
- Historique : 2 ans de bougies 1 h sur les 8 paires (cours publics Binance).
- **Période de réglage** : 2024-10-25 → 2026-04-25 (18 mois). Les paramètres d'entrée/sortie de chaque
  stratégie y sont cherchés par hyperopt (graine fixe 42, ROI et stop **non** optimisés pour limiter le sur-ajustement).
- **Période de test** : 2026-04-25 → 2026-10-25 (6 mois), jamais vue pendant le réglage. Seule elle juge.
- Référence : détention du panier des 8 paires à parts égales sur la même période (« market change » freqtrade).
- Frais : ceux de Binance appliqués par freqtrade.

### Règle de sélection (fixée avant tout résultat)
Une stratégie est **retenue** si, sur la période de test : résultat > 0, résultat > détention du panier,
et au moins 30 trades. Sinon **écartée**. Aucune exception après coup.

### Definition of Done
1. `python3 -I trading/comparer.py` sort 0 et écrit `trading/sortie/comparatif.md` : pour chaque stratégie,
   résultat réglage, résultat test, détention sur chaque période, perte maximale, nombre de trades, verdict.
2. Au moins 4 stratégies comparées, dont TendanceRsi (référence) ; chacune dans `user_data/strategies/`.
3. Les paramètres retenus par hyperopt ont été cherchés **uniquement** sur la période de réglage
   (les commandes lancées sont journalisées dans `trading/sortie/comparatif_commandes.log`).
4. Relancer `comparer.py --sans-reglage` reproduit les mêmes chiffres de test (paramètres figés).
5. Garde-fous toujours verts (`garde_fous.py` exit 0) ; le bot fictif en cours n'est ni arrêté ni modifié.
6. Commit local sur `travail` ; validation par l'evaluator avant de déclarer « fait ».

## Volet 2c — Validation en marche avant (walk-forward), tâche du 25/10/2026

### Pourquoi
L'evaluator (F10) a montré que le comparatif 2b jugeait sur une seule fenêtre déjà utilisée pour choisir.
La veille va dans le même sens (fiche @carm1nee/Vibe-Trading : « If the edge only works on one window, it's
not an edge » ; fiche @DaviddDotTech : 2/3 réglage – 1/3 validation, puis 3 mois d'incubation en fictif).

### Méthode (fixée avant tout résultat)
- Historique 1 h, 8 paires, du 2021-01-01 au 2026-10-25 (hausse 2021, krach 2022, reprise 2023-2026).
- Fenêtres glissantes : réglage sur les 12 mois précédents → test sur les 6 mois suivants, pas de 6 mois.
  Réglage : hyperopt 60 essais par fenêtre (graine 42). Fenêtres de test : 2022-01 → 2026-10 (10 fenêtres, la dernière incomplète). Chaque test n'utilise
  que des paramètres réglés sur le passé de ce test.
- Les fenêtres de test sont mises bout à bout (capital de chaque fenêtre = capital final de la précédente) :
  c'est la seule courbe qui juge.
- Référence : détention du panier des 8 paires à parts égales, mêmes fenêtres, mise bout à bout.
- Robustesse : rééchantillonnage (bootstrap, 10 000 tirages, graine 42) des trades hors échantillon.
- Sans les 3 meilleurs trades, et résultat fenêtre par fenêtre, affichés pour chaque stratégie.

### Critère « gagnante » (aucune exception après coup)
Sur la courbe hors échantillon mise bout à bout :
1. résultat total > 0 ;
2. ratio rendement annualisé / perte maximale (Calmar) **supérieur** à celui de la détention ;
3. résultat positif sur au moins 6 fenêtres sur 10 ;
4. bootstrap : probabilité que le gain moyen par trade soit > 0 d'au moins 90 % ;
5. résultat encore > 0 sans les 3 meilleurs trades.
Une gagnante passe ensuite en **incubation** : 3 mois en argent fictif dans le bot (pas d'argent réel).
Si aucune ne passe : on le dit, on ne retouche pas les stratégies pour les faire passer.

### Definition of Done
1. `python3 -I trading/walkforward.py` sort 0 et écrit `trading/sortie/walkforward.md` + `.json`.
2. Chaque fenêtre journalise ses timerange de réglage et de test dans `sortie/walkforward_commandes.log` ;
   aucune fenêtre de réglage ne chevauche sa fenêtre de test (contrôle scripté dans walkforward.py).
3. Le rapport donne, par stratégie : courbe mise bout à bout (résultat, CAGR, perte max, Calmar),
   même chose pour la détention, résultat par fenêtre, sans 3 meilleurs trades, bootstrap, verdict sur les 5 critères.
4. Corrections de l'evaluator appliquées : FiltreTendance startup 744, plages de paramètres élargies.
5. Garde-fous verts ; bot fictif inchangé tant qu'une stratégie n'est pas déclarée gagnante.
6. Commit local sur `travail` ; validation par l'evaluator.

## Volet 3 — Pupitre des bots et agents de trading (26/10/2026)

Tout est en **argent fictif**. Le réel est préparé mais verrouillé (voir plus bas).

### Ce qui tourne
| bot | conteneur | capital fictif | qui décide |
|---|---|---|---|
| TendanceRsi (d'origine) | `freqtrade-fictif` | 1000 USDT | sa stratégie |
| CassureRegime (incubation) | `freqtrade-cassure-regime` | 50 USDT, 4 × 12 | sa stratégie |
| Agents IA | `freqtrade-agents` | 50 USDT, 4 × 12 max | les agents, après contrôle |

Registre unique des bots : `bots.py` (lu par garde-fous, bilan, invariants, tableau de bord).

### Utiliser
- Tableau de bord : `python3 -I trading/tableau/serveur.py` → http://127.0.0.1:8792/ (local seulement).
- Débat des agents (8 appels `claude -p`, ≈ 6 min, ≈ 0,60 USD) : `python3 -I trading/agents/debat.py`.
  Sans frais ni réseau : `--moteur factice`.
- Appliquer une proposition acceptée (dans les 30 min) :
  `python3 -I trading/appliquer.py "$(ls -t trading/sortie/agents/debats/*.proposition.json | head -1)"`.
- Arrêt d'urgence : bouton du tableau de bord, ou `python3 -I trading/arret_urgence.py poser`.
  Levée : `python3 -I trading/arret_urgence.py lever` (jamais depuis l'interface), puis relancer les bots.
- Lancer / retirer un bot : `trading/bots/<nom>/lancer.sh`, `trading/bots/<nom>/retirer.sh`
  (`freqtrade-fictif` : `docker start freqtrade-fictif` ; ne jamais `docker compose` sur `trading/docker-compose.yml`).

### Chaîne d'une décision des agents
1. `donnees_marche.py` calcule les indicateurs (cours publics Binance, aucune clé).
2. `agents/debat.py` : 2 analystes → avocats haussier et baissier → répliques croisées → gestionnaire de
   risque → décideur. Prompts dans `agents/prompts/`, formats de réponse dans `agents/schemas/`.
3. `agents/moteur.py` : seul point d'appel au LLM (`claude -p` en mode minimal, ou factice). Liste blanche
   des données, secrets bloqués, plafonds d'appels et de durée, réponse hors format rejetée.
4. `controle_propositions.py` (sans LLM) accepte ou refuse : paires, mise 6-12, 4 positions, exposition,
   perte cumulée 10 %, pas de vente à découvert, fraîcheur, arrêt d'urgence. Journal chaîné en ajout seul.
5. `appliquer.py` dépose dans la boîte du bot agents seulement une acceptation de même identifiant et
   même empreinte ; la stratégie `ApplicationAgents` revérifie tout dans le conteneur avant d'agir.

### Verrou du réel
`verrou_reel.py` sort ≠ 0 (VERROUILLÉ) tant que : aucune stratégie ne remplit les 5 critères
walk-forward (recalculés, critères figés par empreinte le 26/10), pas d'accord écrit de Bertrand
(`reel/accord_bertrand.json`, jamais versionné), check-list de mise en ligne non cochée, ou config réelle
non conforme (50 €, spot, stop chez la plateforme, aucune clé dans le fichier). Clés : uniquement par
`reel/secrets.sh` (bws ou op, à installer). Les décisions des agents ne comptent jamais pour l'ouvrir.

### Limites connues
- Les agents ne sont **pas validés statistiquement** : leurs débats ne se rejouent pas sur l'historique.
  Les juger après plusieurs semaines en fictif, contre la détention et contre CassureRegime.
- Coût : ≈ 0,60 USD par débat (F21). À lancer à la main ou une fois par jour, pas en continu.
- Si Docker Desktop tombe (mémoire), les bots ne repartent pas seuls (F22) : relancer Docker puis
  `docker start freqtrade-fictif freqtrade-cassure-regime freqtrade-agents`.
- Stop global -10 % du bot réel : à brancher lors de la porte de mise en ligne.

### Contrôles
- Recette complète en une commande : `python3 -I trading/tests/recette.py`.
- Invariants à rejouer après toute intervention : `python3 -I trading/invariants.py --tous-actifs`.
