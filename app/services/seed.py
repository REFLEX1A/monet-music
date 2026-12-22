"""演示数据种子：曲库、播放事件、收藏与莫奈主题 CSS。"""
from __future__ import annotations

import json
import random
from datetime import datetime, timedelta

from ..core import config, database
from . import analytics, demo_assets, library, palette

# 各曲目在随机播放中的权重（与 demo_assets.TRACKS 顺序一致）
WEIGHTS = [3.5, 5.0, 2.0, 3.0, 1.5, 1.0]


def build_palettes() -> dict[str, dict]:
    return {t["slug"]: palette.build_palette(config.COVER_DIR / f"{t['slug']}.png") for t in demo_assets.TRACKS}


def write_palette_assets(palettes: dict[str, dict]) -> None:
    css_dir = config.STATIC_DIR / "css"
    css_dir.mkdir(parents=True, exist_ok=True)
    (css_dir / "themes.css").write_text(palette.themes_css(palettes), encoding="utf-8")
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    (config.DATA_DIR / "palettes.json").write_text(
        json.dumps(palettes, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _add_day_events(conn, day, target_min: int, rng: random.Random) -> None:
    tracks = demo_assets.TRACKS
    acc, k = 0, 0
    slot = datetime(day.year, day.month, day.day, 9, 0)
    while acc < target_min * 60 and k < 16:
        idx = rng.choices(range(len(tracks)), weights=WEIGHTS, k=1)[0]
        played_at = (slot + timedelta(minutes=37 * k)).strftime("%Y-%m-%d %H:%M:%S")
        conn.execute("INSERT INTO play_events(track_id, played_at) VALUES (?, ?)", (idx + 1, played_at))
        acc += tracks[idx]["duration_sec"]
        k += 1


def seed(force: bool = True) -> None:
    """清空并重建演示数据。force=True 时重绘封面与音频。"""
    database.init_db()
    demo_assets.ensure_assets(force=force)
    write_palette_assets(build_palettes())

    start, end = analytics.report_period()
    rng = random.Random(20261222)
    with database.get_conn() as conn:
        for table in ("play_events", "favorites", "ai_playlists", "tracks"):
            conn.execute(f"DELETE FROM {table}")
        for i, t in enumerate(demo_assets.TRACKS, start=1):
            conn.execute(
                """INSERT INTO tracks(id, slug, title, artist, album, genre, bpm, duration_sec, audio, cover, moods)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (i, t["slug"], t["title"], t["artist"], t["album"], t["genre"], t["bpm"], t["duration_sec"],
                 f"/static/audio/{t['slug']}.wav", f"/static/covers/{t['slug']}.png", ",".join(t["moods"])),
            )
        # 上一完整周：每天目标分钟数（周一 → 周日）
        for offset, minutes in enumerate([28, 41, 22, 63, 35, 52, 31]):
            _add_day_events(conn, start + timedelta(days=offset), minutes, rng)
        # 让「最近播放」恰为：青黛夜航 → 雾海清晨 → 琥珀黄昏
        tail = datetime(end.year, end.month, end.day, 22, 30)
        for step, tid in enumerate((1, 4, 2)):
            conn.execute("INSERT INTO play_events(track_id, played_at) VALUES (?, ?)",
                         (tid, (tail + timedelta(minutes=15 * step)).strftime("%Y-%m-%d %H:%M:%S")))
        # 前一周（用于环比）：合计约 230 分钟
        prev_start = start - timedelta(days=7)
        for offset, minutes in enumerate([30, 32, 35, 28, 36, 34, 35]):
            _add_day_events(conn, prev_start + timedelta(days=offset), minutes, rng)
        conn.execute("INSERT INTO favorites(track_id) VALUES (2), (4)")


def ensure_seeded() -> None:
    """启动时自检：缺库 / 缺曲目 / 缺主题资源时自动补齐，保证一键运行。"""
    database.init_db()
    palettes_file = config.DATA_DIR / "palettes.json"
    themes_file = config.STATIC_DIR / "css" / "themes.css"
    if not palettes_file.exists() or not themes_file.exists():
        demo_assets.ensure_assets(force=False)
        write_palette_assets(build_palettes())
    if not library.all_tracks():
        seed(force=False)
