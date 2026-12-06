"""Build the phone page for one Phase V batch: preview, per-video download, whole-day ZIP parts.

python scripts/build_batch_page.py 2026-12-06 <site_dir>
Writes <site_dir>/batch-<day>.html and copies files under <site_dir>/b/<day>/. Links are relative to the
published page, so they only work once the page is published; nothing here claims a public URL.
Quarantined videos are listed with their reasons but never offered as ready downloads.
"""
from __future__ import annotations

import html
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engines.common import ROOT, load_json  # noqa: E402

CAT_AR = {"adventure": "مغامرة", "race": "سباق ومركبات", "build": "بناء وألغاز", "comedy": "كوميديا صامتة", "animals": "حيوانات",
          "robots": "روبوتات"}

PAGE = """<!DOCTYPE html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>دفعة {day}</title>
<style>
:root{{color-scheme:light dark;--bg:light-dark(#fff,#10181f);--ink:light-dark(#1d2433,#eef3f6);--mute:light-dark(#5b6475,#9fb0bd);
--teal:#14a89b;--line:light-dark(#e4e8ee,#273340);--card:light-dark(#fff,#151f28);--ok:#1f9d55;--bad:#d64545}}
*{{box-sizing:border-box;min-width:0}}body{{margin:0;background:var(--bg);color:var(--ink);font:17px/1.6 "Noto Naskh Arabic",Tahoma,sans-serif}}
h1,h2,h3{{font-family:"Noto Kufi Arabic",sans-serif;margin:0;line-height:1.3}}
.top{{background:var(--teal);color:#fff;padding:20px max(5vw,16px)}}.top p{{margin:6px 0 0;opacity:.93}}
main{{max-width:820px;margin:0 auto;padding:16px max(4vw,12px) 70px}}
.box{{border:1px solid var(--line);border-radius:18px;padding:14px;margin:0 0 18px;background:var(--card)}}
.zips a,.dl,button.dl{{border:0;cursor:pointer;display:inline-flex;align-items:center;min-height:44px;padding:8px 16px;margin:4px 0 4px 8px;border-radius:999px;
background:var(--teal);color:#fff;text-decoration:none;font:600 15px "Noto Kufi Arabic",sans-serif}}
.grid{{display:grid;gap:14px;grid-template-columns:repeat(auto-fill,minmax(150px,1fr))}}
.v{{border:1px solid var(--line);border-radius:16px;overflow:hidden;background:var(--card)}}
.v video{{width:100%;aspect-ratio:9/16;display:block;background:#000}}.v div{{padding:10px}}
.mute{{color:var(--mute);font-size:14px}}.tag{{display:inline-block;font-size:13px;padding:1px 9px;border-radius:999px;border:1px solid var(--line);margin:2px 0 2px 4px}}
.ok{{color:var(--ok)}}.bad{{color:var(--bad)}}details{{margin-top:6px}}textarea{{width:100%;font:14px/1.5 inherit;border-radius:10px;border:1px solid var(--line);
background:transparent;color:inherit;padding:8px}}
</style></head><body>
<header class="top"><h1>دفعة <bdi>{day}</bdi>: {ready} مقطعًا جاهزًا للمراجعة</h1>
<p>رسوم مكعبات ثلاثية الأبعاد أصلية وصامتة للأطفال (6–9 سنوات). لم يُرفع أي مقطع؛ النشر قرارك أنت.</p></header>
<main>
{days}
<section class="box"><h2>تنزيل اليوم كاملًا</h2>
<p class="mute">كل جزء ملف ZIP مستقل يفتح وحده على الهاتف، وفيه metadata.csv (العناوين والأوصاف والوسوم) ودليل الرفع README_AR.md.</p>
<div class="zips">{zips}<button class="dl" data-src="b/{day}/metadata.csv" data-name="GhaziKids_{day}_metadata.csv">جدول العناوين والأوصاف والوسوم (CSV)</button></div>
<p class="mute">زمن الإنتاج المقاس: {wall} دقيقة لـ {produced} مقطعًا على {cpus} أنوية معالج، بدون بطاقة رسوميات وبدون أي خدمة مدفوعة.</p></section>
<section><h2 style="margin:0 0 10px">المقاطع الجاهزة</h2><div class="grid">{cards}</div></section>
{quarantine}
<section class="box"><h2>ملاحظات صادقة</h2><ul class="mute">
<li>الأفكار فرضيات: لا يوجد مفتاح YouTube API، فلم تُقس أي ترندات ولا نعرف احتفاظ المنافسين أو أرباحهم.</li>
<li>الشخصيات والعوالم والموسيقى أصلية ومولدة بالكود؛ لا أسماء ألعاب أو شخصيات مملوكة للغير.</li>
<li>عند الرفع اختر «مصنوع للأطفال»، وأفصح عن أن المحتوى مصنوع بالحاسوب إن طلبت المنصة ذلك.</li>
</ul></section>
{script}
</main></body></html>
"""

JS = """<script>
// Files are saved through the artifact's downloads capability (plain links cannot download inside the viewer).
let dl = null;
(async () => { try { dl = await claude.use("downloads"); } catch (e) { dl = null; }
  if (!dl) document.querySelectorAll("[data-src]").forEach(b => { b.title = "افتح الصفحة في المتصفح لتنزيل الملفات"; }); })();
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-src]"); if (!b) return; e.preventDefault();
  const label = b.dataset.label || b.textContent; b.dataset.label = label;
  if (!dl) { b.textContent = "التنزيل غير متاح هنا؛ افتح الصفحة في المتصفح"; return; }
  b.textContent = "جارٍ التحضير…";
  try { const r = await fetch(b.dataset.src); if (!r.ok) throw { code: "fetch_" + r.status };
    await dl.save({ filename: b.dataset.name, data: await r.blob() }); b.textContent = "تم الحفظ ✓";
  } catch (err) { const c = err && err.code;
    b.textContent = c === "declined" ? label : c === "host_unavailable" ? "افتح الصفحة في المتصفح لحفظ الملف" : "تعذّر التنزيل (" + (c || "خطأ") + ")، أعد المحاولة"; }
});
</script>"""


def card(r: dict, day: str, urls: dict | None = None) -> str:
    f = r["file"]
    src = html.escape((urls or {}).get(f, f"b/{day}/{f}"))  # large days serve some videos as uploaded assets
    tags = "".join(f'<span class="tag">{html.escape(t)}</span>' for t in r["tags"].split("، ")[:5])
    return (f'<article class="v"><video controls preload="none" playsinline poster="b/{day}/{r["id"]}.jpg" src="{src}"></video>'
            f'<div><h3>{html.escape(r["title"])}</h3><p class="mute">{CAT_AR.get(r["category"], r["category"])} · {r["duration_s"]} ث · '
            f'<span class="ok">اجتاز كل الفحوص</span></p>{tags}'
            f'<details><summary>الوصف للنسخ</summary><textarea rows="5" readonly>{html.escape(r["description"])}</textarea></details>'
            f'<button class="dl" data-src="{src}" data-name="{f}">تنزيل الفيديو</button></div></article>')


def build(day: str, site: Path, urls: dict | None = None, days: list[str] | None = None) -> Path:
    urls = urls or {}
    src = ROOT / "exports" / day
    man, rep = load_json(src / "manifest.json"), load_json(src / "batch_report.json", {}) or {}
    dest = site / "b" / day
    dest.mkdir(parents=True, exist_ok=True)
    ready = [r for r in man["metadata"] if r["qc_status"] == "ready"]
    for r in ready:
        for ext in ("mp4", "jpg"):
            p = src / "ready" / f"{r['id']}.{ext}"
            if p.exists():
                shutil.copy2(p, dest / p.name)
    zips = []
    for z in rep.get("zips", []):
        if z["file"] not in urls:  # ZIPs are served as uploaded assets; without a URL the part is not offered
            continue
        zips.append(f'<button class="dl" data-src="{html.escape(urls[z["file"]])}" data-name="{z["file"]}">الجزء '
                    f'{z["file"].rsplit("part", 1)[1][:-4]} ({len(z["videos"])} مقاطع، {z["size_mb"]:.0f} م.ب)</button>')
    shutil.copy2(src / "metadata.csv", dest / "metadata.csv")
    q = [r for r in man["metadata"] if r["qc_status"] != "ready"]
    qhtml = ""
    if q:
        items = "".join(f"<li>{html.escape(r['id'])}: {html.escape(r['reasons'])}</li>" for r in q)
        qhtml = f'<section class="box"><h2 class="bad">معزولة ({len(q)})</h2><p class="mute">لم تجتز فحصًا إلزاميًا، فلا تُعرض للتنزيل.</p><ul>{items}</ul></section>'
    out = site / f"batch-{day}.html"
    others = [d for d in (days or []) if d != day]
    nav = ('<nav class="box" style="display:flex;gap:8px;flex-wrap:wrap;align-items:center"><b>أيام أخرى:</b>'
           + ''.join(f'<a class="dl" href="batch-{d}.html"><bdi>{d}</bdi></a>' for d in sorted(others, reverse=True))
           + '</nav>') if others else ''
    out.write_text(PAGE.format(days=nav, day=day, ready=len(ready), zips="".join(zips), cards="".join(card(r, day, urls) for r in ready),
                               quarantine=qhtml, wall=round(rep.get("wall_s", 0) / 60, 1), produced=rep.get("produced", len(ready)),
                               cpus=rep.get("cpus", 4), script=JS), encoding="utf-8")
    return out


if __name__ == "__main__":
    print(build(sys.argv[1], Path(sys.argv[2]), load_json(Path(sys.argv[3])) if len(sys.argv) > 3 else None,
                sys.argv[4].split(",") if len(sys.argv) > 4 else None))
