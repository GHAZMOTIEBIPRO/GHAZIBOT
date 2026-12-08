"""Render every BLACK BOX Telegram message type from SYNTHETIC data (no network, no market data).

Usage: python -m scripts.render_message_samples [--out docs/TELEGRAM_UX_SAMPLES_AFTER.md]
Shows what the owner would see (HTML tags removed, bidi marks removed). All tickers, prices and events
are invented for layout review; none is a real quote or a real filing.
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
NOW = datetime(2026, 11, 30, 15, 15, tzinfo=timezone.utc)  # 10:15 New York


def plain(text: str) -> str:
    text = re.sub(r"<a href=\"[^\"]*\">([^<]*)</a>", r"[\1]", text)
    text = re.sub(r"</?(b|i|code|u|s)>", "", text)
    for mark in (chr(0x200F), chr(0x200E)):
        text = text.replace(mark, "")
    return text.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")


def _opt(contract, root, typ, strike, expiry, dte, cls, reasons, **kw):
    base = {"contract": contract, "root": root, "underlying": root.rstrip("WP") if root in ("SPXW", "NDXP") else root,
            "type": typ, "strike": strike, "expiry": expiry, "dte": dte, "class": cls, "class_reasons": reasons,
            "bid": 3.10, "ask": 3.15, "mid": 3.125, "spread_pct": 0.016, "volume": 3002.0, "open_interest": 3811.0,
            "open_interest_date": "2026-11-27", "delta": 0.52, "iv": 0.36, "greeks_source": "provider_indicative",
            "contract_size": 100.0, "quote_time": "2026-11-30T15:14:12+00:00"}
    base.update(kw)
    base["multiplier"] = base["contract_size"]
    return base


def options_result():
    rows = [
        _opt("NFLX270115C00620000", "NFLX", "CALL", 620.0, "2027-01-15", 46, "CONFIRMED_BY_AVAILABLE_DATA",
             ["Vol/OI 0.79", "volume 6.2x bucket median", "underlying +0.85% in the same direction"]),
        _opt("SPXW261130P06800000", "SPXW", "PUT", 6800.0, "2026-11-30", 0, "UNUSUAL_ACTIVITY", ["Vol/OI 2.4"],
             bid=2.40, ask=2.50, spread_pct=0.041, volume=12450.0, open_interest=5180.0, delta=-0.18, iv=0.21,
             greeks_source="model_black76_forward"),
        _opt("GOOGL261204C00250000", "GOOGL", "CALL", 250.0, "2026-12-04", 4, "UNUSUAL_ACTIVITY",
             ["volume 5.4x bucket median"], bid=1.95, ask=2.05, spread_pct=0.05, volume=2210.0, open_interest=None,
             delta=0.41, iv=0.29, contract_size=None),
    ]
    more = [
        _opt("SPY261202C00690000", "SPY", "CALL", 690.0, "2026-12-02", 2, "UNUSUAL_ACTIVITY", ["Vol/OI 1.9"],
             bid=1.12, ask=1.14, volume=18400.0, open_interest=9700.0, delta=0.38, iv=0.14),
        _opt("QQQ261130P00610000", "QQQ", "PUT", 610.0, "2026-11-30", 0, "UNUSUAL_ACTIVITY", ["volume 4.8x bucket median"],
             bid=0.85, ask=0.87, volume=22100.0, open_interest=14800.0, delta=-0.27, iv=0.19),
        _opt("GOOG261218P00240000", "GOOG", "PUT", 240.0, "2026-12-18", 18, "UNUSUAL_ACTIVITY", ["Vol/OI 1.3"],
             bid=3.80, ask=3.95, volume=1500.0, open_interest=1150.0, delta=-0.33, iv=0.31),
        _opt("NDXP261204C21500000", "NDXP", "CALL", 21500.0, "2026-12-04", 4, "UNUSUAL_ACTIVITY", ["Vol/OI 3.1"],
             bid=118.0, ask=121.0, spread_pct=0.025, volume=640.0, open_interest=205.0, delta=0.44, iv=0.22,
             greeks_source="model_black76_forward"),
        _opt("NFLX261211C00062500", "NFLX", "CALL", 62.5, "2026-12-11", 11, "UNUSUAL_ACTIVITY",
             ["volume 3.9x bucket median"], bid=2.95, ask=3.00, volume=4100.0, open_interest=2900.0, delta=0.49,
             iv=0.38),
        _opt("SPXW261201C06850000", "SPXW", "CALL", 6850.0, "2026-12-01", 1, "UNUSUAL_ACTIVITY", ["Vol/OI 2.2"],
             bid=4.10, ask=4.30, volume=9100.0, open_interest=4100.0, delta=0.29, iv=0.17,
             greeks_source="model_black76_forward"),
    ]
    return {"ranked": {"0DTE": [rows[1], more[1]], "1DTE": [more[5]], "2-7": [rows[2], more[0], more[3]],
                       "8-30": [more[4], more[2]], "31-60": [rows[0]]},
            "coverage": {"contracts_seen": 66694, "unique_two_sided": 52166, "eligible": 39149,
                         "roots": ["GOOGL", "NFLX", "SPXW"] + [f"R{i}" for i in range(21)], "expiries": 171},
            "freshness": {"newest_quote": "2026-11-30T15:14:52+00:00", "age_s": 8.0}, "in_session": True,
            "budget": {"budget_usd": [200.0, 300.0], "max_quote_age_s": 900.0, "in_session": True,
                       "funnel": {"scanned": 66694, "two_sided": 52166, "screenable": 30210, "in_budget": 1840,
                                  "with_activity": 12},
                       "decision": "CANDIDATES", "stopped_at": None, "today_0dte": [{**rows[1], "cost_usd": 250.0}],
                       "later": [{**more[4], "cost_usd": 300.0}]}}


def smallcap_rows():
    return [{"symbol": "ABCD", "stage": "BREAKOUT_WATCH", "stage_ar": "مراقبة اختراق", "price": 4.62, "move_pct": 18.4,
             "rvol_time_adjusted": 6.3, "levels": {"trigger": 4.80, "targets": [5.10, 5.45, 5.80], "invalidation": 4.20},
             "risk_flags": [], "score": 71, "tier": "MAIN",
             "explosion": {"tier": "MAIN", "shares_bucket": "10M_TO_50M", "flags": [],
                           "outstanding_value_approx_usd": 85_470_000},
             "sec_risk": {"dilution": "CAPACITY_ONLY", "filings": {"SHELF_REGISTERED": {"filed": "2026-10-02"}},
                          "other_risks": {}, "shares_outstanding": {"shares": 18500000, "as_of": "2026-11-03"},
                          "public_float": {"usd": 41_200_000.0, "as_of": "2026-06-30"}, "short_interest": "GATED",
                          "float_shares": "UNKNOWN", "halt_status": "UNKNOWN", "opportunity_confirmed": False}},
            {"symbol": "WXYZ", "stage": "EARLY_ACTIVITY", "stage_ar": "نشاط مبكر", "price": 1.87, "move_pct": 7.1,
             "rvol_time_adjusted": 3.4, "levels": {"trigger": 2.05, "targets": [2.30], "invalidation": 1.70},
             "risk_flags": ["reverse_split_recent"], "score": 55,
             "sec_risk": {"dilution": "UNKNOWN", "filings": {}, "other_risks": {}, "shares_outstanding": None,
                          "float_shares": "UNKNOWN", "halt_status": "UNKNOWN", "opportunity_confirmed": False}}]


def news_record():
    return {"symbol": "TEST", "headline": "8-K TEST CORP (SYNTHETIC): Item 1.01 Entry into a Material Definitive Agreement",
            "source": "SEC EDGAR", "provider": "sec", "url": "https://www.sec.gov/", "published": "2026-11-27T13:05:00+00:00",
            "first_seen_at": "2026-11-27T13:06:10+00:00", "bias": "POSITIVE", "age_minutes": 1.2, "reaction": None,
            "reaction_state": "UNPRICED", "material_reasons": ["اتفاقية جوهرية"], "source_class": "OFFICIAL"}


def premarket():
    import test_premarket_report as t

    from options_radar import premarket_map as pm
    from options_radar import premarket_report as report

    maps = t._maps()
    slot = report.slot_for(datetime(2026, 11, 30, 13, 35, tzinfo=timezone.utc), True)
    details = pm.rank_details(maps, pinned=("SPY", "QQQ"))
    return report.render(maps, slot=slot, now=datetime(2026, 11, 30, 13, 35, tzinfo=timezone.utc),
                         session_date="2026-11-30", index_funds=("SPY", "QQQ"), detail_symbols=details, fetched=3,
                         attempted=4), maps


def session(maps):
    from scripts import run_session_tracker as rst

    nvda = maps["NVDA"]
    tracked = {"NVDA": {"events": [{"side": "CALL", "stage": "EARLY_ALERT", "level": nvda["call"]["trigger"],
                                    "at": "2026-11-30T14:45:00+00:00"},
                                   {"side": "CALL", "stage": "T1", "level": nvda["call"]["targets"][0]["value"],
                                    "at": "2026-11-30T15:05:00+00:00"}], "last_close": 112.4},
               "SPY": {"events": [], "last_close": 105.1}, "AMD": {"events": [], "last_close": 104.9}}
    events = [("NVDA", e) for e in tracked["NVDA"]["events"]]
    intraday = rst.build_messages("INTRADAY", maps, tracked, events, NOW, "2026-11-30", {})
    closes = {"NVDA": 113.0, "SPY": 105.4, "AMD": 104.2}
    post = rst.build_messages("POSTCLOSE", maps, tracked, [], datetime(2026, 11, 30, 21, 30, tzinfo=timezone.utc),
                              "2026-11-30", closes)
    return intraday, post


def iex():
    from scripts import run_iex_stream as rs

    alert = {"symbol": "NVDA", "side": "CALL", "close": 110.42, "trigger": 110.0, "rvol_iex": 2.1,
             "bucket_end": "2026-11-30T14:40:00+00:00", "latency_s": 6.4, "source": "stream"}
    return rs.text_for(alert, {"NVDA": "a1b2c3d4e5f6"})


def gamma():
    from options_radar import spx_runtime as rt
    from options_radar import tg_layout as ui

    ctx = {"root": "SPXW", "status": "RESEARCH_ONLY", "reference": 6812.4, "call_wall": 6850.0, "put_wall": 6775.0,
           "gamma_flip": 6805.9, "regime": "NEGATIVE", "observed_coverage": 0.97,
           "flip": {"band": 0.05, "crossings": [6805.9], "nearest": 6805.9}}
    refused = {"root": "NDXP", "status": "INSUFFICIENT_EVIDENCE", "reason": "CHAIN_OR_OI_QUALITY"}
    return ["\n".join([ui.title("📊", "غاما 0DTE"), rt.compact_context(ctx), "",
                       rt.compact_context(refused), "", ui.note("بحث فقط؛ بيانات إرشادية غير تنفيذية.")])]


def private_scan():
    from scripts import private_market_scan as pms

    key = next(iter(pms.SETUP_AR))
    rows = [{"symbol": sym, "direction": d, "feed": feed, "official_catalyst": cat,
             "momentum": {"change_pct": chg, "rvol_same_time": rv, "prior_high": hi, "prior_low": lo,
                          "last_bar_end": "2026-11-30T15:05:00Z"},
             "setup": {key: True}}
            for sym, d, feed, cat, chg, rv, hi, lo in (
                ("ABCD", "UP", "sip", "2026-11-27", 12.4, 4.2, 5.1, 4.6),
                ("WXYZ", "DOWN", "iex", None, -8.1, 2.9, 18.2, 16.9))]
    cov = {"excluded": {"STALE_LAST_BAR": 1}, "mode": "FULL_MARKET", "pick_basis": "absolute_change",
           "universe": 6095, "with_snapshots": 6094, "with_daily_bars": 118, "history_requested": 120,
           "liquid": 420, "shortlist": 120, "measured": 2}
    return [pms.message(rows, cov)]


def build() -> list[tuple[str, list[str]]]:
    from scripts import run_options_hunter as h
    from scripts import run_smallcap_scan as small
    from scripts import send_news_flash_24x7 as flash

    pre, maps = premarket()
    intraday, post = session(maps)
    cov = {"universe": 3367, "snapshots": 3366, "prefiltered": 421, "eligible": 420, "isolated_under_050": 37}
    return [("A. خبر جوهري", [flash.format_message(news_record())]),
            ("B. رصد عقود الخيارات (ملخص)", h.render(options_result(), NOW, only=("UNUSUAL_ACTIVITY", "CONFIRMED_BY_AVAILABLE_DATA"))),
            ("C. رادار الأسهم الصغيرة", small.message(smallcap_rows(), NOW, cov)),
            ("D. تقرير ما قبل الافتتاح", pre),
            ("E1. تحديث أثناء الجلسة", intraday),
            ("E2. رصد لحظي IEX", [iex()]),
            ("F. محاسبة ما بعد الإغلاق", post),
            ("G. غاما 0DTE (/gamma)", gamma()),
            ("H. فحص السوق الخاص", private_scan())]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    parts = ["# عينات رسائل BLACK BOX — بيانات اصطناعية فقط", ""]
    for title, texts in build():
        total = sum(len(t) for t in texts)
        lines = sum(t.count("\n") + 1 for t in texts)
        longest = max(len(x) for t in texts for x in plain(t).split("\n"))
        parts += [f"## {title}", f"رسائل: {len(texts)} | أحرف: {total} | أسطر: {lines} | أطول سطر: {longest}", ""]
        for t in texts:
            parts += ["```", plain(t), "```", ""]
    out = "\n".join(parts)
    if args.out:
        args.out.write_text(out, encoding="utf-8")
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
