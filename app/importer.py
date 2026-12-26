"""Repeatable import. Usage: python -m app.importer [data_dir]"""
import csv, hashlib, sys
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
import psycopg

FLAGS = {"actual", "aggregate", "actual,aggregate"}
REQUIRED = ["date", "market_id", "commodity_id", "commodity", "category",
            "unit", "priceflag", "pricetype", "currency", "price"]

def check(row, markets):
    """Return (clean tuple, None) or (None, reason)."""
    for f in REQUIRED:
        if not (row.get(f) or "").strip():
            return None, f"missing {f}"
    try:
        day = date.fromisoformat(row["date"])
        market, item = int(row["market_id"]), int(row["commodity_id"])
        price = Decimal(row["price"])
        usd = Decimal(row["usdprice"]) if row.get("usdprice") else None
    except (ValueError, InvalidOperation):
        return None, "bad date or number"
    if not price.is_finite() or price <= 0:
        return None, "price is not positive"
    if usd is not None and (not usd.is_finite() or usd < 0):
        return None, "invalid usdprice"
    if market not in markets:
        return None, "unknown market_id"
    if row["priceflag"] not in FLAGS:
        return None, "unknown priceflag"
    return (day, market, item, row["unit"], row["pricetype"], row["currency"],
            row["priceflag"], price, usd), None

def run(conn, data_dir="data"):
    data_dir = Path(data_dir)
    price_file = data_dir / "wfp_food_prices_eth.csv"
    digest = hashlib.sha256(price_file.read_bytes()).hexdigest()
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("INSERT INTO import_batch (sha256) VALUES (%s) RETURNING import_id", [digest])
        batch = cur.fetchone()[0]
        markets = set()
        with open(data_dir / "wfp_markets_eth.csv", newline="", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                if r["admin2"]:
                    cur.execute("INSERT INTO zone VALUES (%s,%s) ON CONFLICT DO NOTHING",
                                [r["admin2"], r["admin1"]])
                cur.execute("INSERT INTO market VALUES (%s,%s,%s,%s,%s) ON CONFLICT (market_id) DO NOTHING",
                            [r["market_id"], r["market"], r["admin2"] or None,
                             r["latitude"] or None, r["longitude"] or None])
                markets.add(int(r["market_id"]))
        good, bad, seen, items = [], [], set(), {}
        with open(price_file, newline="", encoding="utf-8-sig") as f:
            for line, row in enumerate(csv.DictReader(f), start=2):
                clean, reason = check(row, markets)
                if clean and clean[:6] in seen:
                    reason = "duplicate row in file"
                if reason:
                    bad.append((batch, line, reason, str(row)))
                    continue
                seen.add(clean[:6])
                items[clean[2]] = (row["commodity"], row["category"])
                good.append((line, *clean, str(row)))
        cur.executemany("INSERT INTO commodity VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                        [(k, *v) for k, v in items.items()])
        cur.execute("""CREATE TEMP TABLE stage (line_no int, obs_date date, market_id int,
            commodity_id int, unit text, price_type text, currency text, price_flag text,
            price numeric, usd_price numeric, raw text) ON COMMIT DROP""")
        with cur.copy("COPY stage FROM STDIN") as copy:
            for r in good:
                copy.write_row(r)
        same_key = """o.obs_date=s.obs_date AND o.market_id=s.market_id AND o.commodity_id=s.commodity_id
            AND o.unit=s.unit AND o.price_type=s.price_type AND o.currency=s.currency"""
        # A stored observation is never overwritten. A different value is reported.
        cur.execute(f"""SELECT s.line_no, s.raw FROM stage s JOIN observation o ON {same_key}
            WHERE (o.price, o.price_flag) IS DISTINCT FROM (s.price, s.price_flag)""")
        bad += [(batch, n, "conflicts with stored observation", raw) for n, raw in cur.fetchall()]
        cur.execute("""INSERT INTO observation (obs_date, market_id, commodity_id, unit, price_type,
              currency, price_flag, price, usd_price, import_id)
            SELECT obs_date, market_id, commodity_id, unit, price_type, currency, price_flag,
              price, usd_price, %s FROM stage ORDER BY line_no
            ON CONFLICT (obs_date, market_id, commodity_id, unit, price_type, currency) DO NOTHING""",
                    [batch])
        loaded = cur.rowcount
        cur.executemany("INSERT INTO import_rejection VALUES (%s,%s,%s,%s)", bad)
        conflicts = sum(b[2].startswith("conflicts") for b in bad)
        present = len(good) - loaded - conflicts
        cur.execute("UPDATE import_batch SET loaded=%s, already_present=%s, rejected=%s WHERE import_id=%s",
                    [loaded, present, len(bad), batch])
        cur.execute("SELECT refresh_monthly()")
    return {"loaded": loaded, "already_present": present, "rejected": len(bad),
            "reasons": [(b[1], b[2]) for b in bad]}

if __name__ == "__main__":
    with psycopg.connect() as c:   # settings come from PG* environment variables
        result = run(c, *sys.argv[1:2])
    for line, reason in result.pop("reasons"):
        print(f"line {line}: {reason}")
    print(result)
