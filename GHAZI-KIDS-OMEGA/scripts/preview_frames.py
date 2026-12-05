"""Cheap layout preview: storyboard (eSpeak timing) -> HyperFrames page -> Playwright stills at chosen times.

GK_VOICE=espeak python scripts/preview_frames.py <video_id> <out.png> t1 t2 ...
Not a render: no audio and no encode; it is for checking composition, props and captions quickly.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("GK_VOICE", "espeak")
from engines import audio  # noqa: E402
from engines.common import DATA, load_json  # noqa: E402
from engines.pipeline import s_storyboard  # noqa: E402
from engines.rendering.hyperframes import build_project  # noqa: E402

JS = """
const { chromium } = require('playwright');
(async () => {
  const [page_url, out, ...times] = process.argv.slice(2);
  const b = await chromium.launch(); const p = await b.newPage({viewport: {width: 1080, height: 1920}});
  await p.goto(page_url); await p.waitForTimeout(800);
  for (let i = 0; i < times.length; i++) {
    await p.evaluate(t => { const tl = window.__timelines['main']; tl.pause(); tl.seek(parseFloat(t)); }, times[i]);
    await p.waitForTimeout(150);
    await p.screenshot({path: out.replace('.png', `_${i}.png`)});
  }
  await b.close();
})();
"""


def main(vid, out, *times):
    script = load_json(DATA / "scripts" / f"{vid}.json")
    work = Path(tempfile.mkdtemp(prefix=f"pv_{vid}_"))
    ctx = {"script": script, "dir": work}
    s_storyboard(ctx)
    tl = load_json(work / "storyboard.json")
    audio.write_wav(work / "mix.wav", audio.compose_music(tl["duration"], seed=1))
    proj = build_project(tl, script, work / "mix.wav", work / "hf")
    js = work / "shot.cjs"
    js.write_text(JS)
    env = {**os.environ, "NODE_PATH": subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip()}
    subprocess.run(["node", str(js), f"file://{proj}/index.html", out, *times], check=True, env=env)
    shots = [out.replace(".png", f"_{i}.png") for i in range(len(times))]
    subprocess.run(["ffmpeg", "-v", "error", "-y", *sum((["-i", s] for s in shots), []), "-filter_complex",
                    f"{''.join(f'[{i}:v]scale=270:-1[v{i}];' for i in range(len(shots)))}{''.join(f'[v{i}]' for i in range(len(shots)))}"
                    f"hstack={len(shots)}", out], check=True)
    print(json.dumps({"duration": tl["duration"], "sheet": out}))


if __name__ == "__main__":
    main(*sys.argv[1:])
