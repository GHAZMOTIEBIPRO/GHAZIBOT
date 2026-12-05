"""Arabic voice diagnosis: every spoken line of every script -> text facts, eSpeak phonemes, a short clip.

python scripts/voice_baseline.py <out_dir>   (writes <out_dir>/baseline.json and <out_dir>/clips/*.ogg)
Facts are mechanical (diacritic coverage, digits, Latin, punctuation); phonemes come from the engine
itself (`espeak-ng -x --ipa`) so a human can see what the engine will actually say.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engines.character_design import BIBLE  # noqa: E402
from engines.common import DATA  # noqa: E402
from engines.voice import synthesize  # noqa: E402

HARAKAT = re.compile("[ً-ْ]")
AR_LETTER = re.compile("[ء-ي]")


def word_facts(text: str) -> dict:
    words = [w for w in re.split(r"[\s،.!؟?,:]+", text) if AR_LETTER.search(w)]
    bare = [w for w in words if not HARAKAT.search(w)]
    return {"words": len(words), "undiacritized_words": bare, "digits": re.findall(r"[0-9٠-٩]+", text),
            "latin": re.findall(r"[A-Za-z]+", text)}


def main(out: Path):
    (out / "clips").mkdir(parents=True, exist_ok=True)
    rows = []
    for sp in sorted((DATA / "scripts").glob("gk-00*.json")):
        s = json.loads(sp.read_text(encoding="utf-8"))
        n = 0
        for sc in s["scenes"]:
            for ln in sc["lines"]:
                n += 1
                voice = BIBLE[ln["who"]]["voice"]
                ipa = subprocess.run(["espeak-ng", "-q", "--ipa", "-v", voice["voice"], ln["say"]],
                                     capture_output=True, text=True).stdout.strip()
                wav = synthesize(ln["say"], voice, out / "cache")
                clip = out / "clips" / f"{s['id'][:6]}_{n:02d}_{ln['who']}.ogg"
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-c:a", "libopus", "-b:a", "32k", str(clip)], check=True)
                rows.append({"video": s["id"], "n": n, "who": ln["who"], "say": ln["say"], "caption": ln.get("caption"),
                             "engine": "espeak-ng " + voice["voice"], "ipa": ipa, "clip": str(clip.relative_to(out)),
                             **word_facts(ln["say"])})
    (out / "baseline.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    tot = sum(r["words"] for r in rows)
    bare = sum(len(r["undiacritized_words"]) for r in rows)
    print(json.dumps({"lines": len(rows), "words": tot, "undiacritized_words": bare}, ensure_ascii=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
