"""Arabic text pipeline: original_script -> display_text (captions) and tts_text (what the engine reads).

Diagnosed eSpeak NG faults this fixes (reports/ARABIC_VOICE_BENCHMARK.md):
  * Unicode NFC stores fatha/damma/kasra BEFORE shadda; eSpeak then drops the vowel (مَرَّةً -> marrtan).
  * ta marbuta at a pause was read as -t (ثلاثة -> θalaːθt); MSA pausal form is -ah.
  * hamza seats without a written vowel lose it (أربعة -> ʔrbaʕ); scripts must be fully vocalised.
The display text is never altered by these engine spellings.
"""
from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LEXICON = ROOT / "configs" / "pronunciation_lexicon.json"

SHADDA, SUKUN = "ّ", "ْ"
SHORT = "َُِ"          # fatha damma kasra
TANWIN = "ًٌٍ"         # an un in
HARAKAT = SHORT + TANWIN + SHADDA + SUKUN
INVISIBLE = re.compile("[​-‏‪-‮⁦-⁩﻿ـ]")  # zero-width, bidi marks, tatweel
AR_WORD = re.compile(r"[ء-يًٰ-ْ]+")
PAUSE = re.compile(r"([ء-يً-ْٰ]+)(?=\s*(?:[.!؟?،,:؛;]|$))")

ONES_M = ["صِفْر", "واحِد", "اثْنان", "ثَلاثَة", "أَرْبَعَة", "خَمْسَة", "سِتَّة", "سَبْعَة", "ثَمانِيَة", "تِسْعَة", "عَشَرَة"]
ONES_F = ["صِفْر", "واحِدَة", "اثْنَتان", "ثَلاث", "أَرْبَع", "خَمْس", "سِتّ", "سَبْع", "ثَمانٍ", "تِسْع", "عَشْر"]
TENS = {20: "عِشْرون", 30: "ثَلاثون", 40: "أَرْبَعون", 50: "خَمْسون", 60: "سِتّون", 70: "سَبْعون", 80: "ثَمانون", 90: "تِسْعون"}
AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def clean(text: str) -> str:
    """NFC, no invisible/bidi characters, single spaces. Diacritics are kept."""
    return re.sub(r"\s+", " ", INVISIBLE.sub("", unicodedata.normalize("NFC", text))).strip()


def strip_diacritics(text: str) -> str:
    return re.sub(f"[{HARAKAT}ٰ]", "", text)


def number_words(n: int, counted: str = "m") -> str:
    """Cardinal in pausal MSA. counted = gender of the counted noun ('m'/'f'); 3-10 take the opposite form."""
    if n < 0 or n > 99:
        raise ValueError("numbers outside 0-99 must be written out by a human reviewer")
    if n <= 10:
        if n <= 2:
            return (ONES_M if counted == "m" else ONES_F)[n]
        return (ONES_M if counted == "m" else ONES_F)[n]
    if n < 20:
        unit = n - 10
        if counted == "m":
            first = {1: "أَحَدَ", 2: "اثْنا"}.get(unit, ONES_M[unit])
            return f"{first} عَشَرَ"
        first = {1: "إِحْدى", 2: "اثْنَتا"}.get(unit, ONES_F[unit])
        return f"{first} عَشْرَةَ"
    tens, unit = divmod(n, 10)
    if unit == 0:
        return TENS[n]
    return f"{(ONES_M if counted == 'm' else ONES_F)[unit]} وَ{TENS[tens * 10]}"


def spell_numbers(text: str, counted: str = "m") -> str:
    return re.sub(r"[0-9٠-٩]+", lambda m: number_words(int(m.group().translate(AR_DIGITS)), counted), text)


@lru_cache(maxsize=1)
def lexicon() -> dict:
    if not LEXICON.exists():
        return {"version": "0", "entries": []}
    return json.loads(LEXICON.read_text(encoding="utf-8"))


def apply_lexicon(text: str, engine: str) -> str:
    for e in lexicon()["entries"]:
        tts = e.get("engines", {}).get(engine, e["tts"])
        text = re.sub(rf"(?<![ء-ي]){re.escape(e['word'])}(?![ء-يً-ْ])", tts, text)
    return text


def pausal(text: str, light: bool = False, keep_an: bool = False) -> str:
    """Waqf on the last word before a pause: drop final short vowel/tanwin, ta marbuta -> هْ, -an alif -> -aa.

    light=True (one- or two-word lines on a neural engine): only a final plain short vowel becomes sukun
    (اثْنَانِ -> اثْنَانْ); ta marbuta and tanwin are left as written, because SILMA garbled a lone
    "ثَلَاثَهْ." ("فلاذا") but read "ثَلَاثَةٌ." correctly (benchmark A/B, 2026-12-05).
    keep_an=True: leave a final -an (ًا) as written; SILMA shortened the pausal -ā so "قَلِيلَا" / "عَالِيَا" /
    "مُكَعَّبَا" were heard as "قليلة" / "عالية" / "مكعبة", while the written tanwin was heard correctly."""
    def fix(m):
        w = m.group(1)
        core = w.rstrip(HARAKAT)
        tail = w[len(core):]
        if keep_an and re.search("ًّ?ا$|اً$", w):
            return w
        if light:
            if core.endswith("ة") or re.search(f"[{TANWIN}]", tail) or not tail:
                return w
            return core + (SHADDA if SHADDA in tail else "") + SUKUN
        if core.endswith("ة"):                                   # ثَلاثَة -> ثَلاثَهْ
            return core[:-1] + "ه" + SUKUN
        if re.search("ًّ?ا$|اً$", w):                  # مَعًا -> مَعَا (long a at the pause); NFC: جِدًّا
            return w.replace("ً", "َ")
        if core.endswith(("ا", "ى")) or not tail:
            return core
        return core + (SHADDA if SHADDA in tail else "") + SUKUN
    return PAUSE.sub(fix, text)


def shadda_first(text: str) -> str:
    """eSpeak NG expects SHADDA before the vowel; NFC orders it after. Swap only for the TTS string."""
    return re.sub(f"([{SHORT}{TANWIN}]){SHADDA}", rf"{SHADDA}\1", text)


def coverage(text: str) -> dict:
    """Which Arabic words carry no diacritic and are not in the lexicon (risk of a guessed reading)."""
    known = {e["word"] for e in lexicon()["entries"]}
    words = AR_WORD.findall(text)
    bare = [w for w in words if not re.search(f"[{HARAKAT}]", w) and w not in known and len(strip_diacritics(w)) > 2]
    return {"words": len(words), "bare": bare, "ratio": round(1 - len(bare) / max(1, len(words)), 3)}


def prepare(original: str, engine: str, counted: str = "m", vocalised: str | None = None) -> dict:
    """Return the three texts. `vocalised` is the human-reviewed fully diacritised reading, if the script has one."""
    display = clean(original)
    tts = clean(vocalised or original)
    tts = spell_numbers(tts, counted)
    tts = apply_lexicon(tts, engine)
    if engine == "espeak":
        tts = shadda_first(pausal(tts))
    elif engine.endswith(":plain"):
        tts = strip_diacritics(tts)
    else:
        # Neural engines read a final short vowel before a stop aloud ("اثْنَانِ." -> "ithnāni"): use the pausal stop.
        # Shadda before its vowel (the order of the training texts, not NFC's) fixed "تُفَّاحَةً" (heard "تفقاحة").
        # Evidence: reports/ARABIC_VOICE_BENCHMARK.md, SILMA A/B on pausal and shadda order.
        tts = shadda_first(pausal(tts, light=len(tts.split()) <= 2, keep_an=True))
    return {"original_script": original, "display_text": display, "tts_text": tts, "coverage": coverage(vocalised or original)}
