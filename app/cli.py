"""Command line interface: python -m app.cli --help"""
import argparse, sys
from datetime import date
import psycopg
from . import queries as q, review

def month(text):
    return date.fromisoformat(text + "-01")

def show(conn, sql, params=None, title=None):
    cur = conn.execute(sql, params)
    heads = [d.name for d in cur.description]
    rows = [["-" if v is None else str(v) for v in r] for r in cur.fetchall()]
    widths = [max(len(x) for x in col) for col in zip(heads, *rows)]
    if title:
        print(f"\n{title}")
    for r in [heads, *rows]:
        print("  ".join(v.ljust(w) for v, w in zip(r, widths)))
    print(f"({len(rows)} rows)")
    return rows

def parser():
    p = argparse.ArgumentParser(description="Ethiopian Market Price Monitor")
    sub = p.add_subparsers(dest="cmd", required=True)
    base = argparse.ArgumentParser(add_help=False)
    for name, default in [("commodity", "Barley"), ("unit", "100 KG"), ("price-type", "Retail"),
                          ("currency", "ETB"), ("market1", "Abomsa"), ("market2", "Negele"),
                          ("area", "Oromia")]:
        base.add_argument("--" + name, default=default)
    base.add_argument("--flags", nargs="+", default=["actual"])
    base.add_argument("--start", type=month, default=month("2025-01"))
    base.add_argument("--end", type=month, default=month("2025-12"))
    base.add_argument("--threshold", type=float, default=10.0, help="large change, percent")
    for c in ["history", "compare", "rule", "changes", "coverage", "summary"]:
        sub.add_parser(c, parents=[base])
    sub.add_parser("queue")
    sub.add_parser("cases")
    f = sub.add_parser("file")
    f.add_argument("obs_id", type=int)
    f.add_argument("priority", choices=["normal", "high"])
    f.add_argument("reason")
    r = sub.add_parser("resolve")
    r.add_argument("case_id", type=int)
    r.add_argument("decision", choices=["Keep", "Follow up", "Insufficient evidence"])
    r.add_argument("reason")
    return p

def main(argv=None):
    p = parser()
    a = p.parse_args(argv)
    v = vars(a)
    if "start" in v and a.start > a.end:
        p.error("--start must not be after --end")
    with psycopg.connect(autocommit=True) as conn:
        if "start" in v:
            print(f"Series: {a.commodity}, {a.unit}, {a.price_type}, {a.currency}. "
                  f"Source flags included: {', '.join(a.flags)}")
        if a.cmd == "history":
            show(conn, q.HISTORY, v, f"Price history: {a.market1}")
        elif a.cmd == "compare":
            n = len(show(conn, q.COMPARE, v, f"{a.market1} (1) minus {a.market2} (2)"))
            show(conn, q.EXCLUDED, v, "Excluded months")
            print(f"Matched months: {n}")
        elif a.cmd == "rule":
            show(conn, q.QUARTERS, v, f"Cheaper market by quarter: 1={a.market1}, 2={a.market2}")
            show(conn, q.COMPARE, v, "Source observations behind the counts")
        elif a.cmd == "changes":
            for name in (a.market1, a.market2):
                show(conn, q.CHANGES, {**v, "market1": name},
                     f"{name}: monthly changes of at least {a.threshold}%")
        elif a.cmd == "coverage":
            show(conn, q.COVERAGE, v, f"Coverage in {a.area}")
        elif a.cmd == "summary":
            show(conn, q.SUMMARY, v, "Monthly summary of all markets")
        elif a.cmd == "queue":
            show(conn, review.QUEUE)
        elif a.cmd == "cases":
            show(conn, review.STATUS)
        elif a.cmd == "file":
            case, new = review.file_case(conn, a.obs_id, a.priority, a.reason)
            print(f"Opened case {case}" if new else f"Open case {case} already exists")
        elif a.cmd == "resolve":
            if not review.resolve_case(conn, a.case_id, a.decision, a.reason):
                sys.exit(f"Case {a.case_id} is not open. Nothing changed.")
            print(f"Case {a.case_id} resolved")

if __name__ == "__main__":
    try:
        main()
    except psycopg.Error as e:
        sys.exit(f"Database refused the action: {e.diag.message_primary or e}")
