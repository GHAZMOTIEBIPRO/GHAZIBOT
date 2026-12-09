"""EDGAR form names for Schedules 13D and 13G, old and new.

Since the SEC's structured-data rule for beneficial-ownership reports (XML filing required from
2024-12-18), EDGAR names these filings "SCHEDULE 13D", "SCHEDULE 13D/A", "SCHEDULE 13G" and
"SCHEDULE 13G/A". Filings made before then keep the old names ("SC 13D", ...).

Runner evidence (sec-access-probe, 2026-12-09): the latest-filings feed
(browse-edgar?action=getcurrent) returns no entries for type "SC 13D" or "SC 13G", and 100 entries each
for "SCHEDULE 13D" and "SCHEDULE 13G". Every filing there appears twice: role "Subject" names the issuer
whose shares are held, role "Filed by" names the holder. Only the Subject row identifies the stock.

The code base compares forms against the old spelling ("SC 13D", ...). `canonical_form` maps the new
names onto it, so those comparisons keep working; a stored or displayed form can keep EDGAR's own name.
"""
from __future__ import annotations

import re
from collections.abc import Iterable

SCHEDULE_TO_LEGACY = {
    "SCHEDULE 13D": "SC 13D",
    "SCHEDULE 13D/A": "SC 13D/A",
    "SCHEDULE 13G": "SC 13G",
    "SCHEDULE 13G/A": "SC 13G/A",
}
LEGACY_TO_SCHEDULE = {legacy: schedule for schedule, legacy in SCHEDULE_TO_LEGACY.items()}
OWNERSHIP_FORMS = frozenset(SCHEDULE_TO_LEGACY.values())
SUBJECT_ROLE = "Subject"
_ROLE = re.compile(r"\(([^()]+)\)\s*$")


def _normal(form: object) -> str:
    return " ".join(str(form or "").split()).upper()


def canonical_form(form: object) -> str:
    """The old spelling for a Schedule 13D/13G name; any other form is returned stripped and unchanged."""
    text = str(form or "").strip()
    return SCHEDULE_TO_LEGACY.get(_normal(text), text)


def is_ownership_schedule(form: object) -> bool:
    """Schedule 13D or 13G (or an amendment), under either name."""
    return _normal(canonical_form(form)) in OWNERSHIP_FORMS


def current_feed_types(forms: Iterable[str]) -> tuple[str, ...]:
    """Types to ask the latest-filings feed for: old 13D/13G names replaced by the names EDGAR uses now.

    The feed only lists current filings, so an old name would cost a request and return nothing. The type
    "SCHEDULE 13D" already returns the amendments ("SCHEDULE 13D/A"), so an amendment type is folded into
    its base type: asking for both would list every amendment twice. Order is kept, repeats are dropped.
    """
    out: list[str] = []
    for form in forms:
        name = LEGACY_TO_SCHEDULE.get(_normal(form), form)
        if name in SCHEDULE_TO_LEGACY and name.endswith("/A"):
            name = name[:-2]
        if name not in out:
            out.append(name)
    return tuple(out)


def feed_count(feed_type: object, count: int) -> int:
    """Entries to ask for: twice as many for a Schedule 13D/13G feed, half of whose rows name the holder
    and are skipped, so a scan keeps the issuer depth it asked for (the feed serves at most 100)."""
    return min(100, 2 * count) if is_ownership_schedule(feed_type) else count


def entry_form(feed_type: object, title: object) -> str:
    """The form of one latest-filings entry, in the old spelling.

    For a Schedule 13D/13G feed the entry's own title says whether it is an original or an amendment
    ("SCHEDULE 13D/A - ..."); every other feed keeps the requested type, as before.
    """
    if is_ownership_schedule(feed_type):
        own = canonical_form(str(title or "").split(" - ", 1)[0])
        if is_ownership_schedule(own):
            return own
    return canonical_form(feed_type)


def feed_role(title: object) -> str:
    """The role in a latest-filings entry title: the last parenthesised word(s), e.g. "Subject"."""
    match = _ROLE.search(str(title or "").strip())
    return match.group(1).strip() if match else ""


def skip_feed_entry(form: object, title: object) -> bool:
    """True for a Schedule 13D/13G entry that does not name the issuer (the holder's "Filed by" row).

    Entries of other forms are never skipped here; their handling is unchanged.
    """
    return is_ownership_schedule(form) and feed_role(title) != SUBJECT_ROLE
