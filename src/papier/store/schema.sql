CREATE TABLE IF NOT EXISTS sentiment (
  symbol               TEXT    NOT NULL,
  window_start         TEXT    NOT NULL,
  window_end           TEXT    NOT NULL,
  published_at_max     TEXT    NOT NULL,
  scored_at            TEXT    NOT NULL,
  score_source         TEXT    NOT NULL,
  article_count        INTEGER NOT NULL,
  source_count         INTEGER NOT NULL,
  truncated            INTEGER NOT NULL DEFAULT 0,
  status               TEXT    NOT NULL DEFAULT 'ok',
  sentiment            REAL,
  sentiment_confidence REAL,
  materiality          REAL,
  geo_risk             REAL,
  contract_award       INTEGER NOT NULL DEFAULT 0,
  guidance             INTEGER NOT NULL DEFAULT 0,
  mna                  INTEGER NOT NULL DEFAULT 0,
  regulatory_export    INTEGER NOT NULL DEFAULT 0,
  litigation           INTEGER NOT NULL DEFAULT 0,
  analyst_action       INTEGER NOT NULL DEFAULT 0,
  commodity_move       INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (symbol, window_start)
);

CREATE INDEX IF NOT EXISTS idx_sentiment_pit ON sentiment(symbol, published_at_max);

CREATE TABLE IF NOT EXISTS checkpoint (
  source                   TEXT NOT NULL,
  symbol                   TEXT NOT NULL,
  last_scored_window_start TEXT,
  last_seen_published_at   TEXT,
  PRIMARY KEY (source, symbol)
);

CREATE TABLE IF NOT EXISTS runs (
  run_id       TEXT PRIMARY KEY,
  command      TEXT NOT NULL,
  started_at   TEXT NOT NULL,
  ended_at     TEXT,
  rows_written INTEGER NOT NULL DEFAULT 0,
  errors       INTEGER NOT NULL DEFAULT 0,
  notes        TEXT
);

CREATE TABLE IF NOT EXISTS dropped_articles (
  source       TEXT NOT NULL,
  source_id    TEXT NOT NULL,
  symbol       TEXT NOT NULL,
  published_at TEXT NOT NULL,
  reason       TEXT NOT NULL,
  seen_at      TEXT NOT NULL,
  PRIMARY KEY (source, source_id, symbol, reason)
);

CREATE TABLE IF NOT EXISTS term (
  symbol         TEXT NOT NULL,
  window_start   TEXT NOT NULL,
  term           TEXT NOT NULL,
  weight         REAL NOT NULL,
  term_sentiment REAL NOT NULL,
  PRIMARY KEY (symbol, window_start, term),
  FOREIGN KEY (symbol, window_start) REFERENCES sentiment(symbol, window_start) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_term_lookup ON term(term);

CREATE TABLE IF NOT EXISTS term_stats (
  term         TEXT PRIMARY KEY,
  window_count INTEGER NOT NULL,
  mean_weight  REAL    NOT NULL,
  last_seen    TEXT    NOT NULL
);
