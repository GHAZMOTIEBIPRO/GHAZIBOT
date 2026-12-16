"""Lulu & Sultan production line: episode -> spec -> toon render -> original score -> mux -> QC/safety/rights/dups.

  python series/lulu-sultan/build.py stills LS01 1,5,9 [--scale 0.34]   # contact sheet of real renderer frames
  python series/lulu-sultan/build.py make LS01 LS05 [--scale 0.6667]    # full pipeline, one at a time
  python series/lulu-sultan/build.py bench LS01                         # render speed per scale

Everything is written under series/lulu-sultan/private/ (gitignored): the specs carry the owner's private character
palette and the videos show the characters, so none of it goes into git or anywhere public. Nothing here uploads.
"""
from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT)]

from episodes import EPISODES  # noqa: E402

from engines.audio import mix, write_wav  # noqa: E402
from engines.blocky.factory import safety  # noqa: E402
from engines.blocky.score import compose_score, sfx2  # noqa: E402
from engines.common import sha256_file  # noqa: E402
from engines.copyright import check_manifest  # noqa: E402
from engines.safety.duplicates import frame_hashes, hamming  # noqa: E402
from engines.safety.video_qc import flash_stats, loudness, probe  # noqa: E402

PRIVATE = HERE / "private"
OUT = PRIVATE / "out"
BIBLE = PRIVATE / "character_bible.json"
RENDER = ROOT / "engines" / "toon" / "render.cjs"
QC = {"lufs_target": -16, "true_peak": -1.5, "min_s": 20, "max_s": 50}
ASSETS = ["toon:world", "lib:three-0.170.0", "font:noto-kufi-arabic", "music:procedural", "sfx:procedural"]
CHAR_ASSET = {"sultan": "toon:char:sultan", "lulu": "toon:char:lulu", "robot": "toon:char:wameed", "camel": "toon:char:raml",
              "bird": "toon:char:rafraf"}


def resolve(spec: dict) -> dict:
    """Merge the private character bible into the kid actors (the public episode file only names role + outfit)."""
    bible = json.loads(BIBLE.read_text())["characters"]
    s = copy.deepcopy(spec)
    for aid, a in s["actors"].items():
        if a.get("type") != "kid":
            continue
        c = bible[a["who"]]
        o = c["outfits"][a["outfit"]]
        d = {"type": "person", "hair": c["hair"], "seed": c["seed"], "lashes": c["lashes"], "outfit": o["outfit"],
             "look": {**c["look"], **o["look"]}}
        if "clip" in c and not o.get("helmet"):
            d["clip"] = c["clip"]
        for k in ("ghutra", "helmet"):
            if k in o:
                d[k] = o[k]
        d.update({k: v for k, v in a.items() if k not in ("type", "who", "outfit")})
        s["actors"][aid] = d
    return s


def node_env() -> dict:
    return {**os.environ, "NODE_PATH": subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip()}


def render(spec_path: Path, out: Path, scale: float, stills: str | None = None, stills_dir: Path | None = None) -> dict:
    cmd = ["node", str(RENDER), str(spec_path), str(out), "--scale", str(scale)]
    if stills:
        cmd += ["--stills", stills, "--stills-dir", str(stills_dir)]
    r = subprocess.run(cmd, capture_output=True, text=True, env=node_env())
    last = (r.stdout.strip().splitlines() or ["{}"])[-1]
    info = json.loads(last) if last.startswith("{") else {}
    if r.returncode != 0 or not info.get("ok"):
        raise RuntimeError(f"render failed: {(r.stderr or last)[-600:]}")
    return info


def write_spec(eid: str) -> tuple[dict, Path]:
    spec = resolve(EPISODES[eid]())
    d = OUT / eid
    d.mkdir(parents=True, exist_ok=True)
    p = d / "spec.json"
    p.write_text(json.dumps(spec, ensure_ascii=False, indent=1))
    return spec, p


def audio(spec: dict, wav: Path) -> None:
    music = compose_score(spec)
    effects = [(e["t"], sfx2(e["kind"]) * 0.8) for e in spec.get("sfx", []) if e["t"] < spec["duration"] - 0.3]
    write_wav(wav, mix(spec["duration"], music, [], effects))


def mux(silent: Path, wav: Path, out: Path) -> None:
    lf = f"loudnorm=I={QC['lufs_target']}:TP={QC['true_peak']}:LRA=11,aresample=48000"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent), "-i", str(wav), "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-af", lf, "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-shortest",
                    "-movflags", "+faststart", str(out)], check=True)


def qc(path: Path) -> dict:
    info = probe(path)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    num, den = map(int, v["r_frame_rate"].split("/"))
    dur = float(info["format"]["duration"])
    fl, ld = flash_stats(path), loudness(path)
    checks = {
        "resolution_1080x1920": (v["width"], v["height"]) == (1080, 1920), "fps_30": round(num / den) == 30,
        "codec_h264": v["codec_name"] == "h264", "audio_aac_48k": a is not None and a["codec_name"] == "aac" and a.get("sample_rate") == "48000",  # noqa: E501
        "pix_fmt_yuv420p": v.get("pix_fmt") == "yuv420p", "duration_20_50s": QC["min_s"] <= dur <= QC["max_s"],
        "no_photosensitive_flashing": fl["max_flashes_in_1s"] <= 3,
        "loudness_-18_-14_lufs": ld["integrated_lufs"] is not None and -18 <= ld["integrated_lufs"] <= -14,
        "true_peak_le_-1dbtp": ld["true_peak_dbfs"] is not None and ld["true_peak_dbfs"] <= -1.0,
        "no_sudden_loud_sounds": ld["max_above_typical_db"] <= 12.0,
        "faststart": faststart(path),
    }
    return {"passed": all(checks.values()), "checks": checks,
            "measured": {"duration_s": round(dur, 2), "size_mb": round(int(info["format"]["size"]) / 1e6, 2), **fl, **ld}}


def faststart(path: Path) -> bool:
    head = path.open("rb").read(1 << 16)
    m, d = head.find(b"moov"), head.find(b"mdat")
    return m != -1 and (d == -1 or m < d)


def rights(spec: dict) -> dict:
    kinds = {a.get("who", a.get("type")) for a in EPISODES[spec["id"]]()["actors"].values()}
    assets = ASSETS + sorted({CHAR_ASSET.get(k, "toon:char:extras") for k in kinds})
    names = [spec["title"], spec["title_en"]] + spec.get("tags", []) + spec.get("tags_en", [])
    return {**check_manifest({"assets": assets, "names": names}), "asset_ids": assets}


def thumbnail(spec: dict, d: Path) -> Path:
    """A real frame of the episode at full 1080x1920, with the short Arabic title drawn by the renderer itself."""
    s = copy.deepcopy(spec)
    t = s["thumb_t"]
    s["captions"] = [{"t0": t - 1, "t1": t + 1, "text": s["title"].split("|")[0].strip(), "y": 0.2, "size": 0.085}]
    p = d / "thumb_spec.json"
    p.write_text(json.dumps(s, ensure_ascii=False))
    sd = d / "thumb"
    render(p, d / "thumb_tmp.mp4", 1.0, f"{t:.2f}", sd)
    src = next(sd.glob("*.jpg"))
    out = d / f"{spec['id']}_thumb.jpg"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-map_metadata", "-1", "-q:v", "2", str(out)], check=True)
    for f in [d / "thumb_tmp.mp4", p, *sd.glob("*")]:
        f.unlink(missing_ok=True)
    return out


def duplicates(eid: str, hashes: list[str]) -> dict:
    hist_p = OUT / "hashes.json"
    hist = json.loads(hist_p.read_text()) if hist_p.exists() else {}
    worst, match = 64.0, None
    for vid, hs in hist.items():
        if vid == eid:
            continue
        dist = sum(hamming(a, b) for a, b in zip(hashes, hs)) / max(1, len(hashes))
        if dist < worst:
            worst, match = dist, vid
    hist[eid] = hashes
    hist_p.write_text(json.dumps(hist))
    return {"duplicate": worst < 6, "closest": match, "mean_frame_distance_bits": round(worst, 2)}


def make(eid: str, scale: float) -> dict:
    t0 = time.time()
    spec, sp = write_spec(eid)
    d = sp.parent
    rec = {"id": eid, "render_scale": scale}
    old = json.loads((d / "record.json").read_text()) if (d / "record.json").exists() else {}
    if os.environ.get("REUSE_RENDER") and (d / "silent.mp4").exists() and old.get("render_scale") == scale:
        # metadata-only change: the frames are unchanged, so keep the existing silent render
        info = {"render_seconds": old["render_seconds"], "width": int(old["native_resolution"].split("x")[0]),
                "height": int(old["native_resolution"].split("x")[1])}
    else:
        info = render(sp, d / "silent.mp4", scale)
    rec["render_seconds"] = info["render_seconds"]
    rec["native_resolution"] = f"{info['width']}x{info['height']}"
    audio(spec, d / "audio.wav")
    mp4 = d / f"{eid}.mp4"
    mux(d / "silent.mp4", d / "audio.wav", mp4)
    rec["qc"] = qc(mp4)
    rec["safety"] = safety({**spec, "template": "lulu-sultan", "category": "story"})
    rec["rights"] = rights(spec)
    rec["duplicates"] = duplicates(eid, frame_hashes(mp4))
    rec["thumbnail"] = thumbnail(spec, d).name
    reasons = [k for k, ok in rec["qc"]["checks"].items() if not ok]
    if rec["safety"]["verdict"] != "PASS":
        reasons.append(f"safety:{rec['safety']['verdict']}")
    if rec["rights"]["verdict"] != "PASS":
        reasons.append("rights:BLOCK")
    if rec["duplicates"]["duplicate"]:
        reasons.append("duplicate")
    rec.update(status="ready" if not reasons else "quarantine", reasons=reasons, sha256=sha256_file(mp4),
               wall_s=round(time.time() - t0, 1))
    (d / "record.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1))
    return rec


def stills(eid: str, times: str, scale: float) -> Path:
    _, sp = write_spec(eid)
    sd = sp.parent / "stills"
    for f in sd.glob("*.jpg"):
        f.unlink()
    render(sp, sp.parent / "st_tmp.mp4", scale, times, sd)
    fs = sorted(sd.glob("t*.jpg"))
    k, cols = len(fs), min(6, len(fs))
    lay = "|".join(("+".join(["w0"] * (i % cols)) or "0") + "_" + ("+".join(["h0"] * (i // cols)) or "0") for i in range(k))
    sheet = sp.parent / "sheet.jpg"
    args = [x for f in fs for x in ("-i", str(f))]
    fc = f"xstack=inputs={k}:layout={lay}:fill=black" if k > 1 else "null"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args, "-filter_complex", fc, str(sheet)], check=True)
    return sheet


def main(argv: list[str]) -> None:
    scale = 0.6667
    if "--scale" in argv:
        i = argv.index("--scale")
        scale = float(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
    cmd, *rest = argv
    if cmd == "stills":
        print(stills(rest[0], rest[1], scale if "--scale" in sys.argv else 0.34))
    elif cmd == "make":
        for eid in rest:
            r = make(eid, scale)
            print(json.dumps({k: r[k] for k in ("id", "status", "reasons", "render_seconds", "wall_s")}, ensure_ascii=False))
    elif cmd == "spec":
        for eid in rest:
            print(write_spec(eid)[1])
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
