"""Reuse benchmark SILMA takes for identical script lines (same model, text, reference voice, NFE, speed).

The benchmark corpus s01-s27 are the script lines of gk-001..003, so their SILMA audio already exists.
This only fills `outputs/<id>/tts/` with the same files `engines.voice.engine.speak` would create; a line
whose prepared tts_text differs from the benchmark text is left for the real worker run.

python scripts/seed_voice_cache.py <bench_dir> data/scripts/gk-001-*.json ...
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engines.common import OUTPUTS, load_json, sha256_text  # noqa: E402
from engines.voice.arabic_text import prepare  # noqa: E402
from engines.voice.engine import _character, _shift, _speed, config  # noqa: E402

FIX = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "ar_voice_benchmark.jsonl"


def main(bench: str, *scripts: str) -> None:
    cfg, engine = config(), "silma"
    # keyed by the text the worker actually received for a silma_prod take (the production path)
    by_text = {prepare(r["text"], engine)["tts_text"]: Path(bench) / f"{r['id']}.wav"
               for r in map(json.loads, FIX.read_text(encoding="utf-8").splitlines()) if r}
    seeded = skipped = 0
    for s in scripts:
        sc = load_json(Path(s))
        cache = OUTPUTS / sc["id"] / "tts"
        cache.mkdir(parents=True, exist_ok=True)
        for ln in (x for scene in sc["scenes"] for x in scene["lines"] if x.get("say")):
            texts = prepare(ln["say"], engine, counted=ln.get("counted", "m"), vocalised=ln.get("tts"))
            ch = _character(ln["who"], cfg)
            if _speed(texts["tts_text"], engine, cfg) != 1.0:
                skipped += 1  # benchmark takes are at speed 1.0; short lines need their own take
                continue
            key = sha256_text(json.dumps([engine, texts["tts_text"], ch, cfg["engines"][engine].get("nfe")], ensure_ascii=False))[:24]
            dst, src = cache / f"{engine}_{key}.wav", by_text.get(texts["tts_text"])
            if dst.exists():
                continue
            if src and src.exists():
                _shift(src, dst, ch)
                seeded += 1
            else:
                skipped += 1
    print(json.dumps({"seeded": seeded, "left_for_worker": skipped}))


if __name__ == "__main__":
    main(*sys.argv[1:])
