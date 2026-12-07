"""Phase V daily Shorts factory: silent blocky-world kids' Shorts, made end to end on this machine.

STORY -> RENDER -> AUDIO -> MUX -> QC -> SAFETY -> RIGHTS -> DUPLICATES -> EXPORT -> PACKAGE

* Each stage writes a file and records its sha256 in state.json. Resume trusts a stage only when its file is
  still there with the same hash (the stage table alone is never trusted).
* Nothing here uploads, publishes or records an approval. Ready files wait for the owner's own decision.
* Safety and rights are hard gates: a failed gate sends the video to quarantine/, whatever else it scores.
"""
from __future__ import annotations

import csv
import json
import os
import resource
import shutil
import subprocess
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from engines.audio import compose_music, mix, sfx, write_wav
from engines.blocky.discovery import discover
from engines.blocky.stories import CAST, generate
from engines.common import CONFIGS, DATA, ROOT, SAMPLE_RATE, load_json, save_json, sha256_file, sha256_text
from engines.control import Halted, get_control
from engines.copyright import check_manifest
from engines.safety import check_text
from engines.safety.duplicates import frame_hashes, hamming
from engines.safety.video_qc import flash_stats, loudness, probe

BLOCKY = Path(__file__).resolve().parent
EXPORTS = Path(os.environ.get("GK_EXPORT_DIR", ROOT / "exports"))
HISTORY = Path(os.environ.get("GK_BLOCKY_HISTORY", DATA / "blocky_history.json"))
ASSETS_COMMON = ["blocky:world", "lib:three-0.170.0", "font:noto-kufi-arabic", "music:procedural", "sfx:procedural"]
DISCLOSURE = ("رسوم متحركة ثلاثية الأبعاد أصلية مصنوعة بالحاسوب (محتوى مُولَّد بالكامل). الشخصيات والعالم من تصميم القناة، "
              "والقناة غير تابعة لأي لعبة أو شركة ألعاب.")
MFK_NOTE = "مصنوع للأطفال: اختر «نعم، إنه مصنوع للأطفال» عند الرفع."
BASE_TAGS = ["رسوم متحركة", "أطفال", "مكعبات", "كرتون", "قصص أطفال", "Shorts"]
DISCLOSURE_EN = ("Original computer-made 3D animation (fully generated). Characters and worlds are the channel's own; "
                 "this channel is not affiliated with any game or game company.")
BASE_TAGS_EN = ["kids animation", "cartoon", "blocks", "shorts", "no talking"]
MIN_SHOT_S, MAX_CUTS_PER_10S = 1.0, 6  # calm pacing: no rapid-fire cutting
_lock = threading.Lock()


def cpu_busy_s() -> float:
    """Busy CPU seconds of the whole machine (/proc/stat), so Chromium's GPU and renderer processes count too."""
    try:
        v = [int(x) for x in Path("/proc/stat").read_text().split("\n")[0].split()[1:]]
        return (sum(v) - v[3] - v[4]) / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError):
        return 0.0


def cfg() -> dict:
    return load_json(CONFIGS / "factory.json")


def stop_requested() -> str | None:
    s = get_control().get("state", "RUNNING")
    return None if s == "RUNNING" else s


# ------------------------------------------------------------------ history (signatures + visual fingerprints)
def load_history() -> dict:
    return load_json(HISTORY, {"signatures": [], "videos": {}}) or {"signatures": [], "videos": {}}


def remember(h: dict, spec: dict, hashes: list[str]) -> None:
    with _lock:
        if spec["signature"] not in h["signatures"]:
            h["signatures"].append(spec["signature"])
        h["videos"][spec["id"]] = {"signature": spec["signature"], "hashes": hashes, "hero": (spec.get("cast") or [""])[0],
                                   "category": spec.get("category", ""), "direction": spec.get("direction", spec.get("template"))}
        save_json(HISTORY, h)


# ------------------------------------------------------------------ stages
class Job:
    def __init__(self, spec: dict, work: Path):
        self.spec, self.dir = spec, work / spec["id"]
        self.dir.mkdir(parents=True, exist_ok=True)
        self.state_path = self.dir / "state.json"
        self.state = load_json(self.state_path, {"stages": {}, "timing": {}}) or {"stages": {}, "timing": {}}

    def done(self, stage: str, path: Path, key: str = "") -> bool:
        """A stage counts as done only if its file exists with the hash recorded when it was made, and the
        inputs it was made from (spec, engine code, earlier files) are unchanged."""
        rec = self.state["stages"].get(stage)
        return bool(rec) and rec.get("inputs", "") == key and path.exists() and sha256_file(path) == rec["sha256"]

    def mark(self, stage: str, path: Path, secs: float, key: str = "", **extra) -> None:
        self.state["stages"][stage] = {"file": path.name, "sha256": sha256_file(path), "inputs": key, **extra}
        self.state["timing"][stage] = round(secs, 2)
        save_json(self.state_path, self.state)

    def run(self, stage: str, path: Path, fn, inputs: tuple = ()) -> None:
        key = sha256_text("|".join(sha256_file(p) for p in inputs)) if inputs else ""
        if self.done(stage, path, key):
            return
        t0 = time.time()
        extra = fn() or {}
        self.mark(stage, path, time.time() - t0, key, **extra)


def stage_story(job: Job) -> None:
    p = job.dir / "spec.json"
    job.run("STORY", p, lambda: save_json(p, job.spec))


def stage_render(job: Job, scale: float) -> None:
    p = job.dir / "silent.mp4"

    def go():
        env = {**os.environ, "NODE_PATH": subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip()}
        r = subprocess.run(["node", str(BLOCKY / "render.cjs"), str(job.dir / "spec.json"), str(p), "--scale", str(scale)],
                           capture_output=True, text=True, env=env)
        last = (r.stdout.strip().splitlines() or ["{}"])[-1]
        info = json.loads(last) if last.startswith("{") else {}
        if r.returncode != 0 or not info.get("ok"):
            raise RuntimeError(f"render failed: {(r.stderr or last)[-400:]}")
        return {"render_seconds": info.get("render_seconds")}
    job.run("RENDER", p, go, (job.dir / "spec.json", BLOCKY / "web" / "scene.js", BLOCKY / "render.cjs"))


def stage_audio(job: Job) -> None:
    p = job.dir / "audio.wav"

    def go():
        sp, m = job.spec, job.spec.get("music", {})
        if sp.get("score"):  # Phase VI: music that follows the story (engines/blocky/score.py)
            from engines.blocky.score import compose_score, sfx2
            music = compose_score(sp)
            effects = [(e["t"], sfx2(e["kind"]) * 0.8) for e in sp.get("sfx", []) if e["t"] < sp["duration"] - 0.3]
        else:
            music = compose_music(sp["duration"] + 0.5, m.get("seed", 1), m.get("bpm", 104), m.get("root", 60))
            effects = [(e["t"], sfx(e["kind"]) * 0.8) for e in sp.get("sfx", []) if e["t"] < sp["duration"] - 0.3]
        write_wav(p, mix(sp["duration"], music, [], effects))
    job.run("AUDIO", p, go, (job.dir / "spec.json", BLOCKY / "score.py"))


def stage_mux(job: Job, c: dict) -> None:
    p = job.dir / f"{job.spec['id']}.mp4"

    def go():
        lf = f"loudnorm=I={c['lufs_target']}:TP={c['true_peak']}:LRA=11,aresample={SAMPLE_RATE}"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(job.dir / "silent.mp4"), "-i", str(job.dir / "audio.wav"),
                        "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-af", lf, "-c:a", "aac", "-b:a", "160k", "-ar", str(SAMPLE_RATE),
                        "-shortest", "-movflags", "+faststart", str(p)], check=True)
    job.run("MUX", p, go, (job.dir / "silent.mp4", job.dir / "audio.wav"))


def qc(path: Path, c: dict) -> dict:
    info = probe(path)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    num, den = map(int, v["r_frame_rate"].split("/"))
    dur = float(info["format"]["duration"])
    fl, ld = flash_stats(path), loudness(path)
    checks = {
        "resolution_1080x1920": (v["width"], v["height"]) == (1080, 1920),
        "fps_30": round(num / den) == 30,
        "codec_h264": v["codec_name"] == "h264",
        "audio_aac": a is not None and a["codec_name"] == "aac",
        "pix_fmt_yuv420p": v.get("pix_fmt") == "yuv420p",
        f"duration_{c['min_s']:g}_{c['max_s']:g}s": c["min_s"] <= dur <= c["max_s"],
        "no_photosensitive_flashing": fl["max_flashes_in_1s"] <= 3,
        "loudness_-19_-13_lufs": ld["integrated_lufs"] is not None and -19 <= ld["integrated_lufs"] <= -13,
        "true_peak_le_-1dbfs": ld["true_peak_dbfs"] is not None and ld["true_peak_dbfs"] <= -1.0,
        "no_sudden_loud_sounds": ld["max_above_typical_db"] <= 12.0,
    }
    return {"passed": all(checks.values()), "checks": checks,
            "measured": {"duration_s": round(dur, 2), "size_mb": round(int(info["format"]["size"]) / 1e6, 2), **fl, **ld}}


def safety(spec: dict) -> dict:
    """Text gate over everything the viewer or the platform sees, plus structural rules for this format."""
    texts = [spec["title"], spec["description"], " ".join(spec.get("tags", [])), spec.get("title_en", ""), spec.get("description_en", ""),
             " ".join(spec.get("tags_en", []))]
    findings = [f for t in texts if t for f in check_text(t)]
    pace = pacing(spec)
    if not pace["calm"]:
        findings.append({"category": "pacing", "term": f"shots {pace}", "action": "HUMAN_REVIEW"})
    if spec.get("voice"):
        findings.append({"category": "voice", "term": "speech is not allowed in the silent format", "action": "BLOCK"})
    flags = {"forced_replay_ending": False, "loud_jump_scare": False, "gambling_or_purchase": False,
             "overstimulating_pace": not pace["calm"]}
    verdict = "BLOCK" if any(f["action"] == "BLOCK" for f in findings) else (
        "HUMAN_REVIEW" if findings else "PASS")
    return {"verdict": verdict, "findings": findings, "format_flags": flags}


def pacing(spec: dict) -> dict:
    """Shot lengths and cut rate: a calm Short for 6-9 year olds holds each shot at least a second."""
    sh = sorted(spec.get("shots", []), key=lambda x: x["t0"])
    lens = [x["t1"] - x["t0"] for x in sh]
    worst = 0
    for x in sh:
        worst = max(worst, sum(1 for y in sh if x["t0"] <= y["t0"] < x["t0"] + 10))
    shortest = round(min(lens), 2) if lens else 0
    return {"calm": shortest >= MIN_SHOT_S and worst <= MAX_CUTS_PER_10S, "shortest_shot_s": shortest, "max_cuts_per_10s": worst}


def rights(spec: dict) -> dict:
    assets = ASSETS_COMMON + [f"blocky:char:{c}" for c in spec.get("cast", [])]
    names = [CAST[c]["name"] for c in spec.get("cast", [])] + [spec["title"]] + spec.get("tags", []) + \
        [x for x in [spec.get("title_en")] + spec.get("tags_en", []) if x]
    r = check_manifest({"assets": assets, "names": names})
    return {**r, "asset_ids": assets}


def duplicates(spec: dict, hashes: list[str], hist: dict) -> dict:
    """Same story signature, or near-identical frames (mean aHash distance over 8 frames < 6 bits) = duplicate."""
    worst, match = 64.0, None
    with _lock:
        videos = dict(hist["videos"])
    for vid, rec in videos.items():
        if vid == spec["id"] or not rec.get("hashes"):
            continue
        d = sum(hamming(a, b) for a, b in zip(hashes, rec["hashes"])) / max(1, len(hashes))
        if d < worst:
            worst, match = d, vid
    same_sig = any(rec.get("signature") == spec["signature"] for vid, rec in videos.items() if vid != spec["id"])
    dup = same_sig or worst < 6
    return {"duplicate": dup, "same_signature": same_sig, "closest": match, "mean_frame_distance_bits": round(worst, 2)}


def produce(spec: dict, work: Path, hist: dict, c: dict) -> dict:
    job, t0 = Job(spec, work), time.time()
    rec = {"id": spec["id"], "template": spec["template"], "category": spec["category"]}
    try:
        stage_story(job)
        for attempt in range(1 + c["max_repair_attempts"]):
            try:
                stage_render(job, c["render_scale"])
                break
            except RuntimeError:
                if attempt == c["max_repair_attempts"]:
                    raise
        stage_audio(job)
        stage_mux(job, c)
        mp4 = job.dir / f"{spec['id']}.mp4"
        rec["qc"] = qc(mp4, c)
        rec["safety"] = safety(spec)
        rec["rights"] = rights(spec)
        hashes = frame_hashes(mp4)
        rec["duplicates"] = duplicates(spec, hashes, hist)
        reasons = [k for k, ok in rec["qc"]["checks"].items() if not ok]
        if rec["safety"]["verdict"] != "PASS":
            reasons.append(f"safety:{rec['safety']['verdict']}")
        if rec["rights"]["verdict"] != "PASS":
            reasons.append("rights:BLOCK")
        if rec["duplicates"]["duplicate"]:
            reasons.append("duplicate")
        rec["status"] = "ready" if not reasons else "quarantine"
        rec["reasons"] = reasons
        rec["hashes"] = hashes
        if rec["status"] == "ready":
            remember(hist, spec, hashes)
    except Exception as e:  # recorded, never hidden: the video goes to quarantine with the error
        rec.update(status="quarantine", reasons=[f"error: {str(e)[:300]}"])
    rec["timing"] = {**job.state.get("timing", {}), "wall_s": round(time.time() - t0, 1)}
    return rec


# ------------------------------------------------------------------ export + package
def metadata_row(spec: dict, rec: dict, c: dict, sha: str) -> dict:
    desc = f"{spec['description']}\n\n{DISCLOSURE}"
    tags = list(dict.fromkeys(spec.get("tags", []) + BASE_TAGS))
    tags_en = list(dict.fromkeys(spec.get("tags_en", []) + BASE_TAGS_EN))
    desc_en = f"{spec.get('description_en', '')}\n\n{DISCLOSURE_EN}".strip()
    from engines.blocky.bilingual import upload_titles
    t_ar, t_en = upload_titles(spec) if spec.get("score") else (spec["title"], spec.get("title_en", ""))
    return {"id": spec["id"], "file": f"{spec['id']}.mp4", "title": t_ar, "description": desc, "tags": "، ".join(tags),
            "title_en": t_en, "description_en": desc_en, "tags_en": ", ".join(tags_en),
            "direction": spec.get("direction", spec["template"]), "theme": spec.get("theme", ""),
            "category": spec["category"], "template": spec["template"], "age_band": c["age_band"], "language": c["language"],
            "duration_s": rec.get("qc", {}).get("measured", {}).get("duration_s"), "made_for_kids": MFK_NOTE,
            "synthetic_disclosure": "نعم: محتوى مصنوع بالحاسوب بالكامل (فعّل إفصاح المحتوى المعدّل/الاصطناعي إن طلبته المنصة)",
            "asset_sources": "؛ ".join(rec.get("rights", {}).get("asset_ids", [])),
            "licenses": "شخصيات وعالم وموسيقى ومؤثرات أصلية مولدة بالكود (ملك المالك)؛ three.js MIT؛ خط Noto Kufi Arabic OFL-1.1",
            "sha256": sha, "qc_status": rec["status"], "reasons": " | ".join(rec.get("reasons", []))}


README_AR = """# دفعة {day} — مقاطع Shorts جاهزة للمراجعة

هذه الملفات **لم تُرفع إلى أي منصة**. قرار النشر لك وحدك.

- العدد الجاهز: {ready} — المعزول: {quarantine} (لا تنشر المعزول؛ أسباب العزل في manifest.json).
- المواصفات: MP4 بدقة 1080×1920، H.264/AAC، 30 إطارًا/ث، المدة بين 15 و45 ثانية، بدون كلام (موسيقى ومؤثرات هادئة).

## خطوات الرفع من الهاتف (YouTube Studio أو تطبيق YouTube)
1. نزّل الملف وافتح `metadata.csv` لنسخ العنوان والوصف والوسوم لكل مقطع (عمود `file` يطابق اسم الفيديو).
2. عند الرفع اختر: **نعم، إنه مصنوع للأطفال**.
3. إن سألتك المنصة عن المحتوى المعدّل أو الاصطناعي فأجب بحسب الحقيقة: المقطع رسوم متحركة مصنوعة بالحاسوب.
4. لا تكتب في العنوان أسماء ألعاب أو شخصيات مملوكة لغيرك؛ القناة غير تابعة لأي لعبة.
5. شاهد المقطع كاملًا قبل النشر، وتأكد أنه مناسب لطفلك أنت.

لا توجد أي وعود بأرباح أو مشاهدات؛ النتائج تعتمد على المنصة والجمهور.
"""


def package(day: str, recs: list[dict], specs: dict, c: dict, out: Path) -> dict:
    ready_dir, q_dir = out / "ready", out / "quarantine"
    ready_dir.mkdir(parents=True, exist_ok=True)
    q_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for rec in recs:
        sp = specs[rec["id"]]
        src = out / "work" / rec["id"] / f"{rec['id']}.mp4"
        dest_dir = ready_dir if rec["status"] == "ready" else q_dir
        sha = ""
        if src.exists():
            dest = dest_dir / src.name
            shutil.copy2(src, dest)
            sha = sha256_file(dest)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{min(6.0, sp['duration'] * 0.4):.2f}", "-i", str(dest),
                            "-frames:v", "1", "-vf", "scale=360:-2", "-q:v", "4", str(dest_dir / f"{rec['id']}.jpg")], check=False)
        rows.append(metadata_row(sp, rec, c, sha))
    with open(out / "metadata.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    ready = [r for r in rows if r["qc_status"] == "ready"]
    guide = README_AR.format(day=day, ready=len(ready), quarantine=len(rows) - len(ready))
    (out / "README_AR.md").write_text(guide, encoding="utf-8")
    (out / "upload_guide_ar.md").write_text(guide, encoding="utf-8")
    (out / "licenses_summary.md").write_text(LICENSES_MD, encoding="utf-8")
    save_json(out / "metadata.json", ready)
    (out / "SHA256SUMS.txt").write_text("".join(f"{r['sha256']}  videos/{r['file']}\n" for r in ready), encoding="utf-8")
    manifest = {"day": day, "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "uploaded": False,
                "status_words": "ready_for_owner_review (not published, not human-approved)",
                "approved_by_human": False, "videos": [{k: v for k, v in r.items() if k != "hashes"} for r in recs], "metadata": rows}
    save_json(out / "manifest.json", manifest)
    from engines.blocky.learn import write_template
    write_template(day, ready, out)  # the owner fills in views after publishing: studio.py views import
    parts = make_zips(day, out, [r["file"] for r in ready], c["zip_part_mb"])
    verify_zips(out, parts, {r["file"]: r["sha256"] for r in ready})
    manifest["zips"] = parts
    save_json(out / "manifest.json", manifest)
    return {"ready": len(ready), "quarantine": len(rows) - len(ready), "zips": parts}


LICENSES_MD = """# Licences summary
- Characters, worlds, props, animation, music and sound effects: original, generated by this project's code (owner's IP).
- three.js (rendering library): MIT. Noto fonts: SIL OFL-1.1 (no on-screen text in silent videos).
- No third-party characters, logos, game assets, voices, music or clips are used. Not affiliated with any game.
"""


def verify_zips(out: Path, parts: list[dict], sums: dict[str, str]) -> None:
    """Reopen every part: CRC test, each video's SHA-256 matches SHA256SUMS, no stray files, no secrets."""
    allowed = {"metadata.csv", "metadata.json", "README_AR.md", "upload_guide_ar.md", "manifest.json",
               "views_template.csv", "SHA256SUMS.txt", "licenses_summary.md"}
    import hashlib
    seen = []
    for p in parts:
        with zipfile.ZipFile(out / p["file"]) as zf:
            if zf.testzip() is not None:
                raise RuntimeError(f"corrupt zip {p['file']}")
            for n in zf.namelist():
                if n.startswith("videos/"):
                    fn = n[len("videos/"):]
                    if hashlib.sha256(zf.read(n)).hexdigest() != sums.get(fn):
                        raise RuntimeError(f"sha mismatch {n} in {p['file']}")
                    seen.append(fn)
                elif n not in allowed:
                    raise RuntimeError(f"unexpected file {n} in {p['file']}")
                elif b"AIza" in zf.read(n):
                    raise RuntimeError(f"possible API key in {n}")
        p["verified"] = True
    if sorted(seen) != sorted(sums):
        raise RuntimeError("zips do not hold every ready video exactly once")


def make_zips(day: str, out: Path, files: list[str], part_mb: float) -> list[dict]:
    """Standalone ZIP parts (each opens on a phone by itself), each under part_mb; metadata goes in every part."""
    for old in out.glob(f"GhaziKids_{day}_part*.zip"):
        old.unlink()
    common = [p for p in (out / "metadata.csv", out / "metadata.json", out / "upload_guide_ar.md", out / "manifest.json",
                          out / "views_template.csv", out / "SHA256SUMS.txt", out / "licenses_summary.md") if p.exists()]
    budget = part_mb * 1e6 - sum(p.stat().st_size for p in common) - 64e3
    groups, cur, size = [], [], 0.0
    for fn in files:
        s = (out / "ready" / fn).stat().st_size
        if cur and size + s > budget:
            groups.append(cur)
            cur, size = [], 0.0
        cur.append(fn)
        size += s
    if cur:
        groups.append(cur)
    parts = []
    for i, g in enumerate(groups, 1):
        z = out / f"GhaziKids_{day}_part{i}.zip"
        with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED) as zf:  # MP4 is already compressed
            for p in common:
                zf.write(p, p.name)
            for fn in g:
                zf.write(out / "ready" / fn, f"videos/{fn}")
        parts.append({"file": z.name, "videos": g, "size_mb": round(z.stat().st_size / 1e6, 2), "sha256": sha256_file(z)})
    return parts


# ------------------------------------------------------------------ batch
def run_batch(day: str, n: int | None = None, workers: int | None = None, only: list[str] | None = None,
              out_root: Path | None = None) -> dict:
    c = cfg()
    n = min(n or c["daily_target"], c["daily_max"])
    workers = workers or c["workers"]
    out = (out_root or EXPORTS) / day
    work = out / "work"
    work.mkdir(parents=True, exist_ok=True)
    hist = load_history()
    disc = discover(day, hist)  # DISCOVER + RANK (hypotheses unless measured)
    existing = sorted(p.name for p in work.iterdir() if p.is_dir())
    # resume: specs already started today are finished first; new stories only fill the remainder
    specs = {p: load_json(work / p / "spec.json") for p in existing if (work / p / "spec.json").exists()}
    todo = n - len(specs)
    if todo > 0:
        sigs = set(hist["signatures"]) | {s["signature"] for s in specs.values()}
        for s in generate(day, todo, sigs, start_index=len(existing) + 1, only=only, directions_share=c.get("directions_share", 0.0),
                               portfolio=c.get("portfolio")):
            specs[s["id"]] = s
    ru0, t0, busy0 = resource.getrusage(resource.RUSAGE_CHILDREN), time.time(), cpu_busy_s()
    recs, halted = [], None

    def one(sp):
        nonlocal halted
        st = stop_requested()
        if st:
            halted = st
            return None
        return produce(sp, work, hist, c)

    with ThreadPoolExecutor(max_workers=workers) as ex:
        for r in ex.map(one, list(specs.values())):
            if r:
                recs.append(r)
    wall = time.time() - t0
    ru = resource.getrusage(resource.RUSAGE_CHILDREN)
    summary = {"discovery": {"trend_data": disc["trend_data"], "top_ideas": [i["template"] for i in disc["ideas"][:5]]},
               "day": day, "requested": n, "produced": len(recs), "halted_by": halted, "workers": workers,
               "wall_s": round(wall, 1), "cpu_s_children": round((ru.ru_utime - ru0.ru_utime) + (ru.ru_stime - ru0.ru_stime), 1),
               "cpu_s_machine": round(cpu_busy_s() - busy0, 1), "cpus": os.cpu_count(),
               "peak_child_rss_mb": round(ru.ru_maxrss / 1024, 1)}
    from engines.blocky.directions import theme_for
    from engines.blocky.learn import report as learn_report
    summary["theme"] = theme_for(day)["id"]
    summary["learning"] = learn_report()
    summary["directions"] = sorted({s.get("direction", s["template"]) for s in specs.values()})
    if recs:
        summary.update(package(day, recs, specs, c, out))
    summary["disk_mb"] = round(sum(p.stat().st_size for p in out.rglob("*") if p.is_file()) / 1e6, 1)
    summary["per_video"] = [{"id": r["id"], "template": r["template"], "status": r["status"], "reasons": r.get("reasons", []),
                             "timing": r.get("timing")} for r in recs]
    save_json(out / "batch_report.json", summary)
    return summary


def schedule_line(hour_utc: int = 2) -> str:
    """The crontab line for a machine that stays on. This session's container is not such a machine."""
    return f"17 {hour_utc % 24} * * * cd {ROOT} && python studio.py batch >> data/batch.log 2>&1"


__all__ = ["run_batch", "produce", "qc", "safety", "rights", "duplicates", "make_zips", "Halted", "schedule_line"]
