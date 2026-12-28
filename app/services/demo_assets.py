"""演示曲目：内嵌到仓库的一段本地音乐与它的封面，不再由程序合成素材。

- 音频：`static/audio/wu-neng.mp3` —— österreich / 鎌野愛《無能》，由作者提供用于课程演示，
  版权归原作者与发行方所有；仅作本地演示，请勿再分发或商用。
- 封面：`static/covers/wu-neng.jpg` —— 取自音频内嵌封面（900×900 裁成 600×600）。
- 标签缺省：流派写作「未分类」，BPM 按全站约定取默认 90，氛围标签为人工标注（夜晚 / 氛围）。

替换或新增演示曲目：改这个列表即可；`scripts/seed_demo.py` 会按它重建演示库。
"""
from __future__ import annotations

from ..core import config

DEMO_SLUG = "wu-neng"

TRACKS: list[dict] = [
    {
        "slug": DEMO_SLUG,
        "title": "無能",
        "artist": "österreich / 鎌野愛",
        "album": "無能",
        "genre": "未分类",
        "bpm": 90,
        "duration_sec": 220,
        "moods": ["夜晚", "氛围"],
        "audio": "/static/audio/wu-neng.mp3",
        "cover": "/static/covers/wu-neng.jpg",
    },
]


def ensure_assets(force: bool = False) -> None:
    """确认演示音频与封面都存在；`force` 仅为兼容旧调用保留。"""
    missing = [
        track[key]
        for track in TRACKS
        for key in ("audio", "cover")
        if not (config.ROOT / track[key].lstrip("/")).exists()
    ]
    if missing:
        raise RuntimeError("演示素材缺失：" + "、".join(missing))
