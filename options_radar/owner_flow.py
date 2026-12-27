"""Private completed-bar flow. Adapted ta and TA-Lib routines, see docs/OWNER_FLOW_LICENSES.txt.
No execution, price targets, scoring or trader identity inference.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

from options_radar.bar_aggregation import aggregate

RIYADH = ZoneInfo("Asia/Riyadh")


def measures(rows):
    """Up to 400 consecutive closed bars. A/D and OBV expressed as five-bar changes."""
    if len(rows) < 20:
        return None
    rows = rows[-400:]
    for r in rows:
        h, low, c, v = (r.get(k) for k in ("high", "low", "close", "volume"))
        if (any(type(n) not in (float, int) or not math.isfinite(n) for n in (h, low, c, v))
                or not 0 < low <= c <= h or v < 0):
            return None
    high, low, close, volume = (pd.Series([r[k] for r in rows], dtype=float)
                                for k in ("high", "low", "close", "volume"))
    # ta: zero range gives no directional contribution. No denominator means no reading.
    clv = ((close - low) - (high - close)) / (high - low)
    mfv = clv.fillna(0.0) * volume
    total = volume.rolling(20, min_periods=20).sum().iloc[-1]
    if not total or not math.isfinite(total):
        return None
    cmf = float(mfv.rolling(20, min_periods=20).sum().iloc[-1] / total)
    ad = mfv.cumsum()
    # TA-Lib OBV: an unchanged close does not count as buying.
    prev_real, prev_obv = close.iloc[0], volume.iloc[0]
    obv = []
    for real, vol in zip(close, volume, strict=True):
        if real > prev_real:
            prev_obv += vol
        elif real < prev_real:
            prev_obv -= vol
        obv.append(prev_obv)
        prev_real = real
    obv5, ad5 = float(obv[-1] - obv[-6]), float(ad.iloc[-1] - ad.iloc[-6])
    if not all(math.isfinite(n) for n in (cmf, ad5, obv5)):
        return None
    direction = 1 if min(cmf, ad5, obv5) > 0 else -1 if max(cmf, ad5, obv5) < 0 else 0
    ema = close.ewm(span=200, min_periods=200, adjust=False).mean().iloc[-1]
    return {"cmf": cmf, "ad5": ad5, "obv5": obv5, "direction": direction,
            "ema200": float(ema) if math.isfinite(ema) else None, "close": float(close.iloc[-1])}


def summarize(frames, sessions, cutoff):
    """An absent or incomplete slot breaks history. Only overnight and holiday gaps are allowed."""
    result = {}
    for frame, minutes in (("5m", 5), ("15m", 15)):
        rows = frames.get(frame, [])
        if not rows:
            continue
        end_times = []
        step = timedelta(minutes=minutes)
        for start, stop in reversed(sessions):
            end = min(stop, start + ((cutoff - start) // step) * step)
            while end > start and len(end_times) < 400:
                end_times.append(end)
                end -= step
            if len(end_times) == 400:
                break
        valid = []
        for bar, expected in zip(reversed(rows), end_times, strict=False):
            if (bar.get("bars_5m") != minutes // 5 or bar.get("partial")
                    or datetime.fromisoformat(bar["end"]) != expected):
                break
            valid.append(bar)
        calc = measures(valid[::-1])
        if calc:
            result[frame] = {**calc, "end": end_times[0].isoformat()}
    return result


def from_iex(bars, sessions, at):
    """Convert one IEX series. Reject duplicate timestamps, not just wrong counts."""
    clean = []
    seen = set()
    for b in bars:
        t = datetime.fromisoformat(b["t"].replace("Z", "+00:00"))
        if not t.tzinfo or t.second or t.microsecond or t.minute % 5 or t in seen:
            return {}
        seen.add(t)
        clean.append({**b, "t": t})
    frames = {k: aggregate(clean, sessions, k, at) for k in ("5m", "15m")}
    return summarize(frames, sessions, at)


def lines(data, now=None):
    """Only describe the underlying. Never classify an institution or the side of a trade."""
    out = []
    for frame, minutes in (("5m", 5), ("15m", 15)):
        row = data.get(frame)
        if not row:
            continue
        end = datetime.fromisoformat(row["end"])
        if now is not None and not timedelta() <= now - end < timedelta(minutes=minutes):
            continue
        label = {1: "ضغط تجميع محتمل", -1: "ضغط تصريف محتمل", 0: "قراءة مختلطة"}[row["direction"]]
        ema = row["ema200"]
        position = ("فوق" if row["close"] > ema else "تحت" if row["close"] < ema else "عند") if ema else ""
        suffix = f" • {position} EMA200" if ema else ""
        out.append(f"{minutes}د • {end.astimezone(RIYADH):%d/%m %H:%M} الرياض • {label}{suffix}")
        out.append(f"CMF20 {row['cmf']:+.3f} • تغيّر 5 شموع: OBV {row['obv5']:+,.0f} • A/D {row['ad5']:+,.0f}")
    return out
