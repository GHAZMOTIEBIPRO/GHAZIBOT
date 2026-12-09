"""Schedules 13D/13G under their current EDGAR names ("SCHEDULE 13D") and the issuer ("Subject") row.

Runner evidence (2026-12-09): the latest-filings feed returns no entries for type "SC 13D"/"SC 13G" and
100 each for "SCHEDULE 13D"/"SCHEDULE 13G", every filing listed as a "Subject" row and a "Filed by" row.
"""
from datetime import datetime, timezone

from options_radar import advanced_signals, omega_catalyst_intelligence, sec_forms
from options_radar import sec_current_feed as scf
from scripts.build_sec_filing_pulse import parse_submissions


def test_canonical_form_maps_only_the_schedule_names():
    assert sec_forms.canonical_form("SCHEDULE 13D") == "SC 13D"
    assert sec_forms.canonical_form(" schedule  13g/a ") == "SC 13G/A"
    assert sec_forms.canonical_form("SC 13D/A") == "SC 13D/A"
    assert sec_forms.canonical_form("8-K") == "8-K" and sec_forms.canonical_form(None) == ""
    assert sec_forms.canonical_form("SC TO-T") == "SC TO-T"  # no evidence these were renamed
    assert sec_forms.is_ownership_schedule("SCHEDULE 13G") and not sec_forms.is_ownership_schedule("4")


def test_feed_types_replace_old_names():
    # the type "SCHEDULE 13D" already lists amendments: asking for "/A" too would list each one twice
    assert sec_forms.current_feed_types(("8-K", "SC 13D", "SC 13D/A", "4", "SC 13G/A")) == (
        "8-K", "SCHEDULE 13D", "4", "SCHEDULE 13G")
    assert sec_forms.current_feed_types(("SC 13D", "SCHEDULE 13D")) == ("SCHEDULE 13D",)
    assert sec_forms.current_feed_types(("8-K", "8-K/A")) == ("8-K", "8-K/A")  # other forms untouched


def test_full_text_search_filters_name_both_spellings():
    # EFTS, last 30 days on the runner: forms="SC 13D" -> 0 hits, "SCHEDULE 13D" -> 387, both -> 387
    from options_radar.sec_attention import ATTENTION_QUERIES
    from options_radar.sec_efts import EFTS_QUERIES

    for spec in (*ATTENTION_QUERIES, *EFTS_QUERIES):
        names = spec.forms.split(",")
        for legacy in ("SC 13D", "SC 13D/A", "SC 13G", "SC 13G/A"):
            if legacy in names:
                assert sec_forms.LEGACY_TO_SCHEDULE[legacy] in names, (spec.forms, legacy)


def test_entry_form_comes_from_the_entry_title_for_schedules_only():
    title = "SCHEDULE 13D/A - Acme Robotics Inc. (0000000111) (Subject)"
    assert sec_forms.entry_form("SCHEDULE 13D", title) == "SC 13D/A"
    assert sec_forms.entry_form("SCHEDULE 13D", "SCHEDULE 13D - Acme (0000000111) (Subject)") == "SC 13D"
    assert sec_forms.entry_form("SCHEDULE 13D", "garbled") == "SC 13D"
    assert sec_forms.entry_form("8-K", "8-K/A - Acme Robotics Inc. (0000000111) (Filer)") == "8-K"


def test_only_the_subject_row_of_an_ownership_schedule_is_kept():
    subject = "SCHEDULE 13D/A - Acme Robotics Inc. (0000000111) (Subject)"
    holder = "SCHEDULE 13D/A - Big Holder LP (0000000222) (Filed by)"
    assert sec_forms.feed_role(subject) == "Subject" and sec_forms.feed_role(holder) == "Filed by"
    assert not sec_forms.skip_feed_entry("SC 13D", subject)
    assert sec_forms.skip_feed_entry("SCHEDULE 13D", holder)
    # other forms are left to their own handling
    assert not sec_forms.skip_feed_entry("4", "4 - Someone (0000000333) (Reporting)")
    assert not sec_forms.skip_feed_entry("8-K", "8-K - Acme Robotics Inc. (0000000111) (Filer)")


ATOM = """<?xml version="1.0" encoding="ISO-8859-1" ?>
<feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>SCHEDULE 13D/A - Acme Robotics Inc. (0000000111) (Subject)</title>
<link rel="alternate" type="text/html" href="https://www.sec.gov/Archives/edgar/data/111/x-index.htm"/>
<updated>2026-12-08T16:05:00-05:00</updated></entry>
<entry><title>SCHEDULE 13D/A - Big Holder LP (0000000222) (Filed by)</title>
<updated>2026-12-08T16:05:00-05:00</updated></entry>
<entry><title>SCHEDULE 13D - Listed Holder Corp (0000000333) (Filed by)</title>
<updated>2026-12-08T16:06:00-05:00</updated></entry>
<entry><title>8-K - Acme Robotics Inc. (0000000111) (Filer)</title><updated>2026-12-08T16:07:00-05:00</updated></entry>
</feed>"""
REGISTRY = {"fields": ["ticker", "cik", "name", "exchange"],
            "rows": [["ACME", "0000000111", "Acme Robotics Inc.", "Nasdaq"],
                     ["HOLD", "0000000333", "Listed Holder Corp", "NYSE"]]}


def test_current_feed_keeps_the_issuer_row_under_edgars_own_form_name():
    now = datetime(2026, 12, 8, 21, 10, tzinfo=timezone.utc)
    events = scf.parse(ATOM, scf.cik_map(REGISTRY), now)
    # the holder rows are dropped even when the holder itself is listed (HOLD): it is not the issuer
    assert [(e["symbol"], e["form"]) for e in events] == [("ACME", "SCHEDULE 13D/A"), ("ACME", "8-K")]
    assert events[0]["form_ar"] == "تعديل حصة ملكية مؤثرة ≥5%"
    assert events[0]["published"] == "2026-12-08T21:05:00+00:00"
    assert "SCHEDULE 13D" in scf.FORMS and "SC 13D" not in scf.FORMS


def test_downstream_classifiers_read_the_new_names_as_the_old():
    assert advanced_signals.enrich_sec_event("SCHEDULE 13D", "seek to nominate directors to the board").purpose \
        == "active_or_control"
    row = {"form": "SCHEDULE 13G/A", "source": "SEC EDGAR", "headline": "passive stake"}
    assert omega_catalyst_intelligence.classify_catalyst_event(row)["category"] == "PASSIVE_OWNERSHIP_13G"


def test_issuer_pulse_keeps_new_schedule_filings_with_their_edgar_name():
    payload = {"cik": 111, "filings": {"recent": {
        "form": ["SCHEDULE 13D/A", "SCHEDULE 13G"],
        "filingDate": ["2026-12-08", "2026-12-08"],
        "accessionNumber": ["0000000001-26-000001", "0000000001-26-000002"],
        "primaryDocument": ["primary_doc.xml", "primary_doc.xml"],
        "items": ["", ""]}}}
    rows = parse_submissions("ACME", 111, "Acme Robotics", payload,
                             now=datetime(2026, 12, 9, 12, tzinfo=timezone.utc))
    assert [r["form"] for r in rows] == ["SCHEDULE 13D/A", "SCHEDULE 13G"]
    assert rows[0]["event_topics"] == ["ACTIVIST_STAKE_REVIEW"]
    assert {r["event_type"] for r in rows} == {"OWNERSHIP_CHANGE_REVIEW"}


def test_full_text_schedule_hit_is_attributed_only_to_its_single_listed_party():
    from options_radar.sec_efts import _display_identity

    holder = "Big Holder LP  (CIK 0000000222)"
    issuer = "Acme Robotics Inc.  (ACME)  (CIK 0000000111)"
    listed_holder = "Listed Holder Corp  (HOLD)  (CIK 0000000333)"
    # holder first: the listed issuer is still found, with its own CIK
    assert _display_identity({"form": "SCHEDULE 13D", "display_names": [holder, issuer],
                              "ciks": ["0000000222", "0000000111"]}) == ("ACME", "Acme Robotics Inc.", "0000000111")
    # two listed parties: holder and issuer cannot be told apart - left out
    assert _display_identity({"form": "SCHEDULE 13D/A", "display_names": [listed_holder, issuer],
                              "ciks": ["0000000333", "0000000111"]})[0] == ""
    # an 8-K keeps the first-name rule it always had
    assert _display_identity({"form": "8-K", "display_names": [issuer, listed_holder],
                              "ciks": ["0000000111", "0000000333"]})[0] == "ACME"


def test_schedule_feeds_ask_for_twice_the_entries():
    assert sec_forms.feed_count("SCHEDULE 13D", 30) == 60
    assert sec_forms.feed_count("SCHEDULE 13G", 80) == 100  # the feed serves at most 100
    assert sec_forms.feed_count("8-K", 30) == 30
