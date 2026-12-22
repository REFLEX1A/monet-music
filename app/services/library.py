"""曲库服务：曲目查询、最近播放、播放事件、收藏。"""
from __future__ import annotations

from datetime import datetime

from ..core.database import get_conn


def _track(row) -> dict:
    data = dict(row)
    data["moods"] = [m for m in (data.get("moods") or "").split(",") if m]
    return data


def all_tracks() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM tracks ORDER BY id").fetchall()
    return [_track(r) for r in rows]


def get_track(track_id: int) -> dict | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM tracks WHERE id = ?", (track_id,)).fetchone()
    return _track(row) if row else None


def get_track_by_slug(slug: str) -> dict | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM tracks WHERE slug = ?", (slug,)).fetchone()
    return _track(row) if row else None


def neighbors(track_id: int) -> tuple[dict | None, dict | None]:
    tracks = all_tracks()
    for i, t in enumerate(tracks):
        if t["id"] == track_id:
            prev_t = tracks[i - 1] if i > 0 else tracks[-1]
            next_t = tracks[i + 1] if i < len(tracks) - 1 else tracks[0]
            return prev_t, next_t
    return None, None


def recent_tracks(limit: int = 3) -> list[dict]:
    """按最近一次播放时间倒序取不重复曲目。"""
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT t.*, MAX(e.played_at) AS last_played
            FROM play_events e JOIN tracks t ON t.id = e.track_id
            GROUP BY t.id ORDER BY last_played DESC LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [_track(r) for r in rows]


def record_play(track_id: int, when: str | None = None) -> None:
    when = when or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_conn() as conn:
        exists = conn.execute("SELECT 1 FROM tracks WHERE id = ?", (track_id,)).fetchone()
        if exists:
            conn.execute("INSERT INTO play_events(track_id, played_at) VALUES (?, ?)", (track_id, when))


def favorite_ids() -> set[int]:
    with get_conn() as conn:
        return {r["track_id"] for r in conn.execute("SELECT track_id FROM favorites").fetchall()}


def toggle_favorite(track_id: int) -> bool:
    with get_conn() as conn:
        row = conn.execute("SELECT 1 FROM favorites WHERE track_id = ?", (track_id,)).fetchone()
        if row:
            conn.execute("DELETE FROM favorites WHERE track_id = ?", (track_id,))
            return False
        conn.execute("INSERT INTO favorites(track_id) VALUES (?)", (track_id,))
        return True


def is_favorite(track_id: int) -> bool:
    return track_id in favorite_ids()
