"""Phase VI: creative directions, story-following score, calm pacing, bilingual metadata and learning from real views."""
import random

import numpy as np
import pytest

from engines.blocky import factory, learn
from engines.blocky.directions import DIRECTIONS, THEMES, WORLDS, make, theme_for
from engines.blocky.score import ALL_SFX, compose_score, sfx2, story_map
from engines.blocky.stories import CAST, Story, generate
from engines.common import SAMPLE_RATE


@pytest.mark.parametrize("name", list(DIRECTIONS))
@pytest.mark.parametrize("world", ["meadow", "reef", "sky", "moon"])
def test_every_direction_builds_a_complete_wordless_story(name, world):
    for seed in range(3):
        s = Story(f"t-{name}", seed, name, DIRECTIONS[name][1], random.Random(seed))
        sp = make(name, s, random.Random(seed + 1), {"world": world})
        assert 15.0 <= sp["duration"] <= 45.0
        assert sp["title"] and sp["title_en"] and sp["description"] and sp["description_en"] and sp["tags_en"]
        assert sp["direction"] == name and sp["score"] is True
        assert all(c in CAST for c in sp["cast"])
        assert not sp.get("titleCard")  # no on-screen text: understood without reading
        assert factory.safety(sp)["verdict"] in ("PASS", "HUMAN_REVIEW")  # pacing is enforced in the batch (calm_shots)
        assert factory.rights(sp)["verdict"] == "PASS"
        for k in sp["tracks"].values():  # keys in time order, or the renderer would jump
            assert [x["t"] for x in k] == sorted(x["t"] for x in k)


def test_batches_mix_directions_by_theme_and_stay_calm():
    specs = generate("2026-12-08", 26, set(), directions_share=0.5)
    assert len(specs) == 26 and len({s["signature"] for s in specs}) == 26
    assert sum(1 for s in specs if s.get("direction") in DIRECTIONS) == 13
    for s in specs:
        assert factory.pacing(s)["calm"], s["id"]
        assert factory.safety(s)["verdict"] == "PASS" and s["title_en"]
    days = {theme_for(f"2026-12-{d:02d}")["id"] for d in range(8, 14)}
    assert days == {t["id"] for t in THEMES}  # six days, six different creative directions


def test_score_lands_a_downbeat_on_the_climax_and_stays_gentle():
    s = Story("t", 1, "chain", "build", random.Random(1))
    sp = make("chain", s, random.Random(2), {"world": "meadow"})
    sm = story_map(sp)
    assert sp["duration"] * 0.35 < sm["climax"] < sp["duration"]
    y = compose_score(sp)
    assert len(y) == int(sp["duration"] * SAMPLE_RATE) and np.isfinite(y).all()
    for k in ALL_SFX:
        x = sfx2(k)
        assert len(x) > 0 and np.abs(x).max() < 1.0, k


def test_pacing_gate_flags_rapid_cutting():
    s = Story("t", 1, "guess", "comedy", random.Random(1))
    sp = make("guess", s, random.Random(2), {})
    sp["shots"] = [{"t0": i * 0.5, "t1": i * 0.5 + 0.5} for i in range(30)]
    assert factory.safety(sp)["verdict"] == "HUMAN_REVIEW"
    assert factory.safety(sp)["format_flags"]["overstimulating_pace"]


def test_views_import_matches_ids_and_titles_and_steers_generation(tmp_path, monkeypatch):
    monkeypatch.setattr(learn, "PERF", tmp_path / "perf.json")
    hist = {"videos": {"a1": {"signature": "chain|boko,tik|meadow|day|x", "category": "build"},
                       "a2": {"signature": "chase|lulu,miso|reef|day|y", "category": "comedy"}}}
    (tmp_path / "h.json").write_text(__import__("json").dumps(hist))
    monkeypatch.setattr(learn, "HISTORY", tmp_path / "h.json")
    ex = tmp_path / "exports" / "2026-12-08"
    ex.mkdir(parents=True)
    (ex / "manifest.json").write_text(__import__("json").dumps({"metadata": [{"id": "a2", "title": "القبعة الهاربة", "title_en": "The Runaway Hat"}]}))
    csvp = tmp_path / "studio.csv"
    csvp.write_text("Video title,Views,Average percentage viewed (%)\nThe Runaway Hat,5000,92\nunknown video,10,5\n", encoding="utf-8")
    (tmp_path / "t.csv").write_text("id,title,views,avg_view_pct\na1,x,40,30\n", encoding="utf-8")
    r1 = learn.import_csv(csvp, exports=tmp_path / "exports")
    r2 = learn.import_csv(tmp_path / "t.csv", exports=tmp_path / "exports")
    assert r1["matched"] == 1 and r1["unmatched"] == ["unknown video"] and r2["matched"] == 1
    w = learn.weights("direction", list(DIRECTIONS))
    assert w["chase"] > 1.0 > w["chain"] and w["grow"] == 1.0  # untested ideas stay neutral
    assert 0.5 <= min(w.values()) and max(w.values()) <= 2.0
    assert "Videos with real data: 2" in learn.report()


def test_new_worlds_are_offered():
    assert {"reef", "sky", "toytown", "jungle"} <= set(WORLDS)
