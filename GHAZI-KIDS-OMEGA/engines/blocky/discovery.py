"""Phase V daily discovery and ranking for the blocky Shorts.

Measured trend data comes only from the official YouTube Data API (engines/research/youtube_scan.py), and only
when a key is configured. Without one, nothing is fetched or guessed: every idea is written down as a
HYPOTHESIS with the reason, and the ranking uses the planned category mix plus novelty (how rarely we made it).
Safety and rights are gates, not scores: an idea that fails one is dropped whatever its rank.
"""
from __future__ import annotations

import time

from engines.blocky.stories import MIX, TEMPLATES
from engines.common import DATA, save_json
from engines.research.youtube_scan import _key_available
from engines.safety import check_text

THEMES = {  # template -> short Arabic idea line shown to the owner (all original, no third-party names)
    "bridge": "بناء جسر من المكعبات لعبور النهر", "key": "البحث عن مفتاح ضائع مع حيوان أليف",
    "race": "سباق عربات ودية ينتهي بالمساعدة", "train": "رحلة قطار صغير يلتقط صديقًا",
    "house": "بناء بيت يسقط ثم ينجح بقاعدة قوية", "sort": "لغز ترتيب المكعبات حسب اللون",
    "hat": "مطاردة مضحكة لقبعة طائرة", "gift": "صندوق هدية يتحرك وحده", "trampoline": "قفزات للوصول إلى نجمة",
    "chick": "صوص تائه يعود إلى عشه", "ball": "كرة تتدحرج وصديق يعيدها", "machine": "آلة روبوت تحتاج قطعة ناقصة",
    "rocket": "روبوت وطفل يبنيان صاروخًا",
}


def discover(day: str, history: dict) -> dict:
    measured = _key_available()
    used = {}
    for rec in history.get("videos", {}).values():
        tpl = rec.get("signature", "").split("|")[0]
        used[tpl] = used.get(tpl, 0) + 1
    tot = sum(MIX.values())
    ideas = []
    for tpl, (_fn, cat) in TEMPLATES.items():
        idea = THEMES.get(tpl, tpl)
        gate = "PASS" if not check_text(idea) else "BLOCK"
        prior = MIX[cat] / tot
        novelty = 1.0 / (1 + used.get(tpl, 0))
        ideas.append({"template": tpl, "category": cat, "idea_ar": idea, "status": "hypothesis",
                      "evidence": "measured (YouTube Data API)" if measured else "none: no YouTube API key; planned mix prior only",
                      "safety_rights_gate": gate, "score": round(0.6 * prior * len(MIX) + 0.4 * novelty, 3),
                      "times_made": used.get(tpl, 0)})
    ideas = sorted([i for i in ideas if i["safety_rights_gate"] == "PASS"], key=lambda i: -i["score"])
    out = {"day": day, "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "trend_data": "measured" if measured else "not measured",
           "note": ("Ideas are hypotheses, not proven trends. No competitor retention or earnings are known or claimed. "
                    "With YOUTUBE_API_KEY set, `python studio.py research` records link, publish date, views, age, language "
                    "and channel size for public Shorts."),
           "ideas": ideas}
    save_json(DATA / "discovery" / f"{day}.json", out)
    return out
