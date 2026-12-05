import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
# Tests use the fast local engines; the neural voice and HyperFrames have their own benchmarks.
os.environ.setdefault("GK_VOICE", "espeak")
os.environ.setdefault("GK_ENGINE", "raster")


@pytest.fixture()
def tmp_state(tmp_path, monkeypatch):
    """Isolated DB, control file and outputs dir for each test."""
    import engines.common as common
    import engines.control as control
    import engines.publishing.youtube as yt
    monkeypatch.setattr(common, "DB_PATH", tmp_path / "studio.db")
    monkeypatch.setattr(control, "CONTROL", tmp_path / "control.json")
    out = tmp_path / "outputs"
    out.mkdir()
    monkeypatch.setattr(yt, "OUTPUTS", out)
    import engines.publishing.approvals as ap
    monkeypatch.setattr(ap, "OUTPUTS", out)
    cfg = tmp_path / "configs"
    cfg.mkdir()
    (cfg / "youtube_channel.json").write_text('{"expected_channel_id": "UCkidsTEST"}')
    monkeypatch.setattr(yt, "CONFIGS", cfg)
    return tmp_path
