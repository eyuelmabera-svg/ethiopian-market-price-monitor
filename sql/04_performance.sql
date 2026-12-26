-- Same data and parameters before and after the index.
DROP INDEX IF EXISTS obs_market_series;
ANALYZE;
\set q 'SELECT obs_date, price, price_flag FROM observation JOIN market USING (market_id) JOIN commodity USING (commodity_id) WHERE market.name = ''Abomsa'' AND commodity.name = ''Barley'' AND unit = ''100 KG'' AND price_type = ''Retail'' AND currency = ''ETB'' AND price_flag = ''actual'' AND obs_date >= ''2025-01-01'' AND obs_date < ''2026-01-01'' ORDER BY obs_date'
\echo BEFORE
EXPLAIN (ANALYZE, BUFFERS) :q;
\o /tmp/before.txt
:q;
\o
CREATE INDEX obs_market_series ON observation (market_id, commodity_id, obs_date);
ANALYZE;
\echo AFTER
EXPLAIN (ANALYZE, BUFFERS) :q;
\o /tmp/after.txt
:q;
\o
\! cmp /tmp/before.txt /tmp/after.txt && echo "RESULTS IDENTICAL"
