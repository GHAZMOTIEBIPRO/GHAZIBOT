"""Which produced videos have audio made from a tts_text that the current text rules would no longer produce?

python scripts/voice_drift.py      -> one JSON line per video with stale lines (re-run those with produce --force;
                                      only the stale lines re-synthesise, the rest come from the cache)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engines.common import DATA, OUTPUTS, load_json  # noqa: E402
from engines.voice.arabic_text import prepare  # noqa: E402


def main() -> None:
    for p in sorted((DATA / "scripts").glob("gk-*.json")):
        sc = load_json(p)
        made = load_json(OUTPUTS / sc["id"] / "voice_lines.json", []) or []
        spoken = [ln for scene in sc["scenes"] for ln in scene["lines"] if ln.get("say")]
        stale = []
        for i, ln in enumerate(spoken):
            old = made[i] if i < len(made) else {}
            new = prepare(ln["say"], old.get("engine", "silma"), counted=ln.get("counted", "m"), vocalised=ln.get("tts"))["tts_text"]
            if old.get("tts_text") != new:
                stale.append(i + 1)
        if stale:
            print(json.dumps({"video": sc["id"], "stale_lines": stale}))


if __name__ == "__main__":
    main()
