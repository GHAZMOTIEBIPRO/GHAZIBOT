"""Phase VII: market study from public YouTube metadata -> bounded direction prior and upload titles."""
import datetime as dt
import json
import random

from engines.blocky.bilingual import upload_titles
from engines.blocky.directions import DIRECTIONS
from engines.research import trends


class FakeAPI:
    """Offline stand-in for the YouTube Data API; never touches the network."""

    def __init__(self):
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url.rsplit("/", 1)[-1], dict(params or {})))
        path, p = url.rsplit("/", 1)[-1], params or {}
        if path == "search":
            seed = abs(hash(p["q"] + p["order"])) % 1000
            return _R({"items": [{"id": {"videoId": f"v{seed}_{i}"}} for i in range(10)]})
        if path == "videos" and p.get("chart"):
            return _R({"items": [_video(f"c{p['regionCode']}{p['videoCategoryId']}_{i}", 20 + i) for i in range(3)]})
        if path == "videos":
            return _R({"items": [_video(i, 15 + int(i.rsplit("_", 1)[-1]) * 5) for i in p["id"].split(",")]})
        if path == "channels":
            return _R({"items": [{"id": c, "snippet": {"title": c}, "statistics": {"subscriberCount": "5000"}}
                                 for c in p["id"].split(",")]})
        raise AssertionError(path)


class _R:
    status_code = 200

    def __init__(self, d):
        self.d = d

    def json(self):
        return self.d

    def raise_for_status(self):
        pass


def _video(vid, dur):
    views = (abs(hash(vid)) % 900 + 100) * 1000
    return {"id": vid, "snippet": {"title": f"Fun story {vid} 🎉", "channelId": f"ch{vid[:3]}", "channelTitle": "x",
                                   "publishedAt": "2026-10-01T00:00:00Z", "tags": ["kids"], "categoryId": "1"},
            "statistics": {"viewCount": str(views), "likeCount": "10"}, "contentDetails": {"duration": f"PT{dur}S"},
            "status": {"madeForKids": True}}


def test_collect_analyse_and_prior_are_bounded(tmp_path, monkeypatch):
    monkeypatch.setenv("GK_YT_KEY_VIA_PROXY", "1")
    monkeypatch.setattr(trends, "DATA", tmp_path)
    monkeypatch.setattr(trends, "PRIOR", tmp_path / "market_prior.json")
    api = FakeAPI()
    r = trends.run(session=api)
    assert r["ok"] and r["videos"] > 0
    assert all(c[1].get("safeSearch") == "strict" for c in api.calls if c[0] == "search")
    d = json.loads(open(r["file"], encoding="utf-8").read())
    assert all(row["expires_at"] for row in d["rows"]) and "caveat" in d["analysis"]
    w = r["direction_prior"]
    assert set(w) <= set(DIRECTIONS) and all(0.75 <= x <= 1.5 for x in w.values())
    pw = trends.prior_weights(list(DIRECTIONS))
    assert all(0.75 <= x <= 1.5 for x in pw.values())
    later = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=31)
    assert set(trends.prior_weights(list(DIRECTIONS), now=later).values()) == {1.0}  # expired data is not used


def test_snapshot_measures_growth_since_the_study(tmp_path, monkeypatch):
    monkeypatch.setenv("GK_YT_KEY_VIA_PROXY", "1")
    monkeypatch.setattr(trends, "DATA", tmp_path)
    monkeypatch.setattr(trends, "PRIOR", tmp_path / "market_prior.json")
    trends.run(session=FakeAPI())
    r = trends.snapshot(session=FakeAPI())
    assert r["ok"] and r["snapshots"] == 2 and "median_views_per_hour" in r["velocity"]
    assert trends.snapshot(session=FakeAPI())["snapshots"] == 2  # one snapshot per hour at most


def test_no_key_collects_nothing(monkeypatch):
    monkeypatch.delenv("GK_YT_KEY_VIA_PROXY", raising=False)
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    assert trends.collect(session=FakeAPI())["ok"] is False


def test_upload_titles_are_descriptive_and_within_limit():
    from engines.blocky.directions import make
    from engines.blocky.stories import Story
    s = Story("t", 3, "course", "race", random.Random(3))
    sp = make("course", s, random.Random(4), {})
    ar, en = upload_titles(sp)
    assert sp["title"] in ar and "🏁" in en and len(ar) <= 100 and len(en) <= 100
    assert "viral" not in en.lower() and "trending" not in en.lower()
