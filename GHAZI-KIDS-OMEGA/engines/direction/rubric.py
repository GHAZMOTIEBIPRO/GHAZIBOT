"""Creative rubric /100 (story 20, design 20, animation 20, sound & rhythm 20, clarity & age value 20).

AUTOMATIC PROXIES ONLY. Each point is tied to something measured in the output folder (storyboard, shot plan, QC,
sound report, final-MP4 ASR). It cannot see charm, humour or beauty, and it was written after the Phase III defects
were known, so it rewards fixing exactly those. The 85/100 publishing threshold is NOT applied until the owner has
scored the same videos by hand and the two scales are compared (calibration). Safety and rights gates are separate
and are never traded against this score.
"""
from __future__ import annotations

from pathlib import Path

from engines.common import load_json

AGE = {"4-6": {"max_wps": 2.6, "min_pause": 0.5, "max_caption_words": 9},
       "7-9": {"max_wps": 3.0, "min_pause": 0.35, "max_caption_words": 12}}


def score(out_dir: Path, script: dict, final_asr: dict | None = None) -> dict:
    tl = load_json(out_dir / "storyboard.json", {}) or {}
    plan = load_json(out_dir / "shot_plan.json", None)
    qc = (load_json(out_dir / "qc.json", {}) or {}).get("measured", {})
    snd = load_json(out_dir / "sound_report.json", None)
    age = AGE.get(script.get("age_band", "4-6"), AGE["4-6"])
    scenes = script["scenes"]
    v2 = script.get("format") == "story_v2"
    items, defects = [], []

    def add(cat, name, got, out_of, evidence):
        items.append({"category": cat, "item": name, "points": round(got, 1), "out_of": out_of, "evidence": evidence})

    # ---- story
    beats = [s.get("beat") for s in scenes]
    arc = sum(b in beats for b in ("setup", "resolution")) + bool({"event", "problem"} & set(beats))
    add("story", "beginning / event / resolution annotated and in order", 8 * arc / 3, 8, f"beats={beats if v2 else 'not annotated'}")
    res = [s for s in scenes if s.get("beat") == "resolution"]
    acts = {a["do"] for s in res for a in s.get("actions", [])}
    add("story", "resolution happens through the characters' own action", 6 if acts & {"push", "walk", "jump", "cheer"} else 0, 6,
        f"resolution actions={sorted(acts)}")
    add("story", "ending scene carries the learning goal", 6 if scenes[-1].get("beat") == "ending" or "ending" in beats else 0, 6,
        script.get("learning_goal", ""))
    # ---- design
    looks = {(s.get("set") or s.get("bg"), s.get("time", "")) for s in scenes}
    add("design", "places / light changes across the story", min(10, 2.5 * len(looks)) if len(looks) > 1 else 0, 10,
        f"{len(looks)} distinct")
    shots = {s.get("shot", {}).get("type", "fixed") for s in scenes} if v2 else {"fixed"}
    add("design", "shot sizes vary (wide / medium / close)", {1: 0, 2: 3}.get(len(shots), 5), 5, f"{sorted(shots)}")
    errs = [i for i in (plan or {}).get("static_issues", []) if i["severity"] == "error"]
    add("design", "staging rules pass (hero grounded, nothing over counted items)", 5 if plan is not None and not errs else 0, 5,
        "director checks ran" if plan is not None else "no director checks (old format)")
    for e in errs:
        defects.append({**e, "where": "direction"})
    # ---- animation
    keys = [len(s["camera"]) for s in (plan or {}).get("scenes", [])]
    add("animation", "camera moves in every shot", 6 * sum(k > 1 for k in keys) / max(1, len(keys)) if keys else 0, 6,
        f"camera keys per scene={keys}" if keys else "single slow zoom only")
    per_scene = [len(s.get("actions", [])) for s in scenes] if v2 else [sum(1 for ln in s["lines"] if ln.get("pose") not in (None, "idle")
                                                                              or ln.get("action")) for s in scenes]
    add("animation", "acting beats per scene (>= 2)", 8 * sum(min(2, n) for n in per_scene) / (2 * len(per_scene)), 8, f"{per_scene}")
    flap = any(ln.get("who") != "narrator" and ln.get("say") for s in scenes for ln in s["lines"])
    add("animation", "no open/close robotic mouth (narrator or silent)", 0 if flap else 3, 3,
        "character lip-flap" if flap else "narrator/silent")
    add("animation", "depth: parallax layers", 3 if v2 else 0, 3, "5 layers" if v2 else "flat picture")
    # ---- sound & rhythm
    lufs, tp = qc.get("integrated_lufs"), qc.get("true_peak_dbfs")
    add("sound", "loudness -16 +/- 1 LUFS", 4 if lufs is not None and abs(lufs + 16) <= 1 else 0, 4, f"{lufs} LUFS")
    add("sound", "true peak <= -1 dBTP", 3 if tp is not None and tp <= -1 else 0, 3, f"{tp} dBTP")
    smr = (snd or {}).get("min_speech_to_music_db")
    spoken = [ln for s in tl.get("scenes", []) for ln in s["lines"] if ln.get("wav")]
    if not spoken:
        add("sound", "speech clear over music (n/a: no speech)", 6, 6, "silent video")
    else:
        add("sound", "speech >= 15 dB over music on every line", 6 if smr is not None and smr >= 15 else (3 if smr and smr >= 10 else 0), 6,
            f"min {smr} dB" if smr is not None else "not measured (old mix)")
    pace = (plan or {}).get("pace") or _pace(tl)
    pauses = [p["pause_after"] for p in pace[:-1]]
    ok_p = sum(p >= age["min_pause"] for p in pauses) / max(1, len(pauses)) if pauses else 1
    add("sound", f"comprehension pauses >= {age['min_pause']} s", 4 * ok_p, 4, f"pauses={pauses}")
    fast = [p for p in pace if p["words_per_second"] > age["max_wps"]]
    add("sound", f"narration pace <= {age['max_wps']} words/s", 3 if not fast else 0, 3, f"{len(fast)} fast lines")
    # ---- clarity & age value
    if not spoken:
        add("clarity", "critical words (n/a: silent)", 8, 8, "silent")
        add("clarity", "final-MP4 WER (n/a: silent)", 4, 4, "silent")
    elif final_asr:
        add("clarity", "0 critical educational words missed on the final MP4", 8 if final_asr.get("critical_missing") == 0 else 0, 8,
            f"missed={final_asr.get('critical_missing')}")
        add("clarity", "final-MP4 normalised WER <= 5 %", 4 if final_asr.get("wer_norm", 1) <= .05 else 0, 4,
            f"{final_asr.get('wer_norm')}")
    else:
        add("clarity", "critical words on final MP4 (not measured)", 0, 8, "run scripts/voice_final_metrics.py")
        add("clarity", "final-MP4 WER (not measured)", 0, 4, "")
    long_caps = [ln for s in scenes for ln in s["lines"]
                 if len((ln.get("caption") or ln.get("say") or "").split()) > age["max_caption_words"]]
    add("clarity", "captions short enough to read", 4 if not long_caps else 0, 4, f"{len(long_caps)} long")
    d = qc.get("duration_s") or tl.get("duration")
    add("clarity", "duration 20-60 s", 4 if d and 20 <= d <= 60 else 0, 4, f"{d} s")
    for it in items:
        if it["points"] < it["out_of"]:
            defects.append({"severity": "note", "rule": it["item"], "msg": it["evidence"], "where": it["category"]})
    cats = {}
    for it in items:
        cats[it["category"]] = round(cats.get(it["category"], 0) + it["points"], 1)
    return {"kind": "AUTOMATIC PROXY - not a quality verdict; needs owner calibration before any threshold is used",
            "total": round(sum(cats.values()), 1), "by_category": cats, "items": items, "defects": defects,
            "human_score": None, "threshold_proposed": 85, "threshold_active": False}


def _pace(tl: dict) -> list[dict]:
    spoken = [ln for s in tl.get("scenes", []) for ln in s["lines"] if ln.get("wav")]
    out = []
    for i, ln in enumerate(spoken):
        dur = ln["_end"] - ln["_start"]
        nxt = spoken[i + 1]["_start"] if i + 1 < len(spoken) else tl["duration"]
        w = len((ln.get("caption") or ln.get("say") or "").split())
        out.append({"words_per_second": round(w / max(dur, .1), 2), "pause_after": round(nxt - ln["_end"], 2)})
    return out
