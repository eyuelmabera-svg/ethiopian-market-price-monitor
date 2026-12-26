"""All report SQL. User input is always passed as bound parameters."""

MONTHS = """WITH RECURSIVE months(month) AS (
  SELECT %(start)s::date
  UNION ALL
  SELECT (month + interval '1 month')::date FROM months WHERE month < %(end)s::date
)"""

SERIES = """commodity = %(commodity)s AND unit = %(unit)s AND price_type = %(price_type)s
  AND currency = %(currency)s AND price_flag = ANY(%(flags)s)
  AND month BETWEEN %(start)s::date AND %(end)s::date"""

HISTORY = MONTHS + f"""
SELECT m.month, o.price, o.price_flag, o.obs_id,
       CASE WHEN o.obs_id IS NULL THEN 'missing' ELSE '' END AS note
FROM months m
LEFT JOIN (SELECT * FROM v_observation WHERE market = %(market1)s AND {SERIES}) o USING (month)
ORDER BY m.month"""

PAIR = f""", a AS (SELECT * FROM v_observation WHERE market = %(market1)s AND {SERIES}),
b AS (SELECT * FROM v_observation WHERE market = %(market2)s AND {SERIES}),
matched AS (
  SELECT month, a.price AS price1, b.price AS price2, a.price - b.price AS difference,
         a.obs_id AS obs1, b.obs_id AS obs2, a.price_flag AS flag1, b.price_flag AS flag2
  FROM a JOIN b USING (month))"""

COMPARE = MONTHS + PAIR + " SELECT * FROM matched ORDER BY month"

EXCLUDED = MONTHS + PAIR + """
SELECT month FROM months EXCEPT SELECT month FROM matched ORDER BY month"""

# Group rule (Section B, group 3), part of the market comparison report.
QUARTERS = MONTHS + PAIR + """
SELECT to_char(m.month, 'YYYY "Q"Q') AS quarter,
       count(*) FILTER (WHERE x.price1 < x.price2) AS market1_cheaper,
       count(*) FILTER (WHERE x.price2 < x.price1) AS market2_cheaper,
       count(*) FILTER (WHERE x.price1 = x.price2) AS equal_prices,
       count(x.month) AS matched
FROM months m LEFT JOIN matched x USING (month)
GROUP BY 1 ORDER BY 1"""

CHANGES = f"""WITH s AS (
  SELECT month, price, obs_id, price_flag,
         LAG(month) OVER w AS prev_month, LAG(price) OVER w AS prev_price
  FROM v_observation WHERE market = %(market1)s AND {SERIES}
  WINDOW w AS (ORDER BY month))
SELECT prev_month, prev_price, month, price, price - prev_price AS change,
       round(100 * (price - prev_price) / prev_price, 2) AS percent, price_flag, obs_id
FROM s
WHERE prev_month = (month - interval '1 month')::date
  AND abs(price - prev_price) * 100 >= %(threshold)s * prev_price
ORDER BY month"""

COVERAGE = f"""SELECT m.name AS market, count(DISTINCT o.month) AS months,
  count(DISTINCT o.month) FILTER (WHERE o.price_flag = 'actual') AS actual,
  count(DISTINCT o.month) FILTER (WHERE o.price_flag = 'aggregate') AS aggregate,
  count(DISTINCT o.month) FILTER (WHERE o.price_flag = 'actual,aggregate') AS actual_aggregate
FROM market m
LEFT JOIN (SELECT * FROM v_observation WHERE {SERIES}) o USING (market_id)
WHERE m.admin2 IN (SELECT admin2 FROM zone WHERE admin1 = %(area)s OR admin2 = %(area)s)
GROUP BY m.market_id, m.name ORDER BY months DESC, m.name"""

SUMMARY = f"""SELECT month, price_flag, markets, avg_price, min_price, max_price
FROM mv_monthly WHERE {SERIES} ORDER BY month, price_flag"""
