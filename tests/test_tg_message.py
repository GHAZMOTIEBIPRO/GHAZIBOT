"""PRO-P0b: one typed Telegram message model, two renderers (HTML baseline, rich pilot), and the options
digest rebuilt on it (sample A: the decision first, WAIT as the status when nothing passes)."""
import re
from datetime import datetime, timezone

from options_radar import tg_layout as ui
from options_radar import tg_message as tm
from options_radar.telegram_ar import check_html
from scripts import render_message_samples as samples
from scripts import run_options_hunter as h

MARKS = chr(0x200F) + chr(0x200E)  # RLM, LRM around Arabic lines
AT = datetime(2026, 11, 30, 15, 15, tzinfo=timezone.utc)  # 10:15 New York, 18:15 Riyadh
# Rich HTML tags listed by the Bot API (core.telegram.org/bots/api, Rich HTML style; probe run 47729314239)
RICH_TAGS = {"h3", "h4", "p", "b", "i", "br", "table", "tr", "td", "details", "summary", "ul", "li"}


def _msg(**kw):
    base = {"icon": "🧪", "kind": "اختبار <x>", "at": AT, "data_kind": "بيانات اصطناعية", "status": "انتظار & ترقب",
            "status_facts": ("الميزانية 200–300$",),
            "cards": (tm.Card("SPY · CALL 680", (("العرض 2.30", "الطلب 2.40"), ("التكلفة 240$", "الفرق 4.3%")),
                              "سبب <b>"),),
            "sections": (("تفاصيل", ("سطر 1", "سطر 2")),), "actions": ("/options",), "disclaimer": "ليس توصية"}
    return tm.Message(**{**base, **kw})


def _plain(text):
    return re.sub(r"<[^>]+>", "", text)


def test_html_renderer_escapes_every_value_and_keeps_the_grammar():
    parts = tm.to_html(_msg())
    assert len(parts) == 1
    check_html(parts[0])
    assert "اختبار &lt;x&gt;" in parts[0] and "انتظار &amp; ترقب" in parts[0] and "سبب &lt;b&gt;" in parts[0]
    lines = _plain(parts[0]).split("\n")
    assert f"{ui.BRAND} | اختبار" in lines[0] and "الرياض 6:15 م" in lines[1] and "بيانات اصطناعية" in lines[1]


def test_rich_renderer_uses_documented_tags_and_the_same_facts():
    rich = tm.to_rich(_msg())
    assert {t.lower() for t in re.findall(r"</?([a-zA-Z0-9]+)", rich)} <= RICH_TAGS
    assert "<table><tr><td>العرض 2.30</td><td>الطلب 2.40</td></tr>" in rich and "<details><summary>تفاصيل" in rich
    assert "&lt;x&gt;" in rich and "سبب &lt;b&gt;" in rich
    html_text = _plain(tm.to_html(_msg())[0])
    for fact in ("SPY · CALL 680", "العرض 2.30", "الطلب 2.40", "التكلفة 240$", "الفرق 4.3%", "سطر 2", "/options",
                 "ليس توصية", "الميزانية 200–300$"):
        assert fact in html_text and fact in rich


def test_pack_marks_pages_when_a_message_splits():
    blocks = [ui.block(ui.subject(f"S{i}"), "x" * 300) for i in range(30)]
    out = ui.pack(blocks, ui.title("🔎", "اختبار"))
    n = len(out)
    assert n >= 3 and "صفحة 1/" in out[0] and f"صفحة {n}/{n} (تابع)" in out[-1]
    assert "صفحة" not in ui.pack(blocks[:2], ui.title("🔎", "اختبار"))[0]  # one message: no page marker


def _cards(text: str) -> list[str]:
    """Card first lines: a type mark, the contract, and nothing after it on that line."""
    return [x for x in (y.strip(MARKS) for y in text.split("\n")) if x[:1] in "🟢🔴" and " — " not in x and x]


def test_digest_reads_the_decision_first_then_two_line_cards():
    text = _plain("\n".join(h.render(samples.options_result(), samples.NOW, only=h.ALERT_CLASSES, compact=True)))
    lines = [x.strip(MARKS) for x in text.split("\n") if x.strip()]
    assert lines[0].endswith(f"{ui.BRAND} | رادار العقود") and "بيانات إرشادية" in lines[1]
    assert lines[2].startswith("مراقبة فقط") and "الميزانية 200–300$" in lines[3]
    assert "🔴 SPX (SPXW) · PUT 6,800" in _cards(text)
    at = lines.index("🔴 SPX (SPXW) · PUT 6,800")
    assert lines[at + 1] == "التكلفة 250$ • ينتهي اليوم (0DTE) • غير اعتيادي"
    assert not lines[at + 2].startswith(("السبب", "العرض", "عمر العرض"))  # two lines, then the next item
    assert "SPXW261130P06800000" not in text and "العرض 2.40" not in text  # details stay on /options
    full = _plain("\n".join(h.render(samples.options_result(), samples.NOW, only=h.ALERT_CLASSES)))
    assert "SPXW261130P06800000" in full and "2.40" in full  # /options keeps the raw symbol, bid and ask


def test_two_line_card_fields() -> None:
    from datetime import timedelta

    base = {"root": "NVDA", "type": "CALL", "strike": 140.0, "dte": 5, "expiry": "2026-12-18", "ask": 2.5,
            "contract_size": 100, "class": "EARLY_WATCH", "quote_time": samples.NOW.isoformat()}
    assert h.card_lines(base, samples.NOW) == ("🟢 NVDA · CALL 140", "التكلفة 250$ • ينتهي 18 ديسمبر • مرتفع في اللقطة")
    assert h.card_lines({**base, "dte": 1}, samples.NOW)[1].split(" • ")[1] == "ينتهي غداً"
    unknown = h.card_lines({**base, "contract_size": None}, samples.NOW)[1]
    assert unknown.startswith("التكلفة غير متاحة")  # a contract size is never assumed
    old = {**base, "quote_time": (samples.NOW - timedelta(minutes=20)).isoformat()}
    assert h.card_lines(old, samples.NOW)[1].endswith("عرض قديم (20 د) · مرتفع في اللقطة")
    assert h.card_lines(base, samples.NOW, short=True)[1] == "250$ • 18 ديسمبر • مرتفع في اللقطة"
    assert h.card_lines({**base, "dte": 0}, samples.NOW, short=True)[1].split(" • ")[1] == "اليوم (0DTE)"


def test_wait_is_the_status_when_no_contract_passes():
    r = samples.options_result()
    r = {**r, "budget": {**r["budget"], "decision": "WAIT", "stopped_at": "with_activity", "today_0dte": [],
                         "later": []}}
    text = _plain(h.render(r, samples.NOW, only=h.ALERT_CLASSES, compact=True)[0])
    assert text.split("\n")[3].strip(MARKS) == h.STATUS_AR["WAIT"]
    assert "توقف عند: بحالة نشاط" in text and _cards(text) == []


def test_outside_the_session_no_candidate_is_shown():
    r = {**samples.options_result(), "in_session": False}
    text = _plain(h.render(r, samples.NOW, only=h.ALERT_CLASSES, compact=True)[0])
    assert h.STATUS_AR["HISTORICAL"] in text and _cards(text) == []
