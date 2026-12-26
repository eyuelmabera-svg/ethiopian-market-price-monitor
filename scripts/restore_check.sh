#!/bin/sh
# Run as a superuser. Dumps the database, restores into a second one and compares.
set -e
SRC=${1:-market_monitor}; DST=${2:-market_restore}
dropdb --if-exists "$DST"; createdb "$DST"
pg_dump -Fc -f /tmp/market.dump "$SRC"
pg_restore --exit-on-error -d "$DST" /tmp/market.dump
for db in "$SRC" "$DST"; do
  psql -At -d "$db" > "/tmp/$db.txt" <<'SQL'
SELECT 'zone', count(*) FROM zone UNION ALL SELECT 'market', count(*) FROM market
UNION ALL SELECT 'commodity', count(*) FROM commodity
UNION ALL SELECT 'observation', count(*) FROM observation
UNION ALL SELECT 'review_case', count(*) FROM review_case
UNION ALL SELECT 'case_audit', count(*) FROM case_audit;
SELECT r.case_id, r.obs_id, r.status, r.decision, a.reviewer, a.audited_at
FROM review_case r LEFT JOIN case_audit a USING (case_id) ORDER BY 1;
SQL
done
cat "/tmp/$SRC.txt"
diff "/tmp/$SRC.txt" "/tmp/$DST.txt" && echo "RESTORE VERIFIED: outputs are identical"
