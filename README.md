# Paper-trading agents with hard guardrails

A weekly watch of fast-growing finance + AI repositories on GitHub, and a crypto paper-trading lab built on
freqtrade where a team of LLM agents debates each trade, but only a deterministic script can accept it.
Real money stays locked behind a scripted gate.

![Bot console: paper-trading bots, real-money lock, latest agent debates](docs/preview.png)

## What it does

1. **GitHub watch** (`veille.py`): reads `repos.md`, queries the public GitHub API (read-only), writes a weekly
   ranking by star growth to `sortie/fiche.md`, with a "possible use" line per repository, and keeps a dated
   snapshot in `data/historique.json`. Runs every Monday via launchd (`scripts/hebdo.sh`).
2. **Strategy evaluation** (`trading/comparer.py`, `trading/walkforward.py`): four freqtrade strategies (plus a reference) tuned with
   hyperopt (fixed seed) and judged walk-forward: tune on 12 months, test on the next 6 unseen months, 10 windows
   from 2022 to 2026 chained end to end, against buy-and-hold of the same 8 pairs. Five pass/fail criteria were
   written before any result (positive return, Calmar above holding, at least 6 positive windows, bootstrap
   P(gain > 0) at least 90 %, still positive without the 3 best trades). Result: no strategy passed
   (`trading/sortie/walkforward.md`).
3. **Agent debate** (`trading/agents/debat.py`): trend analyst, volatility analyst, bull and bear advocates,
   cross-rebuttals, risk manager, decision maker. Each role has its own prompt and a strict JSON schema.
4. **Deterministic control** (`trading/controle_propositions.py`): the debate only produces a proposal. No LLM
   decides anything: the control script checks schema, pair whitelist, stake caps, dry-run, empty keys and the
   emergency stop, and returns a readable reason for every refusal.
5. **Bot console** (`trading/tableau/`): local dashboard with the paper bots, the real-money lock status, every
   debate step by step, and an emergency stop button.

![One debate, role by role, then the control decision](docs/debate.png)

## Technically notable

- **Single LLM entry point** (`trading/agents/moteur.py`): whitelisted input keys, secret-like strings refused,
  schema-validated output or rejection, call and time caps, append-only call log with prompt hash and cost.
  A `factice` engine replays recorded answers so tests and demos run without network or LLM, including a
  prompt-injection fixture (`trading/agents/factice/injection/`).
- **Real-money lock** (`trading/verrou_reel.py`): opens only if the frozen criteria file hash matches, a strategy
  passes the 5 criteria *recomputed from raw numbers*, a dated explicit approval exists, the live config is capped
  and key-less, and every go-live checklist item has proof. Agent debates can never unlock it. Today: locked.
- **Guardrail check** (`trading/garde_fous.py`): exits non-zero if any bot config has `dry_run` off, a key, a
  Telegram bot or an exposed API.
- Bots run in Docker only; public market data only; no exchange account.

## Run

```bash
python3 -I veille.py                                   # weekly GitHub watch (optional GITHUB_TOKEN via a secret injector)
python3 -I trading/garde_fous.py                       # guardrails, exit 0 = safe
python3 -I trading/agents/debat.py --moteur factice \
  --marche trading/tests/fixtures/marche.json --horloge 2026-10-26T08:00:00+00:00   # offline debate
python3 -I trading/tableau/serveur.py                  # console on http://127.0.0.1:8792/
python3 -m unittest discover -s trading/tests
```

Docker and freqtrade are needed for backtests and running bots (`trading/docker-compose.yml`).
Documentation and code comments are in French.

## Stack

Python 3 (standard library for the tooling), freqtrade in Docker, Claude Code CLI (`claude -p`) as the optional
LLM engine, plain HTML/CSS/JS for the console, launchd for scheduling.

## Data

GitHub REST API (public repository metadata) and public Binance candles fetched by freqtrade. All trading is
simulated (dry-run). Nothing here is investment advice.

## Human × AI

Bertrand set the red lines (dry-run only, no exchange keys, Docker only, real money as a separate decision), the
selection rules written before any result, and the 50 EUR cap of the locked real-money path. Claude Code agents
wrote the code, ran backtests and walk-forward, and an evaluator agent reviewed each step; its finding that the
first comparison judged on a single window led to the walk-forward validation.

## License

MIT for the code. See `LICENSE`.
