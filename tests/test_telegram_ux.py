"""Telegram message UX (owner brief): one grammar, mobile lines, the subject first, one short note per message."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from options_radar import tg_layout as ui
from options_radar.telegram_ar import check_html
from scripts import render_message_samples as samples
from scripts import run_options_hunter as hunter

BUILT = samples.build()


def _lines(text):
    return [x for x in samples.plain(text).split("\n")]


@pytest.mark.parametrize("title, texts", BUILT, ids=[t for t, _ in BUILT])
def test_every_message_follows_the_grammar(title, texts):
    for text in texts:
        check_html(text)
        assert len(text) <= 4096
        lines = _lines(text)
        assert "BLACK BOX Ω |" in lines[0]  # what this message is, on line one
        assert max(len(x) for x in lines) <= 130  # no wall-of-text lines on a phone
        assert sum("ℹ️" in x for x in lines) == 1 and text.count("توصية") <= 1  # one short note, not five
        assert "bucket median" not in text and "_" not in re.sub(r"<[^>]+>|https?://\S+", "", text)


def test_options_card_leads_with_the_human_contract_and_ends_with_the_raw_symbol():
    texts = dict(BUILT)["B. رصد عقود الخيارات (ملخص)"]
    lines = _lines(texts[0])
    i = lines.index("NFLX — CALL 620")
    assert lines[i + 1] == "📅 انتهاء: 15 يناير 2027 • بعد 46 يوماً"
    raw = next(n for n, x in enumerate(lines) if "NFLX270115C00620000" in x)
    assert raw > i and lines[raw].startswith("الرمز الخام")
    assert "SPX (SPXW) — PUT 6,800" in lines and "NFLX — CALL 62.5" in lines
    assert "💰 تكلفة تقريبية: 315$ • أعلى من نطاق 200–300$" in lines
    assert "💰 تكلفة تقريبية: 300$ • ✅ ضمن نطاق 200–300$" in lines
    assert sum(x.startswith("الرمز الخام") for x in lines) == hunter.MAX_CARDS
    assert "➕ و4 عقود أخرى مؤهلة — اطلبها بالأمر /options" in lines and "OPRA" in texts[0]


def test_unknown_contract_size_gives_no_cost():
    row = dict(samples.options_result()["ranked"]["2-7"][0])  # GOOGL with contract_size None
    assert hunter.indicative_cost(row) is None
    assert "💰 تكلفة تقريبية: — • حجم العقد غير معروف" in samples.plain(hunter.line(row))


def test_budget_band_edges():
    assert hunter.budget_ar(199.99).startswith("أقل") and hunter.budget_ar(200.0).startswith("✅")
    assert hunter.budget_ar(300.0).startswith("✅") and hunter.budget_ar(300.01).startswith("أعلى")


def test_digest_takes_confirmed_first_then_rotates_expiries():
    picked = hunter.pick(samples.options_result()["ranked"], None)
    assert picked[0]["class"] == "CONFIRMED_BY_AVAILABLE_DATA"
    assert [r["dte"] for r in picked[1:5]] == [0, 1, 4, 11]  # one per bucket before any bucket's second


def test_reasons_are_arabic_with_the_same_numbers():
    assert ui.reason_ar("Vol/OI 0.79") == "الحجم 0.79× العقود المفتوحة"
    # a median of the bucket in one snapshot, not a historical "usual" level (owner audit 2026-12-06)
    assert ui.reason_ar("volume 6.2x bucket median") == "الحجم 6.2× وسيط فئته في اللقطة نفسها"
    assert "المعتاد" not in ui.reason_ar("volume 6.2x bucket median")
    assert ui.reason_ar("underlying +0.85% in the same direction") == "الأصل +0.85% بنفس الاتجاه"
    assert ui.reason_ar("<x>") == "&lt;x&gt;"


def test_smallcap_card_is_short_and_keeps_every_sec_fact():
    lines = _lines(dict(BUILT)["C. رادار الأسهم الصغيرة"][0])
    assert lines[lines.index("ABCD • 4.62 • +18.4%") + 1] == "👀 مراقبة اختراق • RVOL 6.3×"
    assert "🏁 الأهداف: T1 5.10 • T2 5.45 • T3 5.80" in lines and "⚠️ تنبيه: تقسيم عكسي حديث" in lines
    joined = "\n".join(lines)
    assert "تسجيل رف S-3/F-3 2026-10-02" in joined and "18.5 مليون" in joined
    assert "🚫 غير متاح: الأسهم الحرة، التوقف، الاقتراض • الشورت: محجوب" in joined
    # EXPLOSION Ω: tier and supply bucket, and the public float as dated dollars, never as a share count
    assert "💥 EXPLOSION Ω: فئة 0.50–10$ • 10–50 مليون سهم قائم (2026-11-03)" in joined and "≈" not in joined
    assert "قيمة غير المطلعين 41.2 مليون$ (2026-06-30)" in joined and "دون 0.50$ نشط ومعزول (لا تنبيه): 37" in joined


def test_postclose_says_what_worked_and_the_full_scorecard():
    lines = _lines(dict(BUILT)["F. محاسبة ما بعد الإغلاق"][0])
    assert lines[lines.index("✅ ما نجح") + 1].startswith("NVDA: CALL")
    assert "خرائط 3 • اختراق 1 • تأكيد 0" in lines and "⛔ لا بيانات: QQQ" in lines
    assert any("ليست احتمالاً" in x for x in lines)


def test_intraday_groups_events_by_what_happened():
    lines = _lines(dict(BUILT)["E1. تحديث أثناء الجلسة"][0])
    assert lines.index("🚀 اختراق") < lines.index("🎯 أهداف")


def test_premarket_main_message_is_short_and_details_follow():
    main, details = dict(BUILT)["D. تقرير ما قبل الافتتاح"]
    assert len(main) < 1000 and "🎯 أبرز الرموز" in main and "📋" in details


def test_pack_splits_between_blocks_and_repeats_header_and_note():
    blocks = [ui.block(ui.subject(f"S{i}"), "x" * 300) for i in range(30)]
    out = ui.pack(blocks, ui.title("🔎", "اختبار"), ui.note("ملاحظة"))
    assert len(out) >= 3 and all(len(t) <= ui.MAX_CHARS for t in out)
    assert all("BLACK BOX Ω | اختبار" in t and "ملاحظة" in t for t in out) and "(تابع)" in out[1]
    assert sum(t.count("<b>S") for t in out) == 30


def test_compact_digest_hides_raw_symbol_but_keeps_cost_and_identity():
    row = samples.options_result()["ranked"]["0DTE"][0]
    text = samples.plain(hunter.compact_line(row))
    assert hunter.contract_name(row) in text and "التكلفة" in text
    assert row["contract"] not in text
    assert len(text) < len(samples.plain(hunter.line(row)))


def test_material_news_uses_owner_mobile_layout():
    import pandas as pd

    from scripts.send_material_news_alerts import _format

    message = _format(pd.Series({"symbol": "TEST", "category": "Registered direct offering",
                                  "score": -25, "form": "6-K", "headline": "Synthetic filing",
                                  "evidence": "approved by the fda, merger agreement",
                                  "url": "https://www.sec.gov/"}))
    check_html(message)
    assert "طرح مباشر مسجل" in message and "التصنيف الآلي" in message
    assert "merger agreement" not in message and "فتح الوثيقة الأصلية" in message
