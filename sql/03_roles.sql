-- Group roles only. Login users and passwords are created outside the repository.
DO $$ DECLARE r text; BEGIN
  FOREACH r IN ARRAY ARRAY['mm_analyst','mm_reviewer','mm_importer'] LOOP
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
      EXECUTE format('CREATE ROLE %I NOLOGIN', r); END IF;
  END LOOP;
END $$;
REVOKE ALL ON FUNCTION refresh_monthly(), audit_case() FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO mm_analyst, mm_reviewer, mm_importer;
GRANT SELECT ON zone, market, commodity, observation, v_observation, mv_monthly,
  review_case, case_audit TO mm_analyst, mm_reviewer;
GRANT INSERT (obs_id, priority, reason) ON review_case TO mm_reviewer;
GRANT UPDATE (status, decision, decision_reason) ON review_case TO mm_reviewer;
GRANT USAGE ON SEQUENCE review_case_case_id_seq TO mm_reviewer;
GRANT SELECT, INSERT ON zone, market, commodity, observation, import_batch, import_rejection TO mm_importer;
GRANT UPDATE (loaded, already_present, rejected) ON import_batch TO mm_importer;
GRANT USAGE ON SEQUENCE observation_obs_id_seq, import_batch_import_id_seq TO mm_importer;
GRANT EXECUTE ON FUNCTION refresh_monthly() TO mm_importer;
