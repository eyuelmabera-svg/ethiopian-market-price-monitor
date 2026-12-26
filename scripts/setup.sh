#!/bin/sh
# Run as a PostgreSQL superuser. Builds an empty database and loads the snapshot.
# Needs ANALYST_PW, REVIEWER_PW and IMPORTER_PW in the environment.
set -e
DB=${1:-market_monitor}
: "${ANALYST_PW:?}" "${REVIEWER_PW:?}" "${IMPORTER_PW:?}"
createdb "$DB"
for f in sql/01_schema.sql sql/02_triggers_views.sql sql/03_roles.sql; do
  psql -q -v ON_ERROR_STOP=1 -d "$DB" -f "$f"
done
for pair in "analyst:$ANALYST_PW" "reviewer:$REVIEWER_PW" "importer:$IMPORTER_PW"; do
  role=${pair%%:*}; pw=${pair#*:}
  echo "SELECT format('CREATE ROLE %I LOGIN', :'u') WHERE NOT EXISTS
          (SELECT 1 FROM pg_roles WHERE rolname = :'u') \gexec
        ALTER ROLE :\"u\" PASSWORD :'p';
        GRANT :\"g\" TO :\"u\";" |
  psql -q -v ON_ERROR_STOP=1 -d "$DB" -v u="${role}_user" -v g="mm_$role" -v p="$pw"
done
PGDATABASE=$DB python3 -m app.importer data
