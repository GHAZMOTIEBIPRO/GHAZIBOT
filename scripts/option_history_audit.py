"""GHAZI DATA INTELLIGENCE: ephemeral EOD archive audit. No intraday authority.
Source: Philipp D. Dubach (2025), MIT mirror at REV. No upstream code executed.
"""
import ast
import json
import os
import subprocess
import tempfile
from pathlib import Path

REV = "37f6c456fe1a4775c875673fb8ef907d5cd2fd66"
BASE = f"https://raw.githubusercontent.com/anahatsingh-ui/options-dataset-hist/{REV}"
UNIVERSE = {"SPY": (2008, 24681665), "QQQ": (2011, 15345882), "IWM": (2008, 13379573)}


def paper_fee():
    # Read the bot's constant without importing or executing any broker modules.
    path = Path(__file__).resolve().parents[1] / "options_radar/paper_session.py"
    fees = [ast.literal_eval(node.value) for node in ast.parse(path.read_text(encoding="utf-8")).body
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == "FEE_PER_CONTRACT_SIDE"]
    if len(fees) != 1 or not 0 <= fees[0] < 100:
        raise ValueError("missing paper fee")
    return fees[0]


def inspect_year(db, path, symbol, year):
    """Discard all copies of duplicate contract-days. Count usable EOD spreads separately."""
    return db.execute("""
        WITH samples AS (
            SELECT try_cast(date AS DATE) AS day, try_cast(expiration AS DATE) AS expiry,
                   contract_id, symbol, strike, bid, ask, volume, open_interest,
                   count(*) OVER (PARTITION BY contract_id, try_cast(date AS DATE)) AS copies
            FROM read_parquet(?)
        ), checked AS (
            SELECT *, copies = 1 AND length(trim(contract_id)) > 0 AND symbol = ?
                AND year(day) = ? AND expiry >= day AND isfinite(strike) AND strike > 0
                AND isfinite(bid) AND isfinite(ask) AND ask > bid AND bid > 0
                AND volume >= 0 AND open_interest >= 0 AS usable
            FROM samples
        ), budget AS (
            SELECT *, usable AND expiry > day AND volume > 0 AND open_interest > 0
                AND round(ask * 100, 4) BETWEEN 200 AND 300
                AND regexp_full_match(trim(contract_id), symbol || '[0-9]{6}[CP][0-9]{8}')
                AND substr(trim(contract_id), length(symbol)+1, 6) = strftime(expiry, '%y%m%d')
                AND abs(try_cast(right(trim(contract_id), 8) as BIGINT) - strike * 1000) < 0.01
                AS candidate
            FROM checked
        )
        SELECT count(*), count(*) FILTER (WHERE usable), count(DISTINCT day) FILTER (WHERE usable),
               count(*) FILTER (WHERE copies > 1), count(*) FILTER (WHERE usable AND expiry > day),
               count(*) FILTER (WHERE candidate),
               coalesce(sum(round((ask - bid) * 100, 4)) FILTER (WHERE candidate), 0)
        FROM budget
    """, [str(path), symbol, year]).fetchone()


def regression(db, path):
    db.execute("""COPY (SELECT * FROM (VALUES
        ('SPY250103C00100000','2025-01-02','2025-01-03','SPY',100,1,2,1,1),
        ('crossed','2025-01-02','2025-01-03','SPY',100,3,2,1,1),
        ('dup','2025-01-02','2025-01-03','SPY',100,1,2,1,1),
        ('dup','2025-01-02','2025-01-03','SPY',100,1,2,1,1))
        t(contract_id,date,expiration,symbol,strike,bid,ask,volume,open_interest))
        TO ? (FORMAT PARQUET)""", [str(path)])
    assert inspect_year(db, path, "SPY", 2025) == (4, 1, 1, 2, 1, 1, 100)
    path.unlink()


def run():
    import duckdb

    fee = paper_fee()
    report = dict(fee_per_side_usd=fee, assumed_multiplier=100, revision=REV, frequency="EOD", research_only=True, execution_authority=False,
                  intraday_eligible=False, symbols={})
    with tempfile.TemporaryDirectory() as folder, duckdb.connect(":memory:") as db:
        db.execute("SET threads=2")
        db.execute("SET memory_limit='2GB'")
        db.execute("SET autoinstall_known_extensions=false")
        db.execute("SET autoload_known_extensions=false")
        path = Path(folder) / "year.parquet"
        regression(db, path)
        for symbol, (start, expected) in UNIVERSE.items():
            counts = [0] * 7
            failures = []
            for year in range(start, 2026):
                url = f"{BASE}/{symbol.lower()}/options_{year}.parquet"
                try:
                    subprocess.run(["curl", "--fail", "--silent", "--show-error", "--max-time", "65",
                                    "--retry", "1", "--max-filesize", "110000000", "-o", str(path), url],
                                   check=True, timeout=140)
                    result = inspect_year(db, path, symbol, year)
                    if not result[1]:
                        failures.append(year)
                    counts = [x + y for x, y in zip(counts, result)]
                except (subprocess.SubprocessError, duckdb.Error, OSError) as exc:
                    print(symbol, year, type(exc).__name__, str(exc)[:120], flush=True)
                    failures.append(year)
                finally:
                    path.unlink(missing_ok=True)
            stats = dict(zip(("rows", "two_sided", "sessions", "duplicates", "unexpired_two_sided"), counts))
            # Every qualifying contract-day gets equal weight. No fill or future price inferred.
            stats.update(budget_observations=counts[5], mean_spread_plus_fees_usd=(
                round(counts[6] / counts[5] + 2 * fee, 2) if counts[5] else None))
            stats.update(expected=expected, missing_or_invalid=failures, complete=not failures and counts[0] == expected)
            report["symbols"][symbol] = stats
            print(symbol, stats, flush=True)
    return report


if __name__ == "__main__":
    output = run()
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
        print("### تدقيق أرشيف الإغلاق اليومي · بحث فقط\n", file=summary)
        print("المصدر Philipp D. Dubach · MIT · لا يشمل أسعارًا لحظية أو تنفيذًا", file=summary)
        print("\n```json\n" + json.dumps(output, indent=2) + "\n```", file=summary)
    if not all(item["complete"] for item in output["symbols"].values()):
        raise SystemExit("Incomplete archive. Do not promote.")
