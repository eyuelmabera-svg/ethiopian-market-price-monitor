CREATE TABLE zone (                       -- one row: one admin2 zone
  admin2 text PRIMARY KEY, admin1 text NOT NULL);
CREATE TABLE market (                     -- one row: one market in the WFP directory
  market_id int PRIMARY KEY,
  name text NOT NULL UNIQUE,
  admin2 text REFERENCES zone,
  latitude numeric CHECK (latitude BETWEEN -90 AND 90),
  longitude numeric CHECK (longitude BETWEEN -180 AND 180));
CREATE TABLE commodity (                  -- one row: one WFP commodity
  commodity_id int PRIMARY KEY, name text NOT NULL, category text NOT NULL);
CREATE TABLE import_batch (               -- one row: one run of the import
  import_id serial PRIMARY KEY, sha256 text NOT NULL,
  run_at timestamptz NOT NULL DEFAULT now(),
  loaded int NOT NULL DEFAULT 0, already_present int NOT NULL DEFAULT 0,
  rejected int NOT NULL DEFAULT 0);
CREATE TABLE import_rejection (           -- one row: one rejected CSV line
  import_id int REFERENCES import_batch, line_no int, reason text NOT NULL, raw text NOT NULL,
  PRIMARY KEY (import_id, line_no));
CREATE TABLE observation (                -- one row: one price of one series, market and date
  obs_id bigserial PRIMARY KEY,
  obs_date date NOT NULL,
  market_id int NOT NULL REFERENCES market,
  commodity_id int NOT NULL REFERENCES commodity,
  unit text NOT NULL,
  price_type text NOT NULL,
  currency text NOT NULL,
  price_flag text NOT NULL CHECK (price_flag IN ('actual','aggregate','actual,aggregate')),
  price numeric NOT NULL CHECK (price > 0),
  usd_price numeric CHECK (usd_price >= 0),
  is_test boolean NOT NULL DEFAULT false,
  import_id int REFERENCES import_batch,
  UNIQUE (obs_date, market_id, commodity_id, unit, price_type, currency));
CREATE TABLE review_case (                -- one row: one filed review of one observation
  case_id serial PRIMARY KEY,
  obs_id bigint NOT NULL REFERENCES observation,
  priority text NOT NULL CHECK (priority IN ('normal','high')),
  reason text NOT NULL CHECK (btrim(reason) <> ''),
  status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','resolved')),
  filed_by text NOT NULL DEFAULT session_user,
  filed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  decision text CHECK (decision IN ('Keep','Follow up','Insufficient evidence')),
  decision_reason text,
  resolved_by text, resolved_at timestamptz,
  CHECK ((status = 'open' AND num_nonnulls(decision, decision_reason, resolved_by, resolved_at) = 0)
      OR (status = 'resolved' AND num_nonnulls(decision, decision_reason, resolved_by, resolved_at) = 4
          AND btrim(decision_reason) <> '')));
CREATE UNIQUE INDEX one_open_case ON review_case (obs_id) WHERE status = 'open';
CREATE TABLE case_audit (                 -- one row: the resolution of one case
  audit_id serial PRIMARY KEY,
  case_id int NOT NULL UNIQUE REFERENCES review_case,
  reviewer text NOT NULL, audited_at timestamptz NOT NULL,
  decision text NOT NULL, reason text NOT NULL);
