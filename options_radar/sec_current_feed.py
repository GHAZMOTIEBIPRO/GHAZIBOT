"""SEC EDGAR "latest filings" Atom feed: the earliest official signal of an issuer event (8-K, 6-K, offerings).

Source: https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=<FORM>&output=atom - the SEC's own
feed of filings as EDGAR accepts them. Fair access: a declared User-Agent with a contact (SEC_USER_AGENT),
well under 10 requests/second (one request per form type per run). Without SEC_USER_AGENT nothing is fetched.

Times: `published` is EDGAR's acceptance time from the feed entry (the filing's publication on EDGAR);
`first_seen` is when this run read it. Neither is invented: a missing time stays None.
CIK -> ticker: the SEC registrant list kept on bot-state (scripts/build_sec_registry.py), else the
repository's reviewed map; a filer without a listed ticker is kept out (no guessing from names).
8-K item codes are labelled (e.g. 2.02 results, 3.02 unregistered sales = possible dilution, 1.01
material agreement); the label describes the filing type, never its price effect.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from options_radar import sec_forms

FEED = "https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type={form}&company=&dateb=&owner=include&start=0&count=100&output=atom"
# Schedule 13D under the name EDGAR uses since the structured-data rule; type "SC 13D" returns no entries
# here (options_radar/sec_forms.py). The type also matches amendments ("SCHEDULE 13D/A").
FORMS = ("8-K", "6-K", "424B5", "S-1", "SCHEDULE 13D")
REGISTRY_URL = "https://raw.githubusercontent.com/GHAZMOTIEBIPRO/GHAZIBOT/bot-state/runtime/public/data/sec_company_tickers.json"
ATOM = "{http://www.w3.org/2005/Atom}"
TITLE = re.compile(r"^(?P<form>[^ ]+(?: [^ ]+)?) - (?P<name>.+?) \((?P<cik>\d{10})\) \((?P<role>[^)]+)\)$")
ITEMS_AR = {"1.01": "اتفاق جوهري", "1.02": "إنهاء اتفاق جوهري", "2.01": "استحواذ أو تصرف بأصول", "2.02": "نتائج مالية",
            "2.03": "التزام مالي مباشر", "3.01": "إشعار شطب أو عدم امتثال إدراج", "3.02": "بيع أسهم غير مسجلة (تخفيف محتمل)",
            "3.03": "تعديل حقوق المساهمين", "5.02": "تغيير في الإدارة", "5.07": "تصويت المساهمين", "7.01": "إفصاح Reg FD",
            "8.01": "أحداث أخرى", "1.03": "إفلاس أو حراسة قضائية", "1.05": "حادث أمن سيبراني جوهري",
            "2.04": "تسريع التزام مالي", "2.05": "تكاليف خروج أو تسريح", "2.06": "انخفاض قيمة جوهري",
            "4.01": "تغيير المراجع الخارجي", "4.02": "عدم الاعتماد على قوائم مالية سابقة",
            "5.01": "تغيير السيطرة", "5.03": "تعديل النظام الأساسي"}
# How material each 8-K item or form is for the 24x7 news flash, from the SEC item's own meaning
# (scripts/send_news_flash_24x7.py sends >= 2). Routine items (results 2.02, officer changes 5.02,
# Reg FD 7.01, "other events" 8.01, votes, exhibits) stay below the flash line: in earnings season
# there are hundreds a day, and an item number does not say whether the content is market-moving.
ITEM_WEIGHT = {"1.03": 5, "3.01": 5, "4.02": 5, "1.05": 4, "2.01": 4, "2.04": 4, "3.02": 4, "5.01": 4,
               "1.01": 3, "1.02": 3, "2.05": 3, "2.06": 3, "3.03": 3, "4.01": 3,
               "2.02": 1, "2.03": 1, "5.02": 1, "5.03": 1, "5.07": 1, "7.01": 1, "8.01": 1, "9.01": 0}
FORM_WEIGHT = {"424B5": 4, "S-1": 3, "SC 13D": 3, "SC 13D/A": 1, "6-K": 1, "8-K": 1}
# Items and forms whose plain reading is adverse for holders (insolvency, delisting notice, restated
# accounts, new shares sold). Everything else is left undirected.
ADVERSE = {"1.03", "3.01", "4.02", "3.02", "424B5"}


def materiality(form: str, items: list[str] | tuple[str, ...]) -> tuple[int, str, list[str]]:
    """(weight, bias, Arabic reasons) of one SEC filing from its form and 8-K items; amendments rank one lower."""
    canonical = sec_forms.canonical_form(form)
    base = canonical.removesuffix("/A")
    scored = [(ITEM_WEIGHT.get(item, 1), item) for item in items]
    weight = max([FORM_WEIGHT.get(canonical, FORM_WEIGHT.get(base, 1))] + [w for w, _ in scored])
    if canonical.endswith("/A") and canonical != "SC 13D/A":
        weight -= 1
    adverse = base in ADVERSE or any(item in ADVERSE for item in items)
    reasons = [ITEMS_AR[item] for w, item in sorted(scored, reverse=True) if w >= 2 and item in ITEMS_AR]
    if not reasons and FORM_WEIGHT.get(canonical, 0) >= 2:
        reasons = [FORM_AR.get(canonical, canonical)]
    return max(0, weight), ("NEGATIVE" if adverse and weight >= 2 else "NEUTRAL"), reasons[:3]


FORM_AR = {"424B5": "نشرة طرح (تخفيف محتمل)", "S-1": "تسجيل طرح أسهم", "SC 13D": "حصة ملكية مؤثرة ≥5%",
           "SC 13D/A": "تعديل حصة ملكية مؤثرة ≥5%", "6-K": "إفصاح مُصدر أجنبي", "8-K": "حدث جوهري"}


def _issuer_role(form: str) -> str:
    """The entry role that names the issuer: "Subject" for Schedules 13D/13G, "Filer" for issuer filings."""
    return sec_forms.SUBJECT_ROLE if sec_forms.is_ownership_schedule(form) else "Filer"


def parse(atom_xml: str, cik_to_ticker: dict[str, str], now: datetime) -> list[dict[str, Any]]:
    root = ET.fromstring(atom_xml)
    out = []
    for entry in root.findall(f"{ATOM}entry"):
        title = (entry.findtext(f"{ATOM}title") or "").strip()
        m = TITLE.match(title)
        if not m or m.group("role") != _issuer_role(m.group("form")):
            continue  # holder ("Filed by") / reporting-owner duplicates of the same filing
        cik = m.group("cik")
        ticker = cik_to_ticker.get(cik) or cik_to_ticker.get(cik.lstrip("0"))
        if not ticker:
            continue
        summary = entry.findtext(f"{ATOM}summary") or ""
        items = sorted(set(re.findall(r"Item (\d\.\d\d)", summary)))
        link = entry.find(f"{ATOM}link")
        updated = entry.findtext(f"{ATOM}updated")
        try:
            published = datetime.fromisoformat(updated).astimezone(timezone.utc).isoformat() if updated else None
        except ValueError:
            published = None
        out.append({"symbol": ticker, "cik": cik, "form": m.group("form"), "company": m.group("name"),
                    "items": items, "items_ar": [ITEMS_AR[i] for i in items if i in ITEMS_AR],
                    "form_ar": FORM_AR.get(sec_forms.canonical_form(m.group("form")), m.group("form")),
                    "url": link.get("href") if link is not None else None, "published": published,
                    "first_seen": now.isoformat(), "source": "SEC EDGAR latest filings (official)"})
    return out


def cik_map(registry: Any, fallback_path: Path | None = None) -> dict[str, str]:
    """CIK (10 digits) -> ticker; share classes of one CIK keep the first listed ticker only if unique."""
    out: dict[str, str] = {}
    multi: set[str] = set()
    if isinstance(registry, dict) and registry.get("fields") == ["ticker", "cik", "name", "exchange"]:
        for ticker, cik, _name, _exch in registry.get("rows") or []:
            if cik in out and out[cik] != ticker:
                multi.add(cik)
            out.setdefault(cik, ticker)
    for cik in multi:
        out.pop(cik, None)  # GOOG/GOOGL: one filing, two instruments - not assigned to either
    if fallback_path and fallback_path.exists():
        for ticker, cik in json.loads(fallback_path.read_text()).items():
            if str(cik).zfill(10) not in multi:  # never re-assign a shared-class CIK through the fallback
                out.setdefault(str(cik).zfill(10), ticker)
    return out


def fetch(env: dict[str, str] | None = None, forms: tuple[str, ...] = FORMS, opener=urllib.request.urlopen) -> list[dict]:
    env = dict(os.environ if env is None else env)
    agent = (env.get("SEC_USER_AGENT") or "").strip()
    if "@" not in agent:
        return []  # SEC fair access requires a declared contact; nothing fetched without it
    now = datetime.now(timezone.utc)
    try:
        with opener(urllib.request.Request(REGISTRY_URL), timeout=20) as r:
            registry = json.loads(r.read().decode("utf-8"))
    except (OSError, ValueError):
        registry = None
    mapping = cik_map(registry, Path(__file__).resolve().parent.parent / "data" / "sec_cik_map.json")
    events: list[dict] = []
    for form in forms:
        req = urllib.request.Request(FEED.format(form=form.replace(" ", "+")),
                                     headers={"User-Agent": agent, "Accept-Encoding": "identity"})
        try:
            with opener(req, timeout=20) as r:
                events.extend(parse(r.read().decode("utf-8", "replace"), mapping, now))
        except (OSError, ValueError, ET.ParseError):
            continue
    return events
