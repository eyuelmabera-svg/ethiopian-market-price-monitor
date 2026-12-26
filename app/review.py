"""Review workflow. Every function uses bound parameters."""

def file_case(conn, obs_id, priority, reason):
    """Return (case_id, created). A second filing returns the open case."""
    with conn.transaction():
        while True:
            row = conn.execute("""INSERT INTO review_case (obs_id, priority, reason) VALUES (%s,%s,%s)
                ON CONFLICT (obs_id) WHERE status = 'open' DO NOTHING RETURNING case_id""",
                               [obs_id, priority, reason]).fetchone()
            if row:
                return row[0], True
            row = conn.execute("SELECT case_id FROM review_case WHERE obs_id=%s AND status='open'",
                               [obs_id]).fetchone()
            if row:   # otherwise it was resolved a moment ago, so insert again
                return row[0], False

def resolve_case(conn, case_id, decision, reason):
    """READ COMMITTED: the row lock makes a second resolver wait, then match no row."""
    with conn.transaction():
        done = conn.execute("""UPDATE review_case SET status='resolved', decision=%s, decision_reason=%s
            WHERE case_id=%s AND status='open'""", [decision, reason, case_id]).rowcount
    return done == 1

QUEUE = """SELECT case_id, priority, filed_at::timestamp(0) AS filed_at, filed_by, obs_id, reason
FROM review_case WHERE status='open'
ORDER BY (priority='high') DESC, filed_at, case_id"""

STATUS = """SELECT r.case_id, v.market, v.month, v.price, r.priority, r.status, r.reason,
  r.decision, r.decision_reason, a.reviewer, a.audited_at::timestamp(0) AS audited_at
FROM review_case r JOIN v_observation v USING (obs_id) LEFT JOIN case_audit a USING (case_id)
ORDER BY r.case_id"""
