"""演示数据种子：曲库、播放事件、收藏与莫奈主题 CSS。"""
from __future__ import annotations

import json
import random
from datetime import datetime, timedelta

from ..core import config, database
from . import analytics, demo_assets, library, palette

# 多首演示曲目时的随机播放权重（与 demo_assets.TRACKS 顺序对齐；单曲时不起作用）
WEIGHTS = [1.0] * len(demo_assets.TRACKS)


def build_palettes() -> dict[str, dict]:
    palettes: dict[str, dict] = {}
    for t in demo_assets.TRACKS:
        cover = config.ROOT / t["cover"].lstrip("/")
        if cover.exists():
            palettes[t["slug"]] = palette.build_palette(cover)
    return palettes


def write_palette_assets(palettes: dict[str, dict]) -> None:
    css_dir = config.STATIC_DIR / "css"
    css_dir.mkdir(parents=True, exist_ok=True)
    (css_dir / "themes.css").write_text(palette.themes_css(palettes), encoding="utf-8")
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    (config.DATA_DIR / "palettes.json").write_text(
        json.dumps(palettes, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _add_day_events(conn, day, target_min: int, rng: random.Random) -> None:
    """在一天里按目标时长补播放事件（单曲时反复记同一首；多曲时按权重随机）。"""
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
    """清空并重建演示数据。`force` 仅为兼容旧调用保留（素材已改为随仓库提供）。"""
    database.init_db()
    demo_assets.ensure_assets(force=force)
    write_palette_assets(build_palettes())

    start, end = analytics.report_period()
    rng = random.Random(20261222)
    with database.get_conn() as conn:
        for table in ("play_events", "favorites", "track_analyses", "lyrics_translations", "tracks"):
            conn.execute(f"DELETE FROM {table}")
        for i, t in enumerate(demo_assets.TRACKS, start=1):
            conn.execute(
                """INSERT INTO tracks(id, slug, title, artist, album, genre, bpm, duration_sec, audio, cover, moods)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (i, t["slug"], t["title"], t["artist"], t["album"], t["genre"], t["bpm"], t["duration_sec"],
                 t["audio"], t["cover"], ",".join(t["moods"])),
            )
        # 上一完整周：每天目标分钟数（周一 → 周日）
        for offset, minutes in enumerate([28, 41, 22, 63, 35, 52, 31]):
            _add_day_events(conn, start + timedelta(days=offset), minutes, rng)
        # 让「最近播放」以最后一首演示曲收尾（多曲时依次为第 1、4、2 首）
        tail = datetime(end.year, end.month, end.day, 22, 30)
        tail_ids = [1, 4, 2] if len(demo_assets.TRACKS) >= 4 else [1]
        for step, tid in enumerate(tail_ids):
            conn.execute("INSERT INTO play_events(track_id, played_at) VALUES (?, ?)",
                         (tid, (tail + timedelta(minutes=30 * step)).strftime("%Y-%m-%d %H:%M:%S")))
        # 前一周（用于环比）：合计约 230 分钟
        prev_start = start - timedelta(days=7)
        for offset, minutes in enumerate([30, 32, 35, 28, 36, 34, 35]):
            _add_day_events(conn, prev_start + timedelta(days=offset), minutes, rng)
        conn.execute("INSERT INTO favorites(track_id) VALUES (1)")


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
