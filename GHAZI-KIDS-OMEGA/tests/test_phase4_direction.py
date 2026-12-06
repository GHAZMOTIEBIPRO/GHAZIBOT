"""Phase IV: creative director rules, coupled train, world scene markup, publish policy, owner decision import."""
import copy
import json

import pytest

from engines.common import DATA, load_json
from engines.direction.director import COUPLE, LOCO, WAGON, camera_keys, plan, train_spans
from engines.publishing.policy import auto_publish_allowed

V2 = ["gk-008-little-red-train-v2", "gk-004-silent-rain-cloud-v2", "gk-005-tota-little-bird-v2", "gk-007-how-carrots-grow-v2"]


@pytest.mark.parametrize("vid", V2)
def test_prototype_scripts_pass_the_director(vid):
    p = plan(load_json(DATA / "scripts" / f"{vid}.json"))
    assert not [i for i in p["issues"] if i["severity"] == "error"], p["issues"]


def test_director_refuses_the_phase3_defects():
    s = load_json(DATA / "scripts" / "gk-008-little-red-train-v2.json")
    bad = copy.deepcopy(s)
    for sc in bad["scenes"]:
        sc["set"], sc["time"], sc["shot"] = "station", "morning", {"type": "medium"}
    bad["scenes"][1]["hero"]["y"] = 790                       # train floating above the heads
    bad["scenes"][2]["actors"]["nuri"] = {"x": 76}            # standing in front of wagon 1 while it is counted
    rules = {i["rule"] for i in plan(bad)["issues"] if i["severity"] == "error"}
    assert {"background_variety", "shot_variety", "hero_grounded", "count_visibility"} <= rules
    nostory = copy.deepcopy(s)
    for sc in nostory["scenes"]:
        sc["beat"] = "event"
    assert any(i["rule"] == "story_arc" for i in plan(nostory)["issues"])


def test_train_is_one_coupled_row_behind_the_engine():
    for d in (1, -1):
        sp = train_spans(900, d, 3)
        assert len(sp) == 4 and sp[0][1 if d > 0 else 0] == 900          # engine leads at the front
        assert sp[0][1] - sp[0][0] == LOCO and all(b - a == WAGON for a, b in sp[1:])
        for (a1, b1), (a2, b2) in zip(sp, sp[1:]):                       # each wagon overlaps the car ahead (coupler)
            gap = (a1 - b2) if d > 0 else (a2 - b1)
            assert gap == -COUPLE


def test_count_camera_visits_each_wagon():
    s = load_json(DATA / "scripts" / "gk-008-little-red-train-v2.json")["scenes"][2]
    t, lines = 10.0, []
    for i, ln in enumerate(s["lines"]):
        lines.append({**ln, "_start": t + i * 2, "_end": t + i * 2 + 1})
    sc = {"t0": 9.5, "t1": 20.0, "lines": lines, "world": s}
    keys = camera_keys(sc)
    centres = [(a + b) / 2 for a, b in train_spans(900, 1, 3)[1:]]
    for c in centres:
        assert any(abs(k["cx"] - c) < 1 for k in keys)


def test_world_scene_markup_has_layers_and_grounded_train():
    from engines.rendering.world_scene import scene_markup
    s = load_json(DATA / "scripts" / "gk-008-little-red-train-v2.json")["scenes"][1]
    ln = {**s["lines"][0], "_start": 1.0, "_end": 3.0, "mouths": []}
    js = []
    html = scene_markup("s1", {"t0": 0.0, "t1": 6.0, "lines": [ln], "world": s}, 6.0, js)
    for layer in ("s1-Lfar", "s1-Lmid", "s1-Lground", "s1-Lfg"):
        assert f'id="{layer}"' in html
    assert html.count('class="car"') == 4                    # engine + 3 wagons, one group
    assert 's1-hero' in html and any("s1-hero" in j and "x:" in j for j in js)


def test_auto_publish_is_off_until_every_precondition_and_owner_signature():
    ok, why = auto_publish_allowed()
    assert not ok and "auto_publish is false" in why
    p = load_json(DATA.parent / "configs" / "publish_policy.json")
    p["state"], p["auto_publish"] = "AUTO_PUBLISH", True
    p["auto_publish_preconditions"].update(private_upload_test_passed=True, creative_rubric_calibrated_with_owner=True,
                                           channel_id_verified=True, made_for_kids_verified_after_upload=True,
                                           owner_reviewed_sample_count=5)
    ok, why = auto_publish_allowed(p)
    assert not ok and why == ["owner has not signed the policy"]
    p["auto_publish_preconditions"]["owner_signed_policy"] = "2026-12-06 owner"
    assert auto_publish_allowed(p) == (True, [])


def test_owner_decision_import_refuses_a_different_file(tmp_path, monkeypatch):
    import scripts.import_owner_decisions as imp
    vid = "gk-test-import"
    d = tmp_path / vid
    d.mkdir()
    (d / f"{vid}.mp4").write_bytes(b"render-2")
    monkeypatch.setattr(imp, "OUTPUTS", tmp_path)
    from engines.common import sha256_file
    good = {"video_id": vid, "sha256": sha256_file(d / f"{vid}.mp4"), "decision": "needs_changes", "reasons": ["الإيقاع سريع"]}
    old = {**good, "sha256": "0" * 64, "decision": "approve_private"}
    f = tmp_path / "x.jsonl"
    f.write_text("\n".join(json.dumps({"id": i, "data": r}) for i, r in enumerate([good, old])), encoding="utf-8")
    acts = imp.plan(imp._rows(f))
    assert acts[0]["action"] == "write owner_feedback.json"
    assert acts[1]["action"].startswith("skip: decision was for a different file")
    imp.apply(acts)
    assert load_json(d / "owner_feedback.json")["reasons"] == ["الإيقاع سريع"]


def test_sampler_rows_label_shorts_as_unconfirmed():
    from engines.research import youtube_scan as ys
    assert {"vehicles", "adventures"} <= set(ys.SEGMENTS) and set(ys.ORDERS) == {"viewCount", "date", "relevance"}
    assert "unconfirmed" in ys.SHORT_LABEL and {"query", "short_status", "expires_at"} <= set(ys.CSV_FIELDS)


def test_produce_redoes_render_when_the_mp4_is_missing(tmp_path, monkeypatch):
    """A stage table saying "done" is not proof: with no MP4 (restored backup), RENDER onward must run again."""
    from engines import pipeline
    calls = []
    monkeypatch.setattr(pipeline, "OUTPUTS", tmp_path)
    monkeypatch.setattr(pipeline, "ensure_running", lambda: None)
    monkeypatch.setattr(pipeline, "_stage_done", lambda con, vid, stage: True)
    monkeypatch.setattr(pipeline, "_record", lambda *a, **k: None)
    monkeypatch.setattr(pipeline, "FUNCS", {s: (lambda ctx, s=s: calls.append(s)) for s in pipeline.STAGES})
    sp = tmp_path / "x.json"
    sp.write_text(json.dumps({"id": "x"}), encoding="utf-8")
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "storyboard.json").write_text("{}", encoding="utf-8")
    pipeline.produce(sp)
    assert calls == pipeline.STAGES[pipeline.STAGES.index("RENDER"):]
    calls.clear()
    (tmp_path / "x" / "x.mp4").write_bytes(b"0")
    pipeline.produce(sp)
    assert calls == []
