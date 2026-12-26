"""Run as a superuser. Uses its own database, market_test."""
import os, shutil, subprocess, threading
from datetime import date
import psycopg, pytest
from app import importer, queries as q, review

DB = "market_test"
PARAMS = dict(commodity="Barley", unit="100 KG", price_type="Retail", currency="ETB",
              flags=["actual"], market1="Abomsa", market2="Negele",
              start=date(2025, 1, 1), end=date(2025, 12, 1), threshold=10, area="Oromia")

def connect(role=None):
    c = psycopg.connect(dbname=DB, autocommit=True)
    if role:
        c.execute(psycopg.sql.SQL("SET ROLE {}").format(psycopg.sql.Identifier(role)))
    return c

@pytest.fixture(scope="module", autouse=True)
def database():
    subprocess.run(["dropdb", "--if-exists", "--force", DB], check=True)
    subprocess.run(["createdb", DB], check=True)
    for f in ("01_schema", "02_triggers_views", "03_roles"):
        subprocess.run(["psql", "-q", "-v", "ON_ERROR_STOP=1", "-d", DB, "-f", f"sql/{f}.sql"], check=True)
    with connect("mm_importer") as c:
        assert importer.run(c)["loaded"] == 66125

def obs(c, market="Abomsa", month="2025-01-15"):
    return c.execute("""SELECT obs_id FROM v_observation WHERE market=%s AND commodity='Barley'
        AND price_type='Retail' AND obs_date=%s""", [market, month]).fetchone()[0]

def test_rule_matches_hand_count():
    with connect("mm_analyst") as c:
        rows = c.execute(q.QUARTERS, PARAMS).fetchall()
    assert [r[1:] for r in rows] == [(1, 2, 0, 3), (0, 2, 1, 3), (0, 2, 1, 3), (3, 0, 0, 3)]

def test_edge_case_tie_and_missing_month():
    """Synthetic TEST series, rolled back: Jan tie, Feb one price only, Mar market 1 cheaper."""
    with psycopg.connect(dbname=DB) as c:
        c.execute("INSERT INTO commodity VALUES (999999,'TEST barley','test')")
        for market, day, price in [(467, "2025-01-15", 10), (3660, "2025-01-15", 10),
                                   (467, "2025-02-15", 9), (467, "2025-03-15", 8), (3660, "2025-03-15", 9)]:
            c.execute("""INSERT INTO observation (obs_date, market_id, commodity_id, unit, price_type,
                currency, price_flag, price, is_test)
                VALUES (%s,%s,999999,'100 KG','Retail','ETB','actual',%s,true)""", [day, market, price])
        p = {**PARAMS, "commodity": "TEST barley", "end": date(2025, 6, 1)}
        rows = c.execute(q.QUARTERS, p).fetchall()
        assert [r[1:] for r in rows] == [(1, 0, 1, 2), (0, 0, 0, 0)]
        assert len(c.execute(q.EXCLUDED, p).fetchall()) == 4
        c.rollback()

def test_changes_skip_gaps_and_history_has_every_month():
    p = {**PARAMS, "flags": ["actual"], "start": date(2000, 1, 1)}
    with connect() as c:
        assert len(c.execute(q.HISTORY, p).fetchall()) == 312
        for r in c.execute(q.CHANGES, p).fetchall():
            assert (r[2].year - r[0].year) * 12 + r[2].month - r[0].month == 1

def test_coverage_keeps_zero_markets():
    with connect() as c:
        rows = c.execute(q.COVERAGE, PARAMS).fetchall()
    assert any(r[1] == 0 for r in rows) and ("Negele", 12) in [r[:2] for r in rows]

def test_second_import_preserves_data_and_history():
    with connect() as c:
        case, _ = review.file_case(c, obs(c, month="2025-02-15"), "normal", "TEST: before re-import")
        before = c.execute("SELECT count(*), sum(price), max(obs_id) FROM observation").fetchone()
        history = c.execute(review.STATUS).fetchall()
    with connect("mm_importer") as c:
        result = importer.run(c)
    assert (result["loaded"], result["already_present"], result["rejected"]) == (0, 66125, 0)
    with connect() as c:
        assert c.execute("SELECT count(*), sum(price), max(obs_id) FROM observation").fetchone() == before
        assert c.execute(review.STATUS).fetchall() == history

def test_duplicate_and_invalid_rows_are_rejected(tmp_path):
    shutil.copytree("data", tmp_path, dirs_exist_ok=True)
    f = tmp_path / "wfp_food_prices_eth.csv"
    lines = f.read_text(encoding="utf-8-sig").splitlines()
    invalid = lines[1].split(",")
    invalid[0], invalid[-2] = "2026-10-15", "-5"
    f.write_text("\n".join(lines + [lines[1], ",".join(invalid)]) + "\n")
    with connect("mm_importer") as c:
        result = importer.run(c, tmp_path)
    assert [r[1] for r in result["reasons"]] == ["duplicate row in file", "price is not positive"]

def test_one_open_case_and_queue_order():
    with connect("mm_reviewer") as c:
        first, new1 = review.file_case(c, obs(c, month="2025-03-15"), "normal", "TEST: check")
        again, new2 = review.file_case(c, obs(c, month="2025-03-15"), "high", "TEST: again")
        high, _ = review.file_case(c, obs(c, month="2025-04-15"), "high", "TEST: urgent")
        queue = [r[0] for r in c.execute(review.QUEUE).fetchall()]
    assert (new1, new2, again) == (True, False, first)
    assert queue[0] == high and queue.index(high) < queue.index(first)

def test_concurrent_resolution():
    with connect("mm_reviewer") as a, connect("mm_reviewer") as b:
        case, _ = review.file_case(a, obs(a, month="2025-05-15"), "high", "TEST: concurrency")
        result = {}
        with a.transaction():
            assert review.resolve_case(a, case, "Keep", "TEST: first")
            t = threading.Thread(target=lambda: result.update(b=review.resolve_case(b, case, "Follow up", "TEST: second")))
            t.start()
            t.join(1)
            assert t.is_alive(), "second resolver should be blocked by the row lock"
        t.join(5)
        assert result == {"b": False}
        assert a.execute("SELECT count(*), min(decision) FROM case_audit WHERE case_id=%s",
                         [case]).fetchone() == (1, "Keep")

def test_failure_after_write_rolls_back():
    with connect() as c:
        case, _ = review.file_case(c, obs(c, month="2025-06-15"), "normal", "TEST: rollback")
        with pytest.raises(psycopg.errors.DivisionByZero):
            with c.transaction():
                review.resolve_case(c, case, "Keep", "TEST: will fail")
                assert c.execute("SELECT count(*) FROM case_audit WHERE case_id=%s", [case]).fetchone()[0] == 1
                c.execute("SELECT 1/0")
        assert c.execute("SELECT status FROM review_case WHERE case_id=%s", [case]).fetchone()[0] == "open"
        assert c.execute("SELECT count(*) FROM case_audit WHERE case_id=%s", [case]).fetchone()[0] == 0

def test_direct_sql_resolution_is_audited():
    with connect() as c:
        case, _ = review.file_case(c, obs(c, month="2025-07-15"), "normal", "TEST: outside app")
        c.execute("UPDATE review_case SET status='resolved', decision='Keep', decision_reason='TEST' WHERE case_id=%s", [case])
        assert c.execute("SELECT count(*) FROM case_audit WHERE case_id=%s", [case]).fetchone()[0] == 1

@pytest.mark.parametrize("role,sql", [
    ("mm_analyst", "INSERT INTO review_case (obs_id,priority,reason) VALUES (1,'high','x')"),
    ("mm_analyst", "UPDATE review_case SET status='resolved'"),
    ("mm_reviewer", "UPDATE observation SET price=1"),
    ("mm_reviewer", "DELETE FROM observation"),
    ("mm_reviewer", "UPDATE case_audit SET reviewer='x'"),
    ("mm_reviewer", "DELETE FROM case_audit"),
    ("mm_reviewer", "INSERT INTO case_audit (case_id,reviewer,audited_at,decision,reason) VALUES (1,'x',now(),'Keep','x')"),
])
def test_permissions_denied(role, sql):
    with connect(role) as c, pytest.raises(psycopg.errors.InsufficientPrivilege):
        c.execute(sql)
