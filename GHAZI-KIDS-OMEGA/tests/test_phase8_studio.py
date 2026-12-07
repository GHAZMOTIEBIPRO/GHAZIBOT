"""Owner brief 2026-12-07: manual-only publishing, portfolio mix, freeze dance, 16 s minimum, verified ZIP delivery."""
import random
import zipfile
from collections import Counter

import numpy as np
import pytest

from engines.blocky import factory
from engines.blocky.directions import make
from engines.blocky.score import compose_score
from engines.blocky.stories import MIN_DURATION, Story, generate
from engines.common import SAMPLE_RATE


def test_publishing_is_manual_only():
    from engines.publishing.youtube import manual_only, upload_video
    assert manual_only()
    with pytest.raises(PermissionError):
        upload_video("any-id")  # no real API client is ever built


def test_portfolio_mix_is_scaled_and_calm():
    port = factory.cfg()["portfolio"]
    specs = generate("2026-12-09", 25, set(), portfolio=port)
    assert len(specs) == 25 and len({s["signature"] for s in specs}) == 25
    d = Counter(s.get("direction") for s in specs)
    assert d["freeze"] + d["copycat"] >= 5 and d["chain"] >= 4 and d["hideseek"] >= 3
    for s in specs:
        assert 16.0 <= s["duration"] <= 45.0 and s["title_en"] and s["theme"] == "portfolio"
        assert factory.pacing(s)["calm"], s["id"]
        assert factory.safety(s)["verdict"] == "PASS" and factory.rights(s)["verdict"] == "PASS"
    assert MIN_DURATION == 16.0


def test_freeze_dance_silences_the_music_in_the_rests():
    s = Story("t-f", 5, "freeze", "comedy", random.Random(5))
    sp = make("freeze", s, random.Random(6), {"world": "toytown"})
    rests = sp["music"]["rests"]
    assert len(rests) == 3 and sp["duration"] >= 16
    y = compose_score(sp)
    a, b = rests[1]
    mid = y[int((a + 0.3) * SAMPLE_RATE): int((b - 0.3) * SAMPLE_RATE)]
    before = y[int((a - 2.0) * SAMPLE_RATE): int((a - 0.2) * SAMPLE_RATE)]
    assert np.abs(before).max() > 0.01
    assert np.sqrt((mid ** 2).mean()) < 0.25 * np.sqrt((before ** 2).mean())  # only stingers/effects remain


def test_copycat_copier_varies():
    copiers = {make("copycat", Story("t", i, "copycat", "robots", random.Random(i)), random.Random(i + 1), {})["parts"]["buddy"]
               for i in range(12)}
    assert len(copiers) >= 2


def test_zip_verification_catches_a_bad_part(tmp_path):
    (tmp_path / "ready").mkdir()
    v = tmp_path / "ready" / "a.mp4"
    v.write_bytes(b"video-a")
    from engines.common import sha256_file
    parts = factory.make_zips("d", tmp_path, ["a.mp4"], 30)
    factory.verify_zips(tmp_path, parts, {"a.mp4": sha256_file(v)})
    assert parts[0]["verified"]
    with zipfile.ZipFile(tmp_path / parts[0]["file"], "a") as zf:
        zf.writestr("secret.txt", "x")
    with pytest.raises(RuntimeError):
        factory.verify_zips(tmp_path, parts, {"a.mp4": sha256_file(v)})
