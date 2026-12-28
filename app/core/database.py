"""SQLite 数据层：连接管理与建表（零 ORM 依赖）。"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS tracks (
    id            INTEGER PRIMARY KEY,
    slug          TEXT UNIQUE NOT NULL,
    title         TEXT NOT NULL,
    artist        TEXT NOT NULL,
    album         TEXT NOT NULL,
    genre         TEXT,
    bpm           INTEGER,
    duration_sec  INTEGER NOT NULL,
    audio         TEXT NOT NULL,
    cover         TEXT NOT NULL,
    moods         TEXT NOT NULL DEFAULT '',
    created_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS play_events (
    id         INTEGER PRIMARY KEY,
    track_id   INTEGER NOT NULL REFERENCES tracks(id),
    played_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS favorites (
    track_id   INTEGER PRIMARY KEY REFERENCES tracks(id),
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS track_analyses (
    track_id   INTEGER PRIMARY KEY REFERENCES tracks(id) ON DELETE CASCADE,
    engine     TEXT NOT NULL,
    model      TEXT NOT NULL DEFAULT '',
    signature  TEXT NOT NULL,
    result     TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS lyrics_translations (
    track_id   INTEGER NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
    lang       TEXT NOT NULL,
    engine     TEXT NOT NULL,
    model      TEXT NOT NULL DEFAULT '',
    signature  TEXT NOT NULL,
    result     TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    PRIMARY KEY (track_id, lang)
);

CREATE INDEX IF NOT EXISTS idx_events_time ON play_events(played_at);
"""


@contextmanager
def get_conn(db_path: Path | str | None = None):
    """获取连接；不传路径时每次动态读取 config.DB_PATH（便于测试替换）。"""
    if db_path is None:
        from . import config
        db_path = config.DB_PATH
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | str | None = None) -> None:
    if db_path is None:
        from . import config
        db_path = config.DB_PATH
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    with get_conn(db_path) as conn:
        conn.executescript(SCHEMA)
