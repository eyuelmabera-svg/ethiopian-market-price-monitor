# Ethiopian Market Price Monitor
CS2030 Database Systems, Fall 2026. Section B, Group 3: barley (100 kg), Abomsa and Negele.

Data: World Food Programme (WFP) Price Database via HDX,
<https://data.humdata.org/dataset/wfp-food-prices-for-ethiopia>, license
[CC BY 3.0 IGO](https://creativecommons.org/licenses/by/3.0/igo/legalcode). The files in `data/` are unchanged.

## Run from an empty database
You need PostgreSQL 16 or newer, Python 3.10+ and a shell (Linux, macOS, WSL).
The scripts must connect as a PostgreSQL superuser.

```sh
pip install -r requirements.txt
export ANALYST_PW=... REVIEWER_PW=... IMPORTER_PW=...   # never commit these
sh scripts/setup.sh market_monitor                      # schema, roles, import
export PGHOST=localhost PGDATABASE=market_monitor PGUSER=analyst_user PGPASSWORD=$ANALYST_PW
python3 -m app.cli rule
```

## Commands (`python3 -m app.cli ...`)
| Command | What it does |
|---|---|
| `history --start 2024-01` | every month for market 1, missing months included |
| `compare` | difference, excluded months, matched count |
| `rule` | group rule by quarter, with source observation IDs |
| `changes --threshold 10` | month-to-month changes of 10% or more (default) |
| `coverage --area Oromia` | months with data per market, zero included |
| `summary` | monthly summary from the materialized view |
| `file 55260 normal "reason"` | open a case (reviewer) |
| `queue`, `cases` | open cases; all cases with decisions |
| `resolve 1 Keep "reason"` | decide a case (reviewer) |

## Tests and checks (as superuser)
```sh
python3 -m pytest -v                                      # uses database market_test
psql -d market_monitor -f sql/04_performance.sql          # plan before and after the index
sh scripts/restore_check.sh market_monitor market_restore # pg_dump and pg_restore
```
Restoring on another server needs the `mm_*` roles first (`sql/03_roles.sql`).

## ER diagram
```mermaid
erDiagram
  ZONE |o--o{ MARKET : contains
  MARKET ||--o{ OBSERVATION : has
  COMMODITY ||--o{ OBSERVATION : priced_in
  IMPORT_BATCH |o--o{ OBSERVATION : loaded
  IMPORT_BATCH ||--o{ IMPORT_REJECTION : records
  OBSERVATION ||--o{ REVIEW_CASE : reviewed_by
  REVIEW_CASE ||--o| CASE_AUDIT : audited_by
```
A market has zero or one zone (one directory row has none). Every observation has exactly one
market and commodity. A case belongs to exactly one observation; an observation can have many
cases over time, but only one open. A resolved case has exactly one audit record.

## Members and contributions
Replace this with what each person really did and can explain.

| Member | Database contribution | Test |
|---|---|---|
| name | `sql/01_schema.sql`, normalization | `test_coverage_keeps_zero_markets`, `test_one_open_case_and_queue_order` |
| name | `app/importer.py` | `test_second_import...`, `test_duplicate_and_invalid...` |
| name | `app/queries.py`, group rule | `test_rule_matches...`, `test_edge_case...` |
| name | triggers, roles, review workflow | `test_concurrent...`, `test_permissions_denied` |
