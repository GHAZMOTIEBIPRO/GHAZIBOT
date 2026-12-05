"""Build the private phone review page (Phase III P0.1): the 9 MP4s + voice samples, statuses read from outputs.

Nothing here approves anything: the page shows measured gates and the sha256 the owner's approval must bind to.
python scripts/build_review_site.py <out_dir> [<character_ab_dir>] [<old_render_dir>]
"""
from __future__ import annotations

import hashlib
import html
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engines.common import DATA, OUTPUTS, ROOT, load_json  # noqa: E402

E = html.escape
OLD_DIR: str | None = None


def mp3(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-ac", "1", "-b:a", "64k", str(dst)], check=True)


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def videos(out: Path) -> list[dict]:
    rows = []
    for p in sorted((DATA / "scripts").glob("gk-*.json")):
        sc, d = load_json(p), OUTPUTS / p.stem
        mp4 = d / f"{p.stem}.mp4"
        if not mp4.exists():
            continue
        shutil.copy2(mp4, out / "v" / mp4.name)
        qc = load_json(d / "qc.json", {}) or {}
        v = load_json(d / "voice_qa.json", {}) or {}
        asr = v.get("asr") or {}
        rows.append({"id": p.stem, "title": sc.get("title_ar") or sc.get("title") or p.stem, "lang": sc.get("language"),
                     "dur": (qc.get("measured") or {}).get("duration_s"), "qc": "PASS" if qc.get("passed") else "FAIL",
                     "voice": v.get("verdict", "—"), "wer": asr.get("corpus_wer"), "cer": asr.get("corpus_cer"),
                     "findings": v.get("findings", []), "sha": sha(mp4), "mb": round(mp4.stat().st_size / 1e6, 1),
                     "file": f"v/{mp4.name}"})
    return rows


def samples(out: Path, ab: Path | None) -> dict:
    s = {"blind": [], "pairs": [], "ab": []}
    bench = ROOT / "reports" / "voice" / "benchmark" / "samples"
    for lab in sorted(p.name for p in bench.iterdir() if p.is_dir()):
        for f in sorted((bench / lab).glob("*.ogg")):
            mp3(f, out / "a" / "blind" / lab / f"{f.stem}.mp3")
            s["blind"].append({"lab": lab, "id": f.stem, "file": f"a/blind/{lab}/{f.stem}.mp3"})
    ba = ROOT / "reports" / "voice" / "before_after"
    for r in load_json(ba / "index.json", []):
        stem = f"{r['video'][:6]}_{r['line']:02d}"
        for k in ("before", "after"):
            mp3(ba / f"{stem}_{k}.ogg", out / "a" / "ba" / f"{stem}_{k}.mp3")
        s["pairs"].append(r | {"b": f"a/ba/{stem}_before.mp3", "a": f"a/ba/{stem}_after.mp3"})
    if ab and (ab / "character_ab.json").exists():
        res = load_json(ab / "character_ab.json")
        for r in res["rows"]:
            mp3(ab / f"{r['id']}.wav", out / "a" / "ab" / f"{r['id']}.mp3")
            s["ab"].append(r | {"file": f"a/ab/{r['id']}.mp3"})
        s["ab_summary"] = res["summary"]
    old = Path(OLD_DIR or "-") / "gk-001-count-apples" / "gk-001-count-apples.mp4"  # previous render + its storyboard
    new = OUTPUTS / "gk-001-count-apples" / "gk-001-count-apples.mp4"
    s["chain"] = [(lab, f) for lab, src, f in (("من MP4 القديم (مع التحويل)", old, "a/chain/old_mp4_l04.mp3"),
                                               ("من MP4 الجديد (دون تحويل)", new, "a/chain/new_mp4_l04.mp3"))
                  if mp4_clip(src, 4, out / f)]
    return s


def spoken(sb) -> list[dict]:
    """Dialogue entries with their timing, in order, from storyboard.json (any nesting)."""
    if isinstance(sb, dict):
        return ([sb] if "say" in sb and "_start" in sb else []) + [x for v in sb.values() for x in spoken(v)]
    if isinstance(sb, list):
        return [x for v in sb for x in spoken(v)]
    return []


def mp4_clip(mp4: Path, line: int, dst: Path) -> bool:
    """Cut one spoken line out of a final MP4 (voice + music), the way the viewer hears it."""
    lines = spoken(load_json(mp4.parent / "storyboard.json", {}) or {})
    if not mp4.exists() or len(lines) < line:
        return False
    ln = lines[line - 1]
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(max(0, ln["_start"] - 0.25)), "-to", str(ln["_end"] + 0.35), "-i", str(mp4),
                    "-vn", "-ac", "1", "-b:a", "96k", str(dst)], check=True)
    return True


def audio(f: str) -> str:
    return f'<audio controls preload="none" src="{E(f)}"></audio>'


def metrics(r: dict) -> str:
    return "" if r["wer"] is None else f" · WER {r['wer']:.3f} · CER {r['cer']:.3f}"


def page(rows: list[dict], s: dict) -> str:
    vids = "".join(
        f'<article class="v"><h3>{E(r["title"])} <small>{E(r["id"])}</small></h3>'
        f'<video controls playsinline preload="metadata" src="{E(r["file"])}"></video>'
        f'<dl><dt>المدة</dt><dd>{r["dur"]} ث</dd><dt>اللغة</dt><dd>{E(str(r["lang"]))}</dd>'
        f'<dt>الجودة التقنية</dt><dd>{r["qc"]}</dd><dt>بوابة النطق</dt><dd class="{r["voice"].lower()}">{E(r["voice"])}'
        f'{metrics(r)}</dd>'
        f'<dt>اعتمادك</dt><dd>لم يُسجَّل (بانتظار مشاهدتك)</dd></dl>'
        + (f'<p class="f">{"<br>".join(E(x) for x in r["findings"])}</p>' if r["findings"] else "")
        + f'<p class="sha">sha256 {r["sha"][:16]}… · {r["mb"]} MB</p></article>' for r in rows)
    ab = ""
    if s["ab"]:
        lab = {"raw": "الصوت المرخّص كما وُلّد (المعتمد الآن)", "post": "تحويل الطبقة بعد التوليد (طريقة المرحلة الثانية)",
               "cond": "مرجع بطبقة الشخصية", "spd": "سرعة الشخصية فقط"}
        summ = s.get("ab_summary", {})
        ab = ('<section><h2>«اثنان» ومحاولات بناء صوت الشخصية</h2><p>نفس الجمل ونفس البذرة؛ «سُمع» = ما فرّغه Whisper. '
              'النتيجة: الصوت دون تحويل 6/6 أسطر صحيحة؛ كل تحويل أفسد كلمات، فأُلغي التحويل.</p><p>'
              + " · ".join(f"{E(k)}: {v['lines_wer0']}/{v['lines']}" for k, v in summ.items()) + "</p>"
              + '<div class="row"><b>gk-001 سطر 4 «اثْنَانِ» (زيزو) — قبل: تحويل الطبقة</b>' + audio("a/ab/post_zizo_c1.mp3")
              + '<b>بعد: دون تحويل</b>' + audio("a/ab/raw_c1.mp3")
              + "".join(f"<b>{E(lab)}</b>{audio(f)}" for lab, f in s.get("chain", [])) + "</div>") + "".join(
            f'<div class="row"><b>{E(lab[r["id"].split("_")[0]])} · {E(r["id"])}</b><span>{E(r["ref"])}</span>'
            f'<span>سُمع: {E(r["hyp"])} (WER {r["wer"]})</span>{audio(r["file"])}</div>' for r in s["ab"]) + "</section>"
    pairs = "".join(f'<div class="row"><b>{E(p["video"][:6])} سطر {p["line"]} · {E(p["who"])}</b><span>{E(p["text"])}</span>'
                    f'<span>قبل (eSpeak)</span>{audio(p["b"])}<span>بعد (SILMA) — سُمع: {E(p["after_asr_heard"])}</span>{audio(p["a"])}</div>'
                    for p in s["pairs"])
    blind = "".join(f'<div class="row"><b>{E(b["lab"])} · {E(b["id"])}</b>{audio(b["file"])}</div>' for b in s["blind"])
    return f"""<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>مراجعة فيديوهات غازي كيدز</title>
<style>
/* VOICE calm review sheet. IDEA a screening-room log. PICTURE the videos themselves.
   COLOUR white/near-black, one warm accent. TYPE Noto Naskh Arabic. LAYOUT one column of phone-sized cards. */
:root{{color-scheme:light dark;--bg:light-dark(#fff,#141414);--ink:light-dark(#151515,#eee);--mut:light-dark(#666,#aaa);--line:light-dark(#e3e3e3,#333);--acc:#e0662d}}
:root[data-theme=light]{{color-scheme:light}}:root[data-theme=dark]{{color-scheme:dark}}
*{{box-sizing:border-box;min-width:0}}body{{margin:0;background:var(--bg);color:var(--ink);font:17px/1.6 "Noto Naskh Arabic",Tahoma,sans-serif}}
main{{max-width:760px;margin:auto;padding:20px 16px 60px}}h1{{font-size:30px;line-height:1.2;margin:.2em 0}}h2{{font-size:22px;margin-top:2em}}
.note{{border-inline-start:4px solid var(--acc);padding:6px 12px;color:var(--mut)}}
.v{{border-top:1px solid var(--line);padding:18px 0}}.v h3{{margin:0 0 8px;font-size:20px}}small,.sha{{color:var(--mut);font-size:13px}}
video{{width:100%;max-height:78vh;background:#000;border-radius:8px}}dl{{display:grid;grid-template-columns:8em 1fr;gap:2px 10px;margin:10px 0}}
dt{{color:var(--mut)}}dd{{margin:0}}.fail{{color:#c0392b;font-weight:700}}.pass{{color:#1e8449;font-weight:700}}.f{{font-size:14px;color:#c0392b}}
.row{{display:grid;gap:4px;padding:12px 0;border-top:1px solid var(--line)}}audio{{width:100%}}
</style><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Naskh+Arabic&display=swap"></head><body><main>
<h1>غازي كيدز — مراجعة قبل أي نشر</h1>
<p class="note">لم يُرفع أي فيديو، ولا يوجد اعتماد مسجّل. الاعتماد يُربط ببصمة sha256 لكل ملف؛ أي تعديل جوهري يلغيه.
النتائج الآلية (QC وWER) ليست موافقة على النشر.</p>
<h2>الفيديوهات ({len(rows)})</h2>{vids}{ab}
<section><h2>قبل / بعد (eSpeak ← SILMA)</h2>{pairs}</section>
<section><h2>عينات المقارنة العمياء A–F</h2><p>المفتاح محفوظ منفصلًا في المستودع؛ استمع وقيّم قبل فتحه.</p>{blind}</section>
</main></body></html>"""


def main(out_dir: str, ab_dir: str | None = None, old_dir: str | None = None) -> None:
    global OLD_DIR
    OLD_DIR = old_dir
    out = Path(out_dir)
    shutil.rmtree(out, ignore_errors=True)
    (out / "v").mkdir(parents=True)
    rows = videos(out)
    s = samples(out, Path(ab_dir) if ab_dir else None)
    (out / "index.html").write_text(page(rows, s), encoding="utf-8")
    (out / "videos.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(rows), "videos;", len(s["blind"]), "blind;", len(s["pairs"]), "pairs;", len(s["ab"]), "ab")


if __name__ == "__main__":
    main(*sys.argv[1:])
