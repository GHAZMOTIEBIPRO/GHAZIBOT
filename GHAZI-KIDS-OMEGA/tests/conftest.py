import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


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
    return tmp_path
