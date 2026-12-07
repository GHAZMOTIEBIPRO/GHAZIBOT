"""Build the phone download page: every batch on one page, newest first, filterable by date and story type.

python scripts/build_batch_page.py <site_dir> <urls.json> 2026-12-06,2026-12-07,2026-12-08
Writes <site_dir>/index.html and copies thumbnails and CSVs under <site_dir>/b/<day>/ (and an MP4 when it has no
uploaded-asset URL in urls.json). Links are relative to the published page; nothing here claims a public URL.
Quarantined videos are listed with their reasons but never offered as downloads.
"""
from __future__ import annotations

import html
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engines.common import ROOT, load_json  # noqa: E402

KIND_AR = {"chain": "تفاعل متسلسل", "chase": "مطاردة مضحكة", "grow": "البذرة السحرية", "guess": "خمّن المفاجأة", "course": "سباق حواجز",
           "copycat": "رقص وتقليد", "hideseek": "غميضة", "quest": "مغامرة مركّبة", "bridge": "مغامرة", "key": "مغامرة", "race": "سباق",
           "train": "مركبات", "house": "بناء", "sort": "ألغاز", "hat": "كوميديا", "gift": "مفاجأة", "trampoline": "كوميديا",
           "chick": "حيوانات", "ball": "حيوانات", "machine": "روبوتات", "rocket": "روبوتات",
           "freeze": "رقصة التوقف"}
THEME_AR = {"chain_reactions": "تفاعلات متسلسلة", "comedy_gags": "كوميديا صامتة", "surprise_reveals": "مفاجآت وتخمين",
            "sports_day": "يوم الرياضة", "new_worlds": "عوالم جديدة", "friendship": "صداقة ومساعدة",
            "portfolio": "مزيج متوازن حسب دراسة السوق"}
NATIVE_NOTE = "الرسم الأصلي 720×1280 مكبّر إلى 1080×1920."

CSS = """:root{color-scheme:light dark;--bg:light-dark(#f6f8fa,#0f171e);--ink:light-dark(#1d2433,#eef3f6);--mute:light-dark(#5b6475,#9fb0bd);
--teal:#14a89b;--line:light-dark(#e1e6ec,#273340);--card:light-dark(#fff,#151f28);--chip:light-dark(#eef3f6,#1c2833);--bad:#d64545}
*{box-sizing:border-box;min-width:0}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 "Noto Naskh Arabic",Tahoma,sans-serif}
h1,h2,h3{font-family:"Noto Kufi Arabic",sans-serif;margin:0;line-height:1.35}h3{font-size:15px}
.top{background:var(--teal);color:#fff;padding:18px max(5vw,16px)}.top p{margin:6px 0 0;opacity:.93;font-size:15px}
.sticky{position:sticky;top:0;z-index:5;background:var(--bg);border-bottom:1px solid var(--line)}
.bar{padding:6px max(4vw,12px);display:flex;gap:6px;
overflow-x:auto;scrollbar-width:none}.bar::-webkit-scrollbar{display:none}
.chip{flex:none;border:1px solid var(--line);background:var(--chip);color:inherit;border-radius:999px;padding:6px 13px;min-height:38px;
font:600 14px "Noto Kufi Arabic",sans-serif;cursor:pointer}.chip[aria-pressed=true]{background:var(--teal);color:#fff;border-color:var(--teal)}
main{max-width:860px;margin:0 auto;padding:12px max(4vw,12px) 70px}
.day{margin:18px 0 26px}.dayhead{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 12px;margin:0 0 10px}
.box{border:1px solid var(--line);border-radius:16px;padding:12px;margin:0 0 14px;background:var(--card)}
.dl{border:0;cursor:pointer;display:inline-flex;align-items:center;min-height:42px;padding:7px 15px;margin:4px 0 4px 6px;border-radius:999px;
background:var(--teal);color:#fff;text-decoration:none;font:600 14px "Noto Kufi Arabic",sans-serif}.dl.alt{background:var(--chip);color:inherit;border:1px solid var(--line)}
.grid{display:grid;gap:12px;grid-template-columns:repeat(auto-fill,minmax(155px,1fr))}
.v{border:1px solid var(--line);border-radius:14px;overflow:hidden;background:var(--card);display:flex;flex-direction:column}
.v video{width:100%;aspect-ratio:9/16;display:block;background:#000}.v>div{padding:9px;display:flex;flex-direction:column;gap:4px;flex:1}
.en{direction:ltr;text-align:left;color:var(--mute);font:600 13px/1.4 system-ui,sans-serif}
.mute{color:var(--mute);font-size:13px}.kind{display:inline-block;font-size:12px;padding:1px 8px;border-radius:999px;background:var(--chip)}
details{font-size:13px}textarea{width:100%;font:13px/1.5 inherit;border-radius:8px;border:1px solid var(--line);background:transparent;color:inherit;padding:6px}
textarea.ltr{direction:ltr;text-align:left}.v .dl{margin:auto 0 0;justify-content:center}.hide{display:none!important}.bad{color:var(--bad)}"""

JS = """<script>
// Files are saved through the artifact's downloads capability (plain links cannot download inside the viewer).
let dl = null;
(async () => { try { dl = await claude.use("downloads"); } catch (e) { dl = null; } })();
document.addEventListener("click", async (e) => {
  const chip = e.target.closest(".chip");
  if (chip) { const k = chip.dataset.k, v = chip.dataset.v;
    document.querySelectorAll(`.chip[data-k="${k}"]`).forEach(c => c.setAttribute("aria-pressed", c === chip));
    filt[k] = v; apply(); return; }
  const b = e.target.closest("[data-src]"); if (!b) return; e.preventDefault();
  const label = b.dataset.label || b.textContent; b.dataset.label = label;
  if (!dl) { b.textContent = "التنزيل غير متاح هنا؛ افتح الصفحة في المتصفح"; return; }
  b.textContent = "جارٍ التحضير…";
  try { const r = await fetch(b.dataset.src); if (!r.ok) throw { code: "fetch_" + r.status };
    await dl.save({ filename: b.dataset.name, data: await r.blob() }); b.textContent = "تم الحفظ ✓";
  } catch (err) { const c = err && err.code;
    b.textContent = c === "declined" ? label : c === "host_unavailable" ? "افتح الصفحة في المتصفح لحفظ الملف" : "تعذّر التنزيل (" + (c || "خطأ") + ")، أعد المحاولة"; }
});
const filt = { day: "all", kind: "all" };
function apply() {
  document.querySelectorAll(".day").forEach(d => {
    const dayOk = filt.day === "all" || d.dataset.day === filt.day; let n = 0;
    d.querySelectorAll(".v").forEach(v => { const ok = dayOk && (filt.kind === "all" || v.dataset.kind === filt.kind); v.classList.toggle("hide", !ok); n += ok; });
    d.classList.toggle("hide", !dayOk || n === 0);
  });
}
</script>"""


def card(r: dict, day: str, urls: dict) -> str:
    f = r["file"]
    src = html.escape(urls.get(f, f"b/{day}/{f}"))
    kind = r.get("direction") or r.get("template", "")
    tags = html.escape(r["tags"]) + (" | " + html.escape(r["tags_en"]) if r.get("tags_en") else "")
    en = f'<p class="en">{html.escape(r["title_en"])}</p>' if r.get("title_en") else ""
    en_desc = (f'<details><summary>English description</summary><textarea class="ltr" rows="5" readonly>{html.escape(r["description_en"])}'
               f'</textarea></details>') if r.get("description_en") else ""
    return (f'<article class="v" data-kind="{html.escape(kind)}"><video controls preload="none" playsinline poster="b/{day}/{r["id"]}.jpg" '
            f'src="{src}"></video><div><h3>{html.escape(r["title"])}</h3>{en}'
            f'<p class="mute"><span class="kind">{KIND_AR.get(kind, kind)}</span> · {r["duration_s"]} ث</p>'
            f'<details><summary>الوصف للنسخ</summary><textarea rows="5" readonly>{html.escape(r["description"])}</textarea></details>{en_desc}'
            f'<details><summary>الوسوم / Tags</summary><textarea rows="3" readonly>{tags}</textarea></details>'
            f'<button class="dl" data-src="{src}" data-name="{f}">تنزيل الفيديو</button></div></article>')


def day_section(day: str, site: Path, urls: dict) -> tuple[str, list[str], int]:
    src = ROOT / "exports" / day
    man, rep = load_json(src / "manifest.json"), load_json(src / "batch_report.json", {}) or {}
    dest = site / "b" / day
    dest.mkdir(parents=True, exist_ok=True)
    ready = [r for r in man["metadata"] if r["qc_status"] == "ready"]
    for r in ready:
        for ext in ("jpg",) + (() if r["file"] in urls else ("mp4",)):
            p = src / "ready" / f"{r['id']}.{ext}"
            if p.exists():
                shutil.copy2(p, dest / p.name)
    extra = []
    for name in ("metadata.csv", "views_template.csv"):
        if (src / name).exists():
            shutil.copy2(src / name, dest / name)
            extra.append(name)
    zips = "".join(f'<button class="dl" data-src="{html.escape(urls[z["file"]])}" data-name="{z["file"]}">الجزء '
                   f'{z["file"].rsplit("part", 1)[1][:-4]} ({len(z["videos"])} مقاطع، {z["size_mb"]:.0f} م.ب)</button>'
                   for z in rep.get("zips", []) if z["file"] in urls)
    files = "".join(f'<button class="dl alt" data-src="b/{day}/{n}" data-name="GhaziKids_{day}_{n}">'
                    f'{"العناوين والأوصاف والوسوم (CSV)" if n == "metadata.csv" else "جدول المشاهدات لتعبئته بعد النشر"}</button>' for n in extra)
    q = [r for r in man["metadata"] if r["qc_status"] != "ready"]
    qhtml = ""
    if q:
        items = "".join(f"<li>{html.escape(r['id'])}: {html.escape(r['reasons'])}</li>" for r in q)
        qhtml = f'<div class="box"><b class="bad">معزولة ({len(q)})</b><span class="mute"> لم تجتز فحصًا إلزاميًا، فلا تُعرض للتنزيل.</span><ul>{items}</ul></div>'
    tid = "portfolio" if ready and all(r.get("theme") == "portfolio" for r in ready) else rep.get("theme", "")
    theme = THEME_AR.get(tid, "")
    head = (f'<div class="dayhead"><h2>دفعة <bdi>{day}</bdi></h2><span class="mute">{len(ready)} مقطعًا جاهزًا'
            f'{" · اتجاه اليوم: " + theme if theme else ""} · زمن الإنتاج {round(rep.get("wall_s", 0) / 60, 1)} دقيقة</span></div>')
    nz = sum(1 for z in rep.get("zips", []) if z["file"] in urls)
    body = (f'<section class="day" id="d{day}" data-day="{day}">{head}<details class="box"><summary><b>تنزيل الدفعة كاملة</b> '
            f'<span class="mute">({nz} ملفات ZIP + الجداول)</span></summary><p class="mute">كل جزء ZIP يفتح وحده على الهاتف، وفيه جدول العناوين '
            f'والأوصاف والوسوم بالعربية والإنجليزية.</p><div>{zips}{files}</div></details>'
            f'{qhtml}<div class="grid">{"".join(card(r, day, urls) for r in ready)}</div></section>')
    kinds = [r.get("direction") or r.get("template", "") for r in ready]
    return body, kinds, len(ready)


def build(site: Path, urls: dict, days: list[str], link: str = "") -> Path:
    """link: optional "label|url" shown under the header (e.g. the archive page of earlier batches)."""
    days = sorted(days, reverse=True)
    sections, kinds, total = [], [], 0
    for d in days:
        b, k, n = day_section(d, site, urls)
        sections.append(b)
        kinds += k
        total += n
    order = sorted(set(kinds), key=lambda k: -kinds.count(k))
    chips = ('<button class="chip" data-k="day" data-v="all" aria-pressed="true">كل الأيام</button>'
             + "".join(f'<button class="chip" data-k="day" data-v="{d}" aria-pressed="false"><bdi>{d[5:]}</bdi></button>' for d in days))
    kchips = ('<button class="chip" data-k="kind" data-v="all" aria-pressed="true">كل الأنواع</button>'
              + "".join(f'<button class="chip" data-k="kind" data-v="{k}" aria-pressed="false">{KIND_AR.get(k, k)}</button>' for k in order))
    page = (f'<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>غازي كيدز — التحميلات</title><style>{CSS}</style></head><body>'
            f'<header class="top"><h1>غازي كيدز: {total} مقطعًا جاهزًا في {len(days)} دفعات</h1>'
            f'<p>رسوم مكعبات ثلاثية الأبعاد أصلية بلا كلام ولا نص على الشاشة، للأطفال 4–9 سنوات. لم يُرفع أي مقطع؛ النشر قرارك أنت. '
            f'{NATIVE_NOTE}</p>'
            + (f'<p><a style="color:#fff;font-weight:700" href="{html.escape(link.split("|", 1)[1])}" target="_blank" rel="noopener">'
               f'{html.escape(link.split("|", 1)[0])}</a></p>' if "|" in link else "")
            + '</header>'
            f'<div class="sticky"><nav class="bar" aria-label="الأيام">{chips}</nav><nav class="bar" aria-label="الأنواع">{kchips}</nav></div><main>'
            + "".join(sections)
            + '<section class="box"><h2>ملاحظات</h2><ul class="mute">'
              '<li>عند الرفع اختر «مصنوع للأطفال»، وأفصح أن المحتوى مصنوع بالحاسوب إن طلبت المنصة ذلك.</li>'
              '<li>بعد النشر املأ «جدول المشاهدات» أو صدّر تقرير YouTube Studio وأرسله؛ تتعلم الدفعات التالية منه. قبل ذلك كل فكرة فرضية.</li>'
              '<li>الشخصيات والعوالم والموسيقى أصلية ومولدة بالكود؛ لا أسماء ألعاب أو شخصيات مملوكة للغير.</li></ul></section>'
            + JS + "</main></body></html>")
    out = site / "index.html"
    out.write_text(page, encoding="utf-8")
    return out


if __name__ == "__main__":
    print(build(Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text()) if len(sys.argv) > 2 else {}, sys.argv[3].split(","),
                sys.argv[4] if len(sys.argv) > 4 else ""))
