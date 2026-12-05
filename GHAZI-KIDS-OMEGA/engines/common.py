"""Shared paths, settings, SQLite state store and structured logging."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("GK_DATA_DIR", ROOT / "data"))
OUTPUTS = Path(os.environ.get("GK_OUTPUT_DIR", ROOT / "outputs"))
CONFIGS = ROOT / "configs"
ASSETS = ROOT / "assets"
DB_PATH = Path(os.environ.get("GK_DB", DATA / "studio.db"))

W, H, FPS = 1080, 1920, 30
SAMPLE_RATE = 44100

SECRET_KEYS = ("token", "secret", "password", "refresh", "api_key", "authorization")


class RedactingFormatter(logging.Formatter):
    """Secure logging: never print values whose key looks like a credential."""

    def format(self, record: logging.LogRecord) -> str:
        msg = super().format(record)
        for key in SECRET_KEYS:
            if key in msg.lower() and "=" in msg:
                parts = []
                for tok in msg.split(" "):
                    if "=" in tok and any(k in tok.lower().split("=")[0] for k in SECRET_KEYS):
                        tok = tok.split("=")[0] + "=***"
                    parts.append(tok)
                msg = " ".join(parts)
                break
        return msg


def get_logger(name: str) -> logging.Logger:
    log = logging.getLogger(name)
    if not log.handlers:
        h = logging.StreamHandler()
        h.setFormatter(RedactingFormatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
        log.addHandler(h)
        log.setLevel(os.environ.get("GK_LOG_LEVEL", "INFO"))
    return log


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_json(path: Path, default=None):
    path = Path(path)
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, obj) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)  # atomic write


SCHEMA = """
CREATE TABLE IF NOT EXISTS videos (
  id TEXT PRIMARY KEY, title_ar TEXT, title_en TEXT, topic TEXT, age_band TEXT,
  status TEXT, script_hash TEXT, video_hash TEXT, path TEXT, duration REAL,
  cost_usd REAL DEFAULT 0, created_at REAL, updated_at REAL);
CREATE TABLE IF NOT EXISTS stage_runs (
  video_id TEXT, stage TEXT, status TEXT, attempts INTEGER, output TEXT, error TEXT,
  started_at REAL, finished_at REAL, PRIMARY KEY (video_id, stage));
CREATE TABLE IF NOT EXISTS events (
  ts REAL, video_id TEXT, level TEXT, source TEXT, message TEXT);
CREATE TABLE IF NOT EXISTS approvals (
  video_id TEXT, decision TEXT, approver TEXT, note TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS uploads (
  content_hash TEXT PRIMARY KEY, video_id TEXT, youtube_id TEXT, privacy TEXT,
  status TEXT, url TEXT, published_at TEXT, verified INTEGER DEFAULT 0, ts REAL);
CREATE TABLE IF NOT EXISTS costs (
  ts REAL, video_id TEXT, category TEXT, provider TEXT, amount_usd REAL, note TEXT);
CREATE TABLE IF NOT EXISTS metrics (
  ts REAL, youtube_id TEXT, views INTEGER, likes INTEGER, comments INTEGER,
  avg_view_duration REAL, source TEXT);
"""


@contextmanager
def db(path: Path | None = None):
    p = Path(path or DB_PATH)
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, timeout=30)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    try:
        yield con
        con.commit()
    finally:
        con.close()


def log_event(video_id: str | None, level: str, source: str, message: str) -> None:
    with db() as con:
        con.execute("INSERT INTO events VALUES (?,?,?,?,?)",
                    (time.time(), video_id, level, source, message[:2000]))
