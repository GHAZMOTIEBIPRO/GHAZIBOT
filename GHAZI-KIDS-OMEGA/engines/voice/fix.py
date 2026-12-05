"""Correct one word's pronunciation and rebuild only what depends on it.

fix_word(video_id, word, tts, by) -> updates configs/pronunciation_lexicon.json (version bump, reviewer),
lists the affected lines, and invalidates STORYBOARD onward so the next produce() re-synthesises only the
lines whose tts_text changed (others are cache hits) and recomputes timing, captions and lip sync.
"""
from __future__ import annotations

import json
import re
import time

from engines.common import DATA, db
from engines.voice import arabic_text
from engines.voice.arabic_text import LEXICON, strip_diacritics

DOWNSTREAM = ("STORYBOARD", "SOUND_DESIGN", "RENDER", "CAPTIONS", "QUALITY_CONTROL", "SAFETY_CHECK", "COPYRIGHT_CHECK",
              "DUPLICATE_CHECK", "ARABIC_VOICE_QA", "APPROVAL")


def fix_word(video_id: str, word: str, tts: str, by: str, context: str = "") -> dict:
    if re.search(r"claude|agent|auto|system|bot", by, re.I):
        raise PermissionError("pronunciation entries are signed by a human reviewer")
    lex = json.loads(LEXICON.read_text(encoding="utf-8"))
    entry = next((e for e in lex["entries"] if e["word"] == word), None)
    if entry is None:
        entry = {"word": word, "context": context or "added by voice-fix"}
        lex["entries"].append(entry)
    entry.update({"tts": tts, "reviewed_by": by, "source": "voice-fix", "updated": time.strftime("%Y-%m-%d")})
    major, minor, patch = (int(x) for x in lex["version"].split("."))
    lex["version"] = f"{major}.{minor}.{patch + 1}"
    LEXICON.write_text(json.dumps(lex, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    arabic_text.lexicon.cache_clear()
    script = json.loads((DATA / "scripts" / f"{video_id}.json").read_text(encoding="utf-8"))
    affected = [ln["say"] for sc in script["scenes"] for ln in sc["lines"]
                if strip_diacritics(word) in strip_diacritics(ln.get("tts") or ln["say"])]
    with db() as con:
        con.executemany("DELETE FROM stage_runs WHERE video_id=? AND stage=?", [(video_id, s) for s in DOWNSTREAM])
    return {"lexicon_version": lex["version"], "affected_lines": affected,
            "next": f"python studio.py produce data/scripts/{video_id}.json  (only affected lines are re-synthesised)"}
