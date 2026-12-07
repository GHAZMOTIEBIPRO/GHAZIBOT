"""Phase V: story engine, gates and packaging of the blocky Shorts factory (no rendering here)."""
import json
import zipfile

import pytest

from engines.blocky import factory
from engines.blocky.stories import CAST, FEM, MIX, TEMPLATES, V2, V, generate, plan_counts


def test_every_template_makes_a_15_to_45_second_story_with_all_parts():
    for name in TEMPLATES:
        sp = generate("2026-12-06", 1, set(), only=[name])[0]
        assert 15.0 <= sp["duration"] <= 45.0, name
        assert sp["title"] and sp["description"] and sp["tags"], name
        assert sp["shots"] and sp["shots"][0]["t0"] == 0, name
        assert all(c in CAST for c in sp["cast"]), name
        assert sp["music"]["bpm"] in (100, 104, 108, 112)


def test_batch_mix_follows_the_category_plan_and_never_repeats_a_signature():
    specs = generate("2026-12-07", 20, set())
    assert len(specs) == 20
    assert len({s["signature"] for s in specs}) == 20
    assert len({s["id"] for s in specs}) == 20
    cats = {}
    for s in specs:
        cats[s["category"]] = cats.get(s["category"], 0) + 1
    assert cats == {k: v for k, v in plan_counts(20).items() if v}
    assert sum(plan_counts(30).values()) == 30 and plan_counts(30) == MIX
    again = generate("2026-12-07", 5, {s["signature"] for s in specs}, start_index=21)
    assert not ({s["signature"] for s in again} & {s["signature"] for s in specs})


def test_arabic_verbs_agree_with_girl_characters():
    assert V("lulu", "يساعد") == "تساعد" and V("boko", "يساعد") == "يساعد"
    assert V2("lulu", "nana", "يبنيان") == "تبنيان" and V2("lulu", "tik", "يبنيان") == "يبنيان"
    for s in generate("2026-12-08", 30, set()):
        for g in FEM:
            name = CAST[g]["name"]
            assert f"{name} يساعد" not in s["title"] + s["description"]


def test_titles_never_name_a_game_brand():
    for s in generate("2026-12-09", 30, set()):
        text = " ".join([s["title"], s["description"], *s["tags"]]).lower()
        for brand in ("roblox", "minecraft", "روبلوكس", "ماينكرافت"):
            assert brand not in text


def test_safety_and_rights_gates_block_third_party_names():
    sp = generate("2026-12-06", 1, set(), only=["gift"])[0]
    assert factory.safety(sp)["verdict"] == "PASS"
    assert factory.rights(sp)["verdict"] == "PASS"
    bad = {**sp, "title": "Roblox adventure"}
    assert factory.safety(bad)["verdict"] == "BLOCK"
    assert factory.rights(bad)["verdict"] == "BLOCK"
    assert factory.safety({**sp, "voice": True})["verdict"] == "BLOCK"


def test_duplicate_gate_uses_signature_and_frames():
    sp = generate("2026-12-06", 1, set(), only=["ball"])[0]
    h = ["0f0f0f0f0f0f0f0f"] * 8
    hist = {"signatures": [], "videos": {"old": {"signature": "x", "hashes": h}}}
    assert factory.duplicates(sp, h, hist)["duplicate"] is True
    far = ["f0f0f0f0f0f0f0f0"] * 8
    assert factory.duplicates(sp, far, hist)["duplicate"] is False
    hist["videos"]["old2"] = {"signature": sp["signature"], "hashes": far}
    assert factory.duplicates(sp, ["ffffffffffffffff"] * 8, hist)["same_signature"] is True


def test_resume_redoes_a_stage_whose_file_is_missing_or_changed(tmp_path):
    sp = generate("2026-12-06", 1, set(), only=["hat"])[0]
    job = factory.Job(sp, tmp_path)
    calls = []
    out = job.dir / "x.txt"
    inp = job.dir / "in.txt"
    inp.write_text("a")

    def make():
        calls.append(1)
        out.write_text("made")
    job.run("S", out, make, (inp,))
    job.run("S", out, make, (inp,))
    assert len(calls) == 1
    out.unlink()  # file gone: the state table alone is not trusted
    job.run("S", out, make, (inp,))
    assert len(calls) == 2
    out.write_text("tampered")
    job.run("S", out, make, (inp,))
    assert len(calls) == 3
    inp.write_text("b")  # input changed (e.g. new engine code)
    job.run("S", out, make, (inp,))
    assert len(calls) == 4


def test_zip_parts_stay_under_the_limit_and_each_opens_alone(tmp_path):
    (tmp_path / "ready").mkdir()
    for f in ("metadata.csv", "upload_guide_ar.md", "manifest.json"):
        (tmp_path / f).write_text("x")
    files = []
    for i in range(5):
        fn = f"v{i}.mp4"
        (tmp_path / "ready" / fn).write_bytes(b"\0" * 400_000)
        files.append(fn)
    parts = factory.make_zips("2026-12-06", tmp_path, files, part_mb=1.0)
    assert len(parts) == 3
    assert sum(len(p["videos"]) for p in parts) == 5
    for p in parts:
        z = tmp_path / p["file"]
        assert z.stat().st_size < 1.0e6
        names = zipfile.ZipFile(z).namelist()
        assert "metadata.csv" in names and "upload_guide_ar.md" in names


def test_batch_stops_on_control_and_never_uploads(monkeypatch, tmp_path):
    monkeypatch.setattr(factory, "stop_requested", lambda: "STOPPED")
    monkeypatch.setattr(factory, "HISTORY", tmp_path / "h.json")
    monkeypatch.setattr(factory, "discover", lambda day, h: {"trend_data": "not measured", "ideas": []})
    r = factory.run_batch("2026-12-06", n=2, workers=1, out_root=tmp_path)
    assert r["produced"] == 0 and r["halted_by"] == "STOPPED"


def test_upload_command_is_disabled_by_default(monkeypatch, capsys):
    import studio
    monkeypatch.delenv("GK_ENABLE_UPLOAD", raising=False)
    assert studio.main(["upload", "bk-20261206-01"]) == 2
    assert "manual_only" in capsys.readouterr().out


def test_factory_config_targets():
    c = factory.cfg()
    assert 25 <= c["daily_target"] <= c["daily_max"] == 30
    assert c["min_s"] == 15 and c["max_s"] == 45
    assert json.dumps(c)


def test_quest_composer_covers_every_part_and_stays_in_bounds():
    import random

    from engines.blocky.quests import ENDINGS, OBSTACLES, OPENINGS, WORLDS, compose
    from engines.blocky.stories import Story
    for i, ob in enumerate(OBSTACLES):
        for j, op in enumerate(OPENINGS):
            s = Story(f"q{i}{j}", i * 10 + j, "quest", "adventure", random.Random(i))
            sp = compose(s, random.Random(j), {"obstacle": ob, "opening": op, "ending": list(ENDINGS)[(i + j) % len(ENDINGS)],
                                               "world": WORLDS[(i + j) % len(WORLDS)]})
            assert 15.0 <= sp["duration"] <= 45.0, (ob, op)
            assert sp["shots"][0]["t0"] == 0 and sp["title"] and sp["description"].endswith(".")
            assert all(c in CAST for c in sp["cast"])
            if sp["world"]["biome"] == "moon":
                assert sp["world"]["time"] == "night"


def test_daily_batches_mix_composed_quests_with_templates():
    specs = generate("2026-12-10", 25, set())
    quests = [s for s in specs if s["template"] == "quest"]
    assert 5 <= len(quests) <= 22
    assert len({s["signature"] for s in specs}) == 25


@pytest.mark.parametrize("name", ["race", "train"])
def test_riders_sit_and_wagons_follow(name):
    sp = generate("2026-12-06", 1, set(), only=[name])[0]
    seated = [a for a in sp["actors"].values() if a.get("seat")]
    assert seated, name
