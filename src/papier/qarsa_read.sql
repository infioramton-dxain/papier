-- Point-in-time read for QARSA.
--
-- The PIT gate is `published_at_max <= :as_of_utc`. A row's `published_at_max`
-- is the newest article time in its window; rows with `published_at_max > T`
-- contain post-T information and must not be visible to a backtest evaluating
-- at time T.
--
-- Pass ISO-8601 UTC strings, e.g. '2026-06-18T14:00:00Z'.

-- 1) Single symbol, latest score as of :as_of_utc.
SELECT *
FROM sentiment
WHERE symbol = :symbol
  AND published_at_max <= :as_of_utc
ORDER BY window_start DESC
LIMIT 1;

-- 2) All symbols, latest score per symbol as of :as_of_utc.
SELECT s.*
FROM sentiment s
JOIN (
  SELECT symbol, MAX(window_start) AS ws
  FROM sentiment
  WHERE published_at_max <= :as_of_utc
  GROUP BY symbol
) latest
  ON s.symbol = latest.symbol
 AND s.window_start = latest.ws;

-- 3) Time series for one symbol over [start, end], PIT-gated by as_of.
SELECT *
FROM sentiment
WHERE symbol = :symbol
  AND window_start >= :start
  AND window_start <  :end
  AND published_at_max <= :as_of_utc
ORDER BY window_start;
