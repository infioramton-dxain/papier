# PAPIER — Sentiment Service

Standalone Python service that turns financial news into **numeric, timestamped** signals and stores them in a local SQLite file (`papier.db`). A separate trading app (**QARSA**, sibling directory) reads those signals. PAPIER never trades, never calls QARSA, never reads QARSA's database.

## Hard rules (do not violate)

1. **No trading code.** No Alpaca orders, no IBKR, no broker calls of any kind.
2. **No QARSA coupling.** Do not read, modify, import, or connect to QARSA's code or database. The only integration points are (a) a `symbols.csv` that the user exports from QARSA into this directory and (b) a documented SQL read query that QARSA uses against `papier.db`.
3. **No cloud LLMs.** Scoring is local-only via Ollama. No Anthropic, OpenAI, or other paid/cloud LLM calls anywhere in the runtime path.
4. **No prose in stored data.** Stored rows are numeric (plus a few well-typed timestamp/text identifiers like `symbol`, `score_source`, ISO timestamps). Never write free text from the model into the DB.
5. **Plan first, code second.** For new features or non-trivial changes, propose a written plan + file layout and wait for explicit approval before writing code. This is a project-wide convention.

## Point-in-time discipline

This is the most important correctness property. Get it wrong and downstream backtests in QARSA are silently broken.

- A window's identity is keyed off article `published_at` — **never** ingestion time, **never** `scored_at`.
- Windows are **fixed UTC clock hours** (e.g., `14:00:00Z`–`15:00:00Z`). Not rolling. Aligns to hourly bars downstream.
- `published_at_max` is the only timestamp QARSA should treat as "known by." A row with `published_at_max = T` must not contain any information from after `T`.
- `scored_at` exists for audit only and must never be used as a model feature or join key.
- **Late-arriving articles do not trigger re-scoring** in v1. If Alpaca later returns an article whose `published_at` falls inside an already-scored window, log it and move on — folding it in retroactively would inject post-hoc information into a historical row and corrupt backtests. Re-scoring only happens on full backfill (e.g., after a model swap).
- Same Ollama model for backfill and ongoing runs. Record the model in `score_source` (e.g., `ollama:llama3.1:8b-instruct-q4_K_M`). If the model id changes, warn loudly — prior rows are no longer comparable and a full re-backfill is required.

## Article handling (pre-scoring)

- **Multi-symbol articles** count toward each tagged symbol's window independently. An article tagged AAPL+MSFT is scored once per symbol, and the scorer is told which symbol it's evaluating so it can judge from that symbol's perspective (a partnership can be bullish for one side, neutral for the other).
- **Title-hash near-dup pass** before counting: normalize each article's title (lowercase, strip punctuation/whitespace), hash, collapse matches within a `(symbol, window)`. Otherwise wire syndication inflates `article_count` and `source_count` and poisons any volume- or corroboration-based downstream signal.
- **Per-window cap.** If a window has more than `chunk_size_max` articles (default ~20, in the 15–25 band, configurable), chunk by `published_at` ascending into Ollama-sized batches, score each chunk, then merge. Set a `truncated` flag if any chunk hit the cap. Tie-break preference: distinct sources over near-identical wire copies.
- **Chunk merge rule.** `sentiment` = article-count-weighted mean of chunk sentiments. `sentiment_confidence` is **derived** (see below), not merged from chunks. `materiality`, `geo_risk` = max across chunks (worst case wins). Event flags = OR across chunks (any chunk flag fires the window flag).

## Scoring rubric (pin in the system prompt verbatim)

These are model-judged dimensions. Without anchored definitions they drift between runs, which silently corrupts long-horizon backtests. Tune the examples to the defense/mining/tech universe.

- **sentiment** (-1.0..1.0) — directional view on the named symbol's near-term equity price impact, from this article's content alone. -1 = strongly bearish, 0 = neutral/no-signal, +1 = strongly bullish.
- **materiality** (0..1) — `0` = routine/no price impact expected (analyst note reiteration, minor product blurb). `0.5` = notable company news a trader would want to know (mid-size contract, leadership change, sector trend confirmed). `1.0` = major market-moving event (earnings surprise, M&A, guidance cut/raise, large contract award, regulatory denial/approval).
- **geo_risk** (0..1) — `0` = no geopolitical dimension. `0.5` = sector indirectly affected by policy/trade/conflict (e.g., broad tariff exposure, supply-chain stress). `1.0` = directly named in sanctions, export controls, conflict, or sovereign action.
- **Event flags** are 0/1: `contract_award`, `guidance`, `mna`, `regulatory_export`, `litigation`, `analyst_action`, `commodity_move`. Fire only on clear evidence in the article.

## Derived confidence (`sentiment_confidence`)

Not the model's self-report (miscalibrated). Computed deterministically from observable inputs per window, with the formula and weights in config so they're tunable. Inputs: `article_count`, `source_count` (post-dedup), and intra-window agreement (e.g., 1 - stdev of per-chunk sentiments). Output clipped to `[0, 1]`. Same inputs → same confidence, always.

## Architecture (high level)

- **News sources** — pluggable adapters. Default: Alpaca News (alpaca-py SDK) for both historical backfill (multi-year) and live. Optional: Finnhub company-news for live corroboration only (do not rely on it for sentiment or for history beyond ~1 year). Never use NewsAPI.
- **Scorer** — pluggable. v1 = local Ollama, configured by model id + host. Returns strict JSON matching the sentiment schema.
- **Store** — thin interface over SQLite. All writes go through it so the destination can change later (synced file, small read API) without touching scoring logic.
- **Resumability** — checkpoint table; re-running `backfill` continues where it left off and never double-writes.

## Schema (sentiment table)

Primary key: `(symbol, window_start)`. All event flags are separate `INTEGER 0/1` columns — never a JSON blob.

Columns: `symbol`, `window_start`, `window_end`, `published_at_max`, `scored_at`, `score_source`, `article_count`, `source_count`, `sentiment` (-1..1), `sentiment_confidence` (0..1), `materiality` (0..1), `geo_risk` (0..1), and one INTEGER column per event flag: `contract_award`, `guidance`, `mna`, `regulatory_export`, `litigation`, `analyst_action`, `commodity_move`.

On model change or late-arriving articles: overwrite the existing row on PK. (No history table in v1.)

## CLI subcommands

- `estimate` — counts articles + windows for a date range/universe, runs a quick Ollama timing sample, prints projected wall-clock for the full backfill, then exits.
- `backfill` — score a historical date range. Resumable via checkpoint.
- `run-once` — score new articles since last checkpoint, then exit. A scheduler (cron/systemd) calls this hourly.
- `loop` — optional, run-once on an hourly timer for local testing.

## Configuration

- All paths, the SQLite file, symbol source, active news sources, Ollama model id + host, date ranges, and rate/batch limits live in config (YAML or TOML).
- Secrets (Alpaca keys, Finnhub key) live in `.env`. `.env` is gitignored.

## Failure handling

- Malformed JSON from the model: retry once, then write the row with null scores and a flagged status. Never write prose. Never crash the run.
- Network/rate-limit errors from news sources: backoff + retry with bounds in config.

## Out of scope

- Trading, orders, broker integration.
- Reading or importing from QARSA.
- Building QARSA's "sentiment agent." PAPIER's deliverable here is the documented read SQL.

## Pointers

- Original brief: `papierprompt.txt`
- User context and feedback conventions: `~/.claude/projects/-home-claucodxain-Projects-PAPIER/memory/`
