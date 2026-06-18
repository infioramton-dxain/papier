# PAPIER

Standalone sentiment service. Reads financial news, scores it with a local Ollama model, and writes numeric rows to SQLite. A separate trading app (QARSA) reads the rows. PAPIER never trades and never touches QARSA's code or database.

> See `CLAUDE.md` for the design rules and `papierprompt.txt` for the original brief.

## Quickstart

```bash
# 1. install deps (uv)
uv sync --extra dev

# 2. pull the local model
ollama pull llama3.1:8b-instruct-q4_K_M

# 3. add credentials
cp .env.example .env
$EDITOR .env          # paste ALPACA_API_KEY / ALPACA_API_SECRET

# 4. drop in your universe
$EDITOR symbols.csv   # one ticker per line, optional 'symbol' header

# 5. init the DB
uv run papier init-db

# 6. estimate before committing to a multi-year backfill
uv run papier estimate --start 2025-06-01 --end 2025-06-08

# 7. backfill (resumable)
uv run papier backfill --start 2024-06-01 --end 2026-06-01

# 8. incremental (hook to cron/systemd)
uv run papier run-once
```

### Get Alpaca keys

1. Log in at https://app.alpaca.markets.
2. Paper trading account is fine (News API access is the same on paper and live, and free).
3. Generate API keys; copy the *Key ID* and *Secret*.
4. Paste into `.env` as `ALPACA_API_KEY` and `ALPACA_API_SECRET`.

### Choose / change the Ollama model

The model id lives in `config.toml` under `[scorer]`. Default: `llama3.1:8b-instruct-q4_K_M`. To swap:

```bash
ollama pull qwen2.5:7b-instruct
$EDITOR config.toml    # set scorer.model = "qwen2.5:7b-instruct"
```

**Important:** changing the model invalidates all previously-scored rows. The service will warn loudly when the new `score_source` differs from what's in the DB; a full re-backfill is required for consistency. (Mixing model versions in the same backtest is a silent correctness bug — don't.)

## CLI

| Command | What it does |
|---|---|
| `papier init-db` | Create the SQLite schema (idempotent) |
| `papier estimate --start ... --end ...` | Count articles + windows, time a sample of Ollama calls, project backfill wall-clock. No DB writes. |
| `papier backfill --start ... --end ...` | Score a historical date range. Resumable via the checkpoint table. |
| `papier run-once` | Score new closed windows since the last checkpoint, then exit. Hook into cron/systemd hourly. |
| `papier loop --interval 3600` | Local-testing wrapper that calls `run-once` on a timer. |

`--config path/to/config.toml` switches the config file on any command.

## Schema (`papier.db`)

Primary key on `sentiment`: `(symbol, window_start)`. All event flags are separate `INTEGER 0/1` columns. See `src/papier/store/schema.sql` for the canonical DDL.

| Column | Type | Notes |
|---|---|---|
| `symbol` | TEXT | |
| `window_start` / `window_end` | TEXT (UTC ISO) | hour-aligned |
| `published_at_max` | TEXT (UTC ISO) | the **PIT "as of"** — only field QARSA should treat as "known by" |
| `scored_at` | TEXT (UTC ISO) | audit only — never use as a feature or join key |
| `score_source` | TEXT | e.g. `ollama:llama3.1:8b-instruct-q4_K_M` |
| `article_count`, `source_count` | INTEGER | post-dedup |
| `truncated` | INTEGER 0/1 | 1 if the per-window cap was hit |
| `status` | TEXT | `ok` or `malformed_json` (scorer retried once and gave up) |
| `sentiment` (-1..1), `sentiment_confidence` (0..1), `materiality` (0..1), `geo_risk` (0..1) | REAL | confidence is **derived deterministically** (see `scoring/confidence.py`) — not the model's self-report |
| event flag columns | INTEGER 0/1 | `contract_award`, `guidance`, `mna`, `regulatory_export`, `litigation`, `analyst_action`, `commodity_move` |

Side tables: `checkpoint` (resumability), `runs` (per-invocation audit), `dropped_articles` (audit of dedup + cap + late-arrival drops).

## QARSA read query

PAPIER's deliverable to QARSA is the SQL. See `src/papier/qarsa_read.sql` for the canonical forms. PIT-gated single-symbol-as-of:

```sql
SELECT *
FROM sentiment
WHERE symbol = :symbol
  AND published_at_max <= :as_of_utc
ORDER BY window_start DESC
LIMIT 1;
```

The `published_at_max <= :as_of_utc` filter is the point-in-time gate. Use `published_at_max`, never `scored_at`, never `window_start`, as the "known by" timestamp in a backtest.

## Inspect

```bash
uv run python scripts/inspect_db.py data/papier.db
```

## Architecture (one-screen)

```
news source  ->  pipeline      ->  scorer (Ollama)  ->  store (SQLite)
  alpaca         hour windows       chunk + merge        sentiment
                 title-hash dedup   derived confidence   checkpoint
                 cap + chunk        rubric anchors       runs, dropped_articles
```

- Sources, scorers, and the store are all behind thin interfaces (`sources/base.py`, `scoring/base.py`, `store/base.py`) so swapping or adding adapters does not touch core logic.
- Scoring rubric and the per-symbol-perspective instruction live in `scoring/prompts.py` as a single versioned constant.
- All windowing is fixed UTC clock hours. Late-arriving articles never re-write a historical row (PIT preservation); they're logged to `dropped_articles` with reason `late`.

## Out of scope (v1)

No trading. No reads from QARSA. No cloud LLM calls. No Finnhub adapter (planned as a follow-on; the source interface is already in place).

## Tests

```bash
uv run pytest -q
```

The pure-function tests (windowing, dedup, cap, merge, confidence, store, schema) run without API keys or a running Ollama. Smoke-testing the full pipeline requires Alpaca credentials and a local Ollama with the configured model pulled.
