"""One-off check of the SEC latest-filings feed and of COGT/BBIO first-source timing (public SEC data).

Uses SEC_USER_AGENT when set, else the repository's declared research agent (scripts/probe_free_sources.py),
one request per form plus the registrant list, a few full-text searches and two submissions files - far
under SEC fair access. Prints counts only: entries per form, newest acceptance time and its age, issuer rows
resolved to a ticker (the Filer row of an issuer filing, the Subject row of a Schedule 13D), EFTS counts for
the old and new 13D names with the shape of their party lists, and for COGT and BBIO the latest 8-K filings
with EDGAR acceptance times and item codes (the first official source).
A refusal (401/403/451) from any SEC host stops every later SEC request; it is reported, never retried.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from options_radar import sec_current_feed as scf
from options_radar.sec_efts import _display_ticker
from scripts.probe_free_sources import DEFAULT_SEC_AGENT

REFUSAL = (401, 403, 451)


class _Refused(Exception):
    """An SEC host refused this agent earlier in the run."""


def _get(url: str, agent: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": agent, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=30) as r:  # fixed SEC hosts
        return r.read()


def main() -> int:
    own = (os.environ.get("SEC_USER_AGENT") or "").strip()
    agent = own or DEFAULT_SEC_AGENT
    now = datetime.now(timezone.utc)
    refused: dict = {}

    def get(url: str) -> bytes:
        if refused:
            raise _Refused
        try:
            return _get(url, agent)
        except urllib.error.HTTPError as exc:
            if exc.code in REFUSAL:
                refused.update({"http": exc.code, "host": urllib.parse.urlsplit(url).netloc})
            raise

    def failure(exc: Exception) -> dict:
        if isinstance(exc, _Refused):
            return {"skipped": "earlier refusal"}
        if isinstance(exc, urllib.error.HTTPError):
            return {"http": exc.code}
        return {"error": type(exc).__name__}

    try:
        reg = json.loads(get("https://www.sec.gov/files/company_tickers_exchange.json"))
    except (OSError, ValueError) as exc:
        # 2026-11-28: SEC refused the repository's generic noreply agent (403): a real contact is required
        print("SEC current probe:", json.dumps({**failure(exc), "agent": "owner secret" if own else "repo default"}))
        return 0
    rows = [[t, str(c).zfill(10), n, e] for c, n, t, e in reg["data"] if e and t]
    registry = {"fields": ["ticker", "cik", "name", "exchange"], "rows": rows}
    mapping = scf.cik_map(registry)
    report: dict = {"registry_rows": len(rows), "forms": {}}
    for form in scf.FORMS:
        try:
            xml = get(scf.FEED.format(form=form.replace(" ", "+"))).decode("utf-8", "replace")
        except (OSError, _Refused) as exc:
            report["forms"][form] = failure(exc)
            continue
        events = scf.parse(xml, mapping, now)
        newest = max((e["published"] for e in events if e["published"]), default=None)
        report["forms"][form] = {"issuer_rows_with_ticker": len(events), "newest_published": newest,
                                 "newest_age_min": round((now - datetime.fromisoformat(newest)).total_seconds() / 60, 1)
                                 if newest else None}
    # Schedules 13D/13G: which form names and entry roles the feed returns today (counts only). The 2024
    # structured-data rule moved these schedules to XML; their EDGAR names differ from "SC 13D".
    names: dict = {}
    for kind in ("SC 13D", "SCHEDULE 13D", "SC 13G", "SCHEDULE 13G"):
        try:
            xml = get(scf.FEED.format(form=kind.replace(" ", "+"))).decode("utf-8", "replace")
        except (OSError, _Refused) as exc:
            names[kind] = failure(exc)
            continue
        roles: dict[str, int] = {}
        forms: dict[str, int] = {}
        newest = None
        for title, updated in re.findall(r"<title>([^<]*)</title>.*?<updated>([^<]*)</updated>", xml, re.DOTALL):
            m = scf.TITLE.match(title.strip())
            if not m:
                continue
            roles[m.group("role")] = roles.get(m.group("role"), 0) + 1
            forms[m.group("form")] = forms.get(m.group("form"), 0) + 1
            newest = max(newest or updated, updated)
        names[kind] = {"entries": sum(roles.values()), "roles": roles, "forms": forms, "newest": newest}
    report["schedule_13dg"] = names
    # Full-text search (EFTS): which 13D name finds recent schedules (same phrase, last 30 days), and how
    # many parties a schedule hit names and how many of them are listed (counts only, no names).
    efts: dict = {}
    start = (now - timedelta(days=30)).date().isoformat()
    for kind in ("SC 13D", "SCHEDULE 13D", "SC 13D,SCHEDULE 13D"):
        query = urllib.parse.urlencode({"q": '"board"', "forms": kind, "startdt": start,
                                        "enddt": now.date().isoformat()})
        try:
            payload = json.loads(get(f"https://efts.sec.gov/LATEST/search-index?{query}"))
            total = (payload.get("hits") or {}).get("total") or {}
            hits = (payload.get("hits") or {}).get("hits") or []
            forms_seen: dict[str, int] = {}
            shapes: dict[str, int] = {}
            for hit in hits:
                source = hit.get("_source") or {}
                name = str(source.get("form") or "")
                forms_seen[name] = forms_seen.get(name, 0) + 1
                parties = [str(p) for p in source.get("display_names") or []]
                listed = [i for i, p in enumerate(parties) if _display_ticker(p)]
                shape = f"parties={len(parties)} listed={len(listed)} first_listed={bool(listed) and listed[0] == 0}"
                shapes[shape] = shapes.get(shape, 0) + 1
            efts[kind] = {"total": total.get("value"), "page_forms": forms_seen, "page_party_shapes": shapes}
        except (OSError, ValueError, AttributeError, _Refused) as exc:  # timeout, non-JSON, odd shape
            efts[kind] = failure(exc)
    report["efts_13d"] = efts
    for symbol in ("COGT", "BBIO"):
        cik = next((r[1] for r in rows if r[0] == symbol), None)
        if not cik:
            report[symbol] = "not in SEC registrant list"
            continue
        try:
            sub = json.loads(get(f"https://data.sec.gov/submissions/CIK{cik}.json"))
        except (OSError, ValueError, _Refused) as exc:
            report[symbol] = failure(exc)
            continue
        recent = sub["filings"]["recent"]
        eightk = [{"form": f, "accepted": a, "items": i} for f, a, i in
                  zip(recent["form"], recent["acceptanceDateTime"], recent.get("items", [""] * len(recent["form"])),
                      strict=False) if f in ("8-K", "6-K")][:6]
        report[symbol] = {"cik": cik, "name": sub.get("name"), "latest_8k": eightk}
    report["refused"] = refused or None
    print("SEC current probe:", json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
