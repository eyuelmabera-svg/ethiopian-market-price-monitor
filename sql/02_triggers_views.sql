CREATE FUNCTION guard_case() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'review cases are never deleted'; END IF;
  IF TG_OP = 'INSERT' THEN
    IF NEW.status <> 'open' THEN RAISE EXCEPTION 'a new case must be open'; END IF;
    NEW.filed_by := session_user;
    RETURN NEW;
  END IF;
  IF OLD.status = 'resolved' THEN RAISE EXCEPTION 'case % is already resolved', OLD.case_id; END IF;
  IF NEW.status = 'resolved' THEN
    NEW.resolved_by := session_user;
    NEW.resolved_at := clock_timestamp();
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_case BEFORE INSERT OR UPDATE OR DELETE ON review_case
  FOR EACH ROW EXECUTE FUNCTION guard_case();

-- SECURITY DEFINER: reviewers cannot write case_audit themselves.
CREATE FUNCTION audit_case() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public, pg_temp AS $$
BEGIN
  INSERT INTO case_audit (case_id, reviewer, audited_at, decision, reason)
  VALUES (NEW.case_id, NEW.resolved_by, NEW.resolved_at, NEW.decision, NEW.decision_reason);
  RETURN NULL;
END $$;
CREATE TRIGGER audit_case AFTER UPDATE ON review_case FOR EACH ROW
  WHEN (OLD.status = 'open' AND NEW.status = 'resolved') EXECUTE FUNCTION audit_case();

CREATE VIEW v_observation AS
SELECT o.obs_id, o.obs_date, date_trunc('month', o.obs_date)::date AS month,
       m.market_id, m.name AS market, z.admin1, m.admin2, c.name AS commodity,
       o.unit, o.price_type, o.currency, o.price_flag, o.price, o.is_test
FROM observation o
JOIN market m USING (market_id)
JOIN commodity c USING (commodity_id)
LEFT JOIN zone z USING (admin2);

CREATE MATERIALIZED VIEW mv_monthly AS
SELECT commodity, unit, price_type, currency, price_flag, month,
       count(DISTINCT market_id) AS markets, round(avg(price), 2) AS avg_price,
       min(price) AS min_price, max(price) AS max_price
FROM v_observation WHERE NOT is_test
GROUP BY commodity, unit, price_type, currency, price_flag, month;

CREATE FUNCTION refresh_monthly() RETURNS void LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public, pg_temp AS $$ BEGIN REFRESH MATERIALIZED VIEW mv_monthly; END $$;
