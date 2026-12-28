"""Owner-only SEC ownership lookup. All feed entries are synthetic."""
from datetime import datetime, timezone
from unittest.mock import patch

from options_radar import sec_current_feed as scf
from options_radar.telegram_ar import check_html
from scripts import telegram_commands as tc

NOW = datetime(2026, 12, 28, 14, tzinfo=timezone.utc)
ENV = {"SEC_USER_AGENT": "Test contact@example.org"}
BASE = "https://www.sec.gov/Archives/edgar/data/111/000000011126000001/0000000111-26-000001-index.htm"


def event(number, *, form="SCHEDULE 13G", symbol="ACME"):
    return {"symbol": symbol, "form": form, "url": BASE.replace("000001", f"{number:06d}"),
            "published": f"2026-12-28T12:{number:02d}:00Z"}


def test_owner_only_one_request_per_form():
    updates = [{"update_id": i, "message": {"chat": {"id": 12, "type": typ}, "text": "/news 13g"}}
               for i, typ in enumerate(["group", "channel", "private"])]
    assert tc.owner_commands(updates, "12") == [(2, "news", "13G")]
    assert not tc.owner_commands(updates, "13")
    assert tc.parse("/news 13d") == ("news", "13D")
    assert tc.parse("/news") == ("news", None)
    with patch.object(scf, "fetch", return_value=[]) as get:
        tc.ownership_news("13G", {"ACME"}, NOW, {})
        tc.ownership_news("4", {"ACME"}, NOW, ENV)
        get.assert_not_called()
        text = tc.ownership_news("13G", {"ACME"}, NOW, ENV)["text"]
        get.assert_called_once_with(ENV, forms=("SCHEDULE 13G",))
        assert "تعذّر الجلب" in text


def test_subject_only_and_amendments():
    xml = f"""<feed xmlns="http://www.w3.org/2005/Atom">
    <entry><title>SCHEDULE 13G/A - Issuer (0000000111) (Subject)</title>
    <updated>2026-12-28T07:01:00-05:00</updated><link href="{BASE}"/></entry>
    <entry><title>SCHEDULE 13G/A - Holder (0000000222) (Filed by)</title>
    <updated>2026-12-28T07:01:00-05:00</updated><link href="{BASE}"/></entry></feed>"""
    events = scf.parse(xml, {"0000000111": "ACME", "0000000222": "HOLD"}, NOW)
    with patch.object(scf, "fetch", return_value=events + events):
        text = tc.ownership_news("13G", {"ACME", "HOLD"}, NOW, ENV)["text"]
    check_html(text)
    assert "ACME" in text and "HOLD" not in text and text.count(BASE) == 1
    assert "تعديل إفصاح ملكية" in text and "15:01" in text and "لا يثبت" in text


def test_newest_first_strict_scoping_and_link_safety():
    data = [event(i) for i in range(12)]
    data += [event(13, symbol="HOLD"), event(14, form="SCHEDULE 13D"),
             dict(event(15), url="https://www.sec.gov.invalid/Archives/edgar/data/111/1-index.htm"),
             dict(event(16), published="2026-12-29T00:00:00Z"), dict(event(17), published=None)]
    with patch.object(scf, "fetch", return_value=data):
        text = tc.ownership_news("13G", {"ACME"}, NOW, ENV)["text"]
        assert text.count('href="') == 10 and "HOLD" not in text
        assert text.index("15:11") < text.index("15:02") and "15:01" not in text
        assert "invalid" not in text and "13D" not in text
        d = tc.ownership_news("13D", {"ACME"}, NOW, ENV)["text"]
        assert "15:14" in d and d.count('href="') == 1
