"""Engine selection/fallback, SVG rig integrity and the vendored-skills lock."""
import json
from pathlib import Path

from engines import pipeline
from engines.character_design import BIBLE
from engines.character_design.svg import character_svg

ROOT = Path(__file__).resolve().parents[1]


def test_engine_config_and_override(monkeypatch):
    monkeypatch.delenv("GK_ENGINE", raising=False)
    assert pipeline._engine_choice()[0] == "hyperframes"
    monkeypatch.setenv("GK_ENGINE", "raster")
    assert pipeline._engine_choice()[0] == "raster"


def test_hyperframes_failure_falls_back_to_raster(monkeypatch, tmp_path):
    import engines.rendering.hyperframes as hf

    monkeypatch.setenv("GK_ENGINE", "hyperframes")
    monkeypatch.setattr(hf, "render", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no chrome")))
    monkeypatch.setattr(pipeline, "render", lambda tl, out, wav, preview_dir=None: {"frames": 1})
    ctx = {"script": {"id": "gk-test"}, "dir": tmp_path}
    assert pipeline._render_with_engine(ctx, {}, tmp_path / "x.mp4")["engine"] == "raster-pillow"


def test_svg_rig_has_animatable_parts():
    for name in BIBLE:
        svg = character_svg(name, "p")
        for part in ("p-rig", "p-armL", "p-armR", "p-eyes-open", "p-eyes-closed", "p-mouth-open", "p-sec"):
            assert f'id="{part}"' in svg, (name, part)


def test_skills_lock_pinned_and_no_hooks():
    lock = json.loads((ROOT / "skills.lock.json").read_text(encoding="utf-8"))
    assert lock["skills"]
    for s in lock["skills"]:
        assert len(s["commit"].split()[0]) == 40 and s["licence"] and s["smoke"]["frontmatter_ok"]
        d = ROOT / s["dir"]
        assert (d / "SKILL.md").exists()
        assert not [p for p in d.rglob("*") if p.name in {"hooks", "settings.json", ".mcp.json", "hooks.json"}]
