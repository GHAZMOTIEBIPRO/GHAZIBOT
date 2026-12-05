"""Copy reviewed third-party skill folders into .claude/skills/ and write skills.lock.json.

python scripts/install_vendor_skills.py <vendor_dir> [--apply]
Copy only: no install scripts are run, hooks/settings/MCP files are never copied, nothing is enabled
for model auto-invocation that was not reviewed. Each entry records repo, commit, licence and smoke test.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / ".claude" / "skills"
# repo folder -> (licence verified from the repo, [skill paths], reason)
SELECTION = {
    "heygen-com__hyperframes": ("Apache-2.0", ["skills/hyperframes", "skills/hyperframes-cli"],
                                "primary render engine (benchmarked)"),
    "remotion-dev__skills": ("skills repo: no LICENSE file; Remotion itself: Free License <=3 employees, else Company License",
                             ["skills/remotion-license", "skills/remotion-best-practices"], "reference only, engine not adopted"),
    "aminghaseminia__blender-animation-skill": ("MIT", ["skills/blender-animation"], "reference; Cycles CPU benchmark only"),
    "nikhilbhansali__youtube-data-skills": ("MIT", ["skills/youtube-topic-researcher", "skills/youtube-trending-scanner",
                                                    "skills/youtube-competitor-analyzer"], "read-only research (official Data API)"),
    "n8n-io__skills": ("Apache-2.0", ["skills/using-n8n-skills-official"], "text only; n8n not deployed, repo hooks not copied"),
}
FORBIDDEN = re.compile(r"(^|/)(hooks?|\.mcp\.json|settings(\.local)?\.json|\.claude|\.codex)(/|$)")


def _commit(repo: Path) -> str:
    r = subprocess.run(["git", "-C", str(repo), "log", "-1", "--format=%H %cs"], capture_output=True, text=True)
    return r.stdout.strip()


def _smoke(path: Path) -> dict:
    md = (path / "SKILL.md").read_text(encoding="utf-8", errors="replace")
    fm = re.match(r"---\n(.*?)\n---", md, re.S)
    name = re.search(r"^name:\s*(.+)$", fm.group(1), re.M).group(1).strip() if fm else None
    files = [p for p in path.rglob("*") if p.is_file()]
    scripts = [str(p.relative_to(path)) for p in files if p.suffix in {".sh", ".py", ".js", ".mjs", ".ts"}]
    risky = [s for s in scripts if re.search(r"curl|wget|rm -rf|sudo", (path / s).read_text(errors="replace"))]
    return {"frontmatter_ok": bool(fm and name), "name": name, "files": len(files), "scripts": scripts[:20],
            "scripts_with_network_or_rm": risky}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("vendor")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    vendor = Path(a.vendor)
    lock = {"generated": "by scripts/install_vendor_skills.py", "policy": "copy-only; no hooks/MCP/settings; pinned commits",
            "skills": []}
    for repo, (lic, paths, why) in SELECTION.items():
        commit = _commit(vendor / repo)
        for rel in paths:
            src = vendor / repo / rel
            smoke = _smoke(src)
            dst = DEST / src.name
            if a.apply:
                if dst.exists():
                    shutil.rmtree(dst)
                shutil.copytree(src, dst, ignore=lambda d, names: [n for n in names if FORBIDDEN.search(n)])
            lock["skills"].append({"skill": smoke["name"], "dir": f".claude/skills/{src.name}",
                                   "source": f"https://github.com/{repo.replace('__', '/')}", "path": rel,
                                   "commit": commit, "licence": lic, "purpose": why, "smoke": smoke})
    out = ROOT / "skills.lock.json"
    if a.apply:
        out.write_text(json.dumps(lock, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    json.dump([(s["skill"], s["smoke"]["frontmatter_ok"], len(s["smoke"]["scripts_with_network_or_rm"])) for s in lock["skills"]],
              sys.stdout)


if __name__ == "__main__":
    main()
