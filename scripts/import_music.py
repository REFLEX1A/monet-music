"""命令行导入本地音乐：python scripts/import_music.py [--dir data/music] [--moods "夜晚,放松"] [--dry-run]

核心实现已移到 app/services/importer.py，与网页「上传无损音乐」共用同一套
读标签 → 抽/生成封面 → 推断氛围 → 写库 → 重算莫奈取色 的逻辑；本文件只保留命令行入口
与旧函数名导出，兼容既有测试和脚本。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core import config  # noqa: E402
from app.services.importer import (  # noqa: E402,F401
    AUDIO_EXTS,
    DEFAULT_BPM,
    GENRE_MOOD_RULES,
    LOSSLESS_EXTS,
    generate_cover,
    guess_moods,
    import_music,
    make_slug,
    read_meta,
    refresh_palettes,
    register_track,
)
from app.services import library  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="把本地 mp3/flac/m4a/ogg/wav 导入 Monet Music 曲库")
    parser.add_argument("--dir", default=str(config.MUSIC_DIR), help="音乐目录（默认 data/music）")
    parser.add_argument("--moods", default="", help="强制指定氛围标签，逗号分隔，如 夜晚,放松（默认按流派+BPM 推断）")
    parser.add_argument("--dry-run", action="store_true", help="只列出将导入的文件，不写库")
    args = parser.parse_args(argv)

    moods = [m.strip() for m in args.moods.replace("，", ",").split(",") if m.strip()] or None
    print(f"扫描目录：{args.dir}")
    stats = import_music(args.dir, moods=moods, dry_run=args.dry_run)
    if args.dry_run:
        print(f"[dry-run] 新增 {stats['added']} 首，更新 {stats['updated']} 首，失败 {stats['failed']} 首")
    elif stats["total"]:
        print(f"完成：新增 {stats['added']} 首，更新 {stats['updated']} 首，失败 {stats['failed']} 首；"
              f"曲库共 {len(library.all_tracks())} 首")
        if stats["added"] or stats["updated"]:
            print("已重算封面取色并重写 static/css/themes.css；重启服务后生效。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
