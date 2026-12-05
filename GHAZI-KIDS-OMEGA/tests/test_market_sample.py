"""Phase III market sample: refuses to invent data without a key; with a (fake) API it writes CSV/JSON with the
fields the spec asks for and labels views/age as a historical average."""
import csv


class _R:
    def __init__(self, d):
        self.d, self.status_code = d, 200

    def json(self):
        return self.d

    def raise_for_status(self):
        pass


class FakeAPI:
    def get(self, url, params, timeout):
        path = url.rsplit("/", 1)[1]
        if path == "search":
            return _R({"items": [{"id": {"videoId": f"v{params['q'][:3]}{i}"}} for i in range(3)]})
        if path == "videos" and params["part"] == "statistics":
            return _R({"items": [{"statistics": {"viewCount": str(100 * (i + 1))}} for i in range(6)]})
        if path == "videos":
            return _R({"items": [{"id": i, "snippet": {"channelId": "UC1", "title": "t", "publishedAt": "2026-11-01T00:00:00Z"},
                                  "contentDetails": {"duration": "PT45S"}, "statistics": {"viewCount": "3400"},
                                  "status": {"madeForKids": True}} for i in params["id"].split(",")]})
        if path == "channels":
            return _R({"items": [{"id": "UC1", "snippet": {"title": "c"}, "statistics": {"subscriberCount": "1000"},
                                  "contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]})
        if path == "playlistItems":
            return _R({"items": [{"contentDetails": {"videoId": f"u{i}"}} for i in range(6)]})
        raise AssertionError(path)


def test_no_key_collects_nothing(monkeypatch):
    from engines.research import youtube_scan as ys
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    monkeypatch.delenv("GK_YT_KEY_VIA_PROXY", raising=False)
    r = ys.segment_scan(session=FakeAPI())
    assert r["ok"] is False and r["videos"] == 0


def test_sample_fields_and_labels(monkeypatch, tmp_path):
    from engines.research import youtube_scan as ys
    monkeypatch.setenv("YOUTUBE_API_KEY", "dummy")
    monkeypatch.setattr(ys, "DATA", tmp_path)
    r = ys.segment_scan(session=FakeAPI())
    assert r["ok"] and r["videos"] > 0 and set(r["by_segment"]) == set(ys.SEGMENTS)
    rows = list(csv.DictReader(open(r["file"], encoding="utf-8")))
    assert list(rows[0]) == ys.CSV_FIELDS
    assert rows[0]["duration_s"] == "45" and rows[0]["vs_channel_median"] == str(round(3400 / 350, 2))
    assert "historical average" in r["caveat"]
