"""Local research archive and isolated chronological baseline; never a trading engine."""
import argparse
import datetime as dt
import hashlib
import json
import math
import os
import re
import sqlite3
from pathlib import Path

from .v4 import FIELDS, audit_bars, read_json, timestamp

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
 id INTEGER PRIMARY KEY, source TEXT NOT NULL, feed TEXT NOT NULL,
 symbol TEXT NOT NULL, kind TEXT NOT NULL, day TEXT NOT NULL,
 start TEXT NOT NULL, end TEXT NOT NULL, digest TEXT NOT NULL,
 rights_ref TEXT NOT NULL, missing INTEGER NOT NULL,
 UNIQUE(source, feed, symbol, day)
);
CREATE TABLE IF NOT EXISTS bars (
 session_id INTEGER NOT NULL REFERENCES sessions(id), t TEXT NOT NULL,
 o REAL NOT NULL, h REAL NOT NULL, l REAL NOT NULL, c REAL NOT NULL,
 v REAL NOT NULL, PRIMARY KEY(session_id, t)
);
"""
MAX_SESSIONS = 366
LABEL = re.compile(r"[a-z0-9_-]{1,40}\Z")
SYMBOL = re.compile(r"[A-Z0-9.:-]{1,32}\Z")
OCC = re.compile(r"[A-Z0-9]{1,6}\d{6}[CP]\d{8}\Z")


def connect(path=None):
    """Persistent archive lives outside the project tree with owner-only access."""
    if path is None:
        conn = sqlite3.connect(":memory:")
    else:
        target = Path(path).expanduser().absolute()
        root = Path(__file__).resolve().parent.parent
        resolved = target.resolve()
        if root == resolved or root in resolved.parents or target.is_symlink():
            raise ValueError("archive outside repository required")
        if not target.parent.is_dir() or target.parent.is_symlink():
            raise ValueError("create a private archive directory first")
        if target.parent.stat().st_mode & 0o077:
            raise ValueError("archive directory must be private (0700)")
        fd = os.open(target, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            if os.fstat(fd).st_mode & 0o077:
                raise ValueError("archive file must be private (0600)")
        finally:
            os.close(fd)
        conn = sqlite3.connect(target)
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(SCHEMA)
    return conn


def validate_session(payload):
    if not isinstance(payload, dict):
        raise ValueError("session object")
    source, feed, symbol, kind = (payload[k] for k in ("source", "feed", "symbol", "kind"))
    if (not isinstance(source, str) or not LABEL.fullmatch(source)
            or not isinstance(feed, str) or not LABEL.fullmatch(feed)
            or not isinstance(symbol, str) or not SYMBOL.fullmatch(symbol)
            or kind not in ("stock", "option")):
        raise ValueError("source/feed/symbol/kind")
    if kind == "option" and not OCC.fullmatch(symbol):
        raise ValueError("compact OCC contract symbol required")
    start, end = timestamp(payload["start"]), timestamp(payload["end"])
    if start.date() != end.date() or not start <= end:
        raise ValueError("one UTC session day required")
    report, bars = audit_bars(payload["bars"], start.isoformat(), end.isoformat())
    if report["issues"] or not bars:
        raise ValueError("malformed, duplicate or empty data; correct at source")
    if any(abs(value) > 10**12 for bar in bars.values() for value in bar.values()):
        raise ValueError("numeric magnitude exceeds audit bound")
    rows = [(t.isoformat(), *(bar[k] for k in FIELDS)) for t, bar in sorted(bars.items())]
    digest = hashlib.sha256(json.dumps([source, feed, symbol, kind, start.isoformat(),
                                       end.isoformat(), rows], separators=(",", ":"),
                                      allow_nan=False).encode()).hexdigest()
    return source, feed, symbol, kind, start, end, report, rows, digest


def ingest(conn, payload, rights_ref):
    """An operator's explicit rights reference is an attestation, not license validation."""
    if not isinstance(rights_ref, str) or not rights_ref.strip() or len(rights_ref) > 300:
        raise ValueError("rights reference required")
    source, feed, symbol, kind, start, end, report, rows, digest = validate_session(payload)
    tag = (source, feed, symbol, start.date().isoformat())
    with conn:
        old = conn.execute("SELECT digest, rights_ref FROM sessions WHERE source=? AND feed=? AND symbol=? AND day=?", tag).fetchone()
        if old:
            if old != (digest, rights_ref):
                raise ValueError("conflicting session; archive unchanged")
            return dict(report, idempotent=True, rights_verified=False, execution_grade=False)
        if conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] >= MAX_SESSIONS:
            raise ValueError("archive session cap")
        cur = conn.execute(
            "INSERT INTO sessions(source,feed,symbol,kind,day,start,end,digest,rights_ref,missing) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (source, feed, symbol, kind, tag[3], start.isoformat(), end.isoformat(), digest, rights_ref, report["missing_minutes"]))
        conn.executemany("INSERT INTO bars VALUES(?,?,?,?,?,?,?)", [(cur.lastrowid, *row) for row in rows])
    return dict(report, idempotent=False, rights_verified=False, execution_grade=False)


def resample(rows, width):
    if width not in (1, 5, 15):
        raise ValueError("width")
    by_time = {timestamp(r[0]): r for r in rows}
    result = []
    for t in sorted(by_time):
        if t.minute % width:
            continue
        group = [by_time.get(t + dt.timedelta(minutes=i)) for i in range(width)]
        if any(row is None for row in group):
            continue
        result.append((t, group[0][1], max(row[2] for row in group),
                       min(row[3] for row in group), group[-1][4], sum(row[5] for row in group)))
    return result


def sessions(conn, source, feed, symbol, width):
    out = []
    for sid, day, kind in conn.execute(
            "SELECT id,day,kind FROM sessions WHERE source=? AND feed=? AND symbol=? ORDER BY day",
            (source, feed, symbol)):
        rows = conn.execute("SELECT t,o,h,l,c,v FROM bars WHERE session_id=? ORDER BY t", (sid,)).fetchall()
        out.append((day, kind, resample(rows, width)))
    return out


def baseline_rows(grouped, width):
    """Completed two-bar signal, next contiguous bar's open-to-close proxy."""
    out = []
    step = dt.timedelta(minutes=width)
    for day, kind, bars in grouped:
        if kind != "stock":
            raise ValueError("stock-only baseline: option fill and contract assumptions unresolved")
        for a, b, c in zip(bars, bars[1:], bars[2:]):
            if b[0] - a[0] != step or c[0] - b[0] != step:
                continue
            signal = (b[4] > a[4]) - (b[4] < a[4])
            outcome = c[4] / c[1] - 1
            if math.isfinite(outcome):
                out.append((day, signal, outcome))
    return out


def score(rows, rule, cost_bps):
    active = []
    for _, signal, target in rows:
        prediction = signal if rule == "momentum" else -signal
        if prediction:
            active.append((prediction, target))
    correct = sum(p * y > 0 for p, y in active)
    return {"opportunities": len(rows), "active": len(active), "correct": correct,
            "directional_accuracy": correct / len(active) if active else None,
            "mean_net_proxy_bps": sum(p * y * 10000 - cost_bps for p, y in active) / len(active) if active else None}


def benchmark(conn, source, feed, symbol, width, cost_bps=10):
    if type(cost_bps) not in (int, float) or not math.isfinite(cost_bps) or not 0 <= cost_bps <= 1000:
        raise ValueError("cost assumption")
    groups = sessions(conn, source, feed, symbol, width)
    report = {"session_count": len(groups), "width_minutes": width, "cost_bps_assumed": cost_bps,
              "research_only": True, "execution_grade": False, "rights_verified": False,
              "empirically_validated": False, "profitability_validated": False}
    if len(groups) < 3:
        return dict(report, status="insufficient_sessions")
    train = baseline_rows(groups[:-1], width)
    test = baseline_rows(groups[-1:], width)
    if len(train) < 20 or len(test) < 10:
        return dict(report, status="insufficient_opportunities")
    choices = {rule: score(train, rule, cost_bps) for rule in ("momentum", "reversal")}
    if not any(v["active"] >= 20 for v in choices.values()):
        return dict(report, status="insufficient_active_training")
    chosen = max(choices, key=lambda k: (choices[k]["directional_accuracy"] or 0, k))
    return dict(report, status="pilot_only", selected_rule=chosen,
                training_days=[g[0] for g in groups[:-1]], holdout_day=groups[-1][0],
                training=choices[chosen], holdout=score(test, chosen, cost_bps),
                fill_assumptions="next-bar open-to-close proxy; not executable prices or realized returns")


def summary(conn):
    series = conn.execute("SELECT source,feed,symbol,COUNT(*),SUM(missing) FROM sessions GROUP BY source,feed,symbol ORDER BY source,feed,symbol").fetchall()
    return {"sessions": conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0],
            "minute_bars": conn.execute("SELECT COUNT(*) FROM bars").fetchone()[0],
            "series": [{"source": s, "feed": f, "symbol": sym, "sessions": n, "missing_minutes": m,
                        "complete_5m": sum(len(g[2]) for g in sessions(conn, s, f, sym, 5)),
                        "complete_15m": sum(len(g[2]) for g in sessions(conn, s, f, sym, 15))}
                       for s, f, sym, n, m in series],
            "research_only": True, "execution_grade": False, "rights_verified": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", action="store_true", help="Show saved historical QC, no raw data")
    parser.add_argument("--db", help="Private local SQLite path outside repository")
    parser.add_argument("--import-session", action="append", default=[])
    parser.add_argument("--rights-ref", help="User-attested authorization reference for local storage")
    parser.add_argument("--confirm-storage-rights", action="store_true")
    parser.add_argument("--benchmark", nargs=3, metavar=("SOURCE", "FEED", "SYMBOL"))
    parser.add_argument("--width", type=int, choices=(5, 15), default=5)
    parser.add_argument("--cost-bps", type=float, default=10)
    args = parser.parse_args()
    if args.pilot:
        if args.db or args.import_session or args.benchmark:
            parser.error("pilot is an offline saved report")
        print(json.dumps(read_json(Path(__file__).with_name("archive_pilot_20261230.json")),
                         ensure_ascii=False, indent=2))
        return 0
    if args.import_session and (not args.db or not args.confirm_storage_rights or not args.rights_ref):
        parser.error("persistent import requires private DB and explicit rights confirmation")
    try:
        with connect(args.db) as conn:
            for path in args.import_session:
                ingest(conn, read_json(path), args.rights_ref)
            result = benchmark(conn, *args.benchmark, args.width, args.cost_bps) if args.benchmark else summary(conn)
    except (OSError, ValueError, TypeError, KeyError, OverflowError, sqlite3.Error, RecursionError):
        parser.error("invalid archive, input, conflicting session or storage permissions")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
