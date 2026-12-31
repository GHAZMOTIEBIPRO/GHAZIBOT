"""Local historical comparison only. One regular session, unadjusted 5min bars."""
import csv
import io
import json
import math
from datetime import datetime, timedelta
import sys

from .v10_research import ET


def compare(symbol, day, csv_text, alpaca=None):
    opening = datetime.fromisoformat(day+"T09:30:00").replace(tzinfo=ET)
    expected = {int((opening+timedelta(minutes=i*5)).timestamp()*1000) for i in range(78)}

    def select(pairs):
        book = {}
        for stamp,close in pairs:
            if stamp not in expected:
                continue
            if stamp in book or not math.isfinite(close) or close <= 0:
                raise ValueError("duplicate or invalid close")
            book[stamp] = close
        return book

    def convert(row):
        stamp = datetime.fromisoformat(row["timestamp"])
        if stamp.tzinfo is None or row["symbol"] != symbol:
            raise ValueError("symbol or timestamp")
        return stamp.timestamp()*1000, row["close"]

    right = select((int(r["t"]),float(r["c"])) for r in csv.DictReader(io.StringIO(csv_text)))
    result = dict(symbol=symbol, session=day, massive=len(right), expected=len(expected),
                  independent_verified=False, redistribution_allowed=False, promotion_allowed=False)
    if alpaca is not None:
        left = select(map(convert,alpaca))
        overlap = left.keys() & right.keys()
        delta = [abs(left[k]-right[k])*10000/left[k] for k in overlap]
        result.update(alpaca=len(left), paired=len(delta), over_one_bp=sum(d>1 for d in delta),
                      max_bp=round(max(delta),4) if delta else None)
    return result


if __name__ == "__main__":
    print(json.dumps([compare(**row) for row in json.load(sys.stdin)],indent=2))
