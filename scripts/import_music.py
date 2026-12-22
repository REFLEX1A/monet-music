"""导入本地音乐：python scripts/import_music.py [--dir data/music] [--moods "夜晚,放松"] [--dry-run]

每首文件的处理流程：
    读取标签（mutagen：标题/歌手/专辑/流派/BPM/时长）
    → 抽取内嵌封面；没有封面则用文件名哈希生成一张抽象渐变封面
    → 推断氛围标签（流派关键词 + BPM 区间，或用 --moods 强制指定）
    → 写入 SQLite（同一文件路径 → 同一 slug，重复执行只更新元数据，保留播放记录与收藏）
    → 重算新增/变更曲目的莫奈调色板，重写 static/css/themes.css 与 data/palettes.json

支持的格式：mp3 / flac / m4a / ogg / wav。
data/music 下的文件原地登记、不转码，以 /media/<相对路径> 由 FastAPI 静态挂载提供播放；
--dir 指向库外目录（如 D:/Music）时，会先把文件复制进 data/music，再登记。
"""
from __future__ import annotations

import argparse
import colorsys
import hashlib
import io
import json
import shutil
import sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    import mutagen
    from PIL import Image, ImageDraw, ImageFilter
except ImportError as exc:  # pragma: no cover - 仅缺依赖时触发
    raise SystemExit("缺少依赖，请先执行：python -m pip install -r requirements.txt") from exc

from app.core import config, database  # noqa: E402
from app.services import library, palette, seed as seed_service  # noqa: E402

AUDIO_EXTS = {".mp3", ".flac", ".m4a", ".ogg", ".wav"}
DEFAULT_BPM = 90

# 流派关键词 → 氛围标签（标签取值与 ai_dj.MOOD_RULES 的目标氛围保持一致，便于规则引擎命中）
GENRE_MOOD_RULES: list[tuple[tuple[str, ...], list[str]]] = [
    (("lo-fi", "lofi", "chill", "ambient", "氛围"), ["放松", "治愈"]),
    (("electronic", "synth", "电子", "techno", "house", "edm", "dance", "舞曲"), ["合成器", "活力"]),
    (("pop", "流行"), ["轻快", "活力"]),
    (("rock", "摇滚", "metal", "金属", "punk", "朋克"), ["活力"]),
    (("folk", "民谣", "acoustic", "原声", "guitar", "吉他"), ["原声", "午后"]),
    (("classical", "古典", "piano", "钢琴", "instrumental", "器乐"), ["专注", "氛围"]),
    (("jazz", "爵士", "soul", "r&b", "blues", "布鲁斯"), ["傍晚", "放松"]),
    (("rap", "hip-hop", "hiphop", "说唱"), ["活力", "通勤"]),
    (("indie", "独立", "dream", "梦幻"), ["梦幻", "午后"]),
]


# ────────────────────────── 标签读取 ──────────────────────────

def _first(tags, keys: tuple[str, ...]) -> str | None:
    """从 Vorbis / MP4 这类「键 → 值列表」的标签里取第一个非空值。"""
    if tags is None:
        return None
    for key in keys:
        try:
            value = tags.get(key)
        except Exception:  # noqa: BLE001 —— 不同标签实现的异常类型不一
            value = None
        if not value:
            continue
        if isinstance(value, (list, tuple)):
            value = value[0]
        text = str(value).strip()
        if text:
            return text
    return None


def _id3_text(tags, frame_id: str) -> str | None:
    """从 ID3 标签（mp3 / wav）里取文本帧。"""
    if tags is None:
        return None
    try:
        frames = tags.getall(frame_id)
    except Exception:  # noqa: BLE001
        frames = []
    for frame in frames:
        text = getattr(frame, "text", None)
        if text:
            value = str(text[0]).strip()
            if value:
                return value
        value = str(frame).strip()
        if value:
            return value
    return None


def _extract_cover(raw) -> tuple[bytes, str] | None:
    """返回 (图片字节, mime) 或 None。"""
    kind = type(raw).__name__
    tags = getattr(raw, "tags", None)

    pictures = getattr(raw, "pictures", None)  # FLAC
    if pictures:
        pic = pictures[0]
        return bytes(pic.data), (pic.mime or "image/jpeg")

    if kind == "MP4" and tags is not None:  # m4a / mp4
        covr = tags.get("covr")
        if covr:
            item = covr[0]
            mime = "image/png" if getattr(item, "imageformat", None) == 14 else "image/jpeg"
            return bytes(item), mime

    if tags is not None and hasattr(tags, "getall"):  # ID3：mp3 / wav
        apics = tags.getall("APIC")
        if apics:
            apic = apics[0]
            return bytes(apic.data), (apic.mime or "image/jpeg")
    return None


def _parse_bpm(text: str | None) -> int | None:
    if not text:
        return None
    try:
        value = int(round(float(text)))
    except ValueError:
        return None
    return value if 40 <= value <= 240 else None


def read_meta(path: Path) -> dict:
    """读取一个音频文件的元数据；无法识别时抛 ValueError。"""
    raw = mutagen.File(str(path))
    if raw is None:
        raise ValueError("无法识别的音频格式或文件已损坏")

    info = getattr(raw, "info", None)
    duration = int(round(float(getattr(info, "length", 0) or 0)))
    if duration <= 0:
        raise ValueError("无法读取音频时长")

    kind = type(raw).__name__
    tags = getattr(raw, "tags", None)

    if kind in ("MP3", "WAVE"):
        title = _id3_text(tags, "TIT2")
        artist = _id3_text(tags, "TPE1")
        album = _id3_text(tags, "TALB")
        genre = _id3_text(tags, "TCON")
        bpm_text = _id3_text(tags, "TBPM")
    elif kind == "MP4":
        title = _first(tags, ("\xa9nam", "title"))
        artist = _first(tags, ("\xa9ART", "artist"))
        album = _first(tags, ("\xa9alb", "album"))
        genre = _first(tags, ("\xa9gen", "genre"))
        bpm_text = _first(tags, ("tmpo", "bpm"))
    else:  # FLAC / OggVorbis / OggOpus：Vorbis Comment，键为小写
        title = _first(tags, ("title",))
        artist = _first(tags, ("artist", "albumartist"))
        album = _first(tags, ("album",))
        genre = _first(tags, ("genre",))
        bpm_text = _first(tags, ("bpm", "tbpm"))

    return {
        "title": title or "",
        "artist": artist or "",
        "album": album or "",
        "genre": genre or "",
        "bpm": _parse_bpm(bpm_text),
        "duration": duration,
        "cover": _extract_cover(raw),
    }


# ────────────────────────── 封面与标签推断 ──────────────────────────

def make_slug(rel_path: str) -> str:
    """由相对路径生成稳定的 slug（主题类名 theme-imp-xxxxxxxx）。"""
    digest = hashlib.md5(rel_path.lower().encode("utf-8")).hexdigest()[:8]
    return f"imp-{digest}"


def guess_moods(genre: str, bpm: int) -> list[str]:
    """流派关键词 + BPM 区间 → 最多 3 个氛围标签。"""
    text = (genre or "").lower()
    moods: list[str] = []
    for keywords, tags in GENRE_MOOD_RULES:
        if any(k in text for k in keywords):
            moods.extend(tags)
            break
    if bpm < 72:
        mood = "夜晚"
    elif bpm < 92:
        mood = "午后"
    elif bpm < 112:
        mood = "轻快"
    else:
        mood = "活力"
    if mood not in moods:
        moods.append(mood)
    if bpm < 80 and "放松" not in moods and len(moods) < 3:
        moods.append("放松")
    return moods[:3]


def generate_cover(seed_text: str, out_path: Path, size: int = 600) -> None:
    """无内嵌封面时生成一张确定性的抽象渐变封面（同一 seed_text 结果相同）。"""
    digest = int(hashlib.md5(seed_text.encode("utf-8")).hexdigest()[:8], 16)
    hue = (digest % 360) / 360.0
    second = int(hashlib.md5((seed_text + "#2").encode("utf-8")).hexdigest()[:8], 16)

    def tone(dh: float, sat: float, light: float) -> tuple[int, int, int]:
        r, g, b = colorsys.hls_to_rgb(((hue * 360 + dh) % 360) / 360.0, light, sat)
        return (round(r * 255), round(g * 255), round(b * 255))

    top, mid, low = tone(0, 0.50, 0.16), tone(14, 0.58, 0.40), tone(34, 0.66, 0.68)
    img = Image.new("RGB", (size, size))
    draw = ImageDraw.Draw(img)
    for y in range(size):
        t = y / (size - 1)
        if t < 0.5:
            k = t / 0.5
            color = tuple(round(top[i] + (mid[i] - top[i]) * k) for i in range(3))
        else:
            k = (t - 0.5) / 0.5
            color = tuple(round(mid[i] + (low[i] - mid[i]) * k) for i in range(3))
        draw.line([(0, y), (size, y)], fill=color)

    def layer() -> tuple[Image.Image, ImageDraw.ImageDraw]:
        lay = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        return lay, ImageDraw.Draw(lay)

    # 柔光圆形（类似画布上的色晕）
    cx = int(size * (0.55 + (second % 25) / 100))
    cy = int(size * (0.22 + ((second >> 4) % 30) / 100))
    radius = int(size * (0.20 + ((second >> 8) % 12) / 100))
    lay, d = layer()
    d.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=(*tone(46, 0.55, 0.80), 200))
    img = Image.alpha_composite(img.convert("RGBA"), lay.filter(ImageFilter.GaussianBlur(size * 0.09)))

    lay, d = layer()
    inner = int(radius * 0.42)
    d.ellipse((cx - inner, cy - inner * 0.86, cx + inner, cy + inner * 0.86), fill=(*tone(48, 0.50, 0.92), 235))
    img = Image.alpha_composite(img, lay.filter(ImageFilter.GaussianBlur(2)))

    # 层叠山丘剪影
    for idx, (base, shade) in enumerate(((0.72, tone(6, 0.55, 0.20)), (0.84, tone(0, 0.50, 0.11)))):
        lay, d = layer()
        pts = [(0, size)]
        peaks = 4 + idx
        for i in range(peaks + 1):
            x = round(size * i / peaks)
            wave = 0.06 * (1 if (i + second >> (idx * 3)) % 2 == 0 else -1)
            y = round(size * (base + wave * (1 - idx * 0.4)))
            pts.append((x, y))
        pts.append((size, size))
        d.polygon(pts, fill=(*shade, 240))
        img = Image.alpha_composite(img, lay)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out_path, "PNG", optimize=True)


# ────────────────────────── 写库与调色板 ──────────────────────────

def refresh_palettes(only: set[str] | None = None) -> None:
    """补齐新增/变更曲目的莫奈调色板，并重写 themes.css 与 palettes.json。"""
    palettes_file = config.DATA_DIR / "palettes.json"
    palettes: dict[str, dict] = {}
    if palettes_file.exists():
        palettes = json.loads(palettes_file.read_text(encoding="utf-8"))
    for track in library.all_tracks():
        slug = track["slug"]
        if slug in palettes and (only is None or slug not in only):
            continue
        cover_abs = config.STATIC_DIR / "covers" / Path(track["cover"]).name
        if cover_abs.exists():
            palettes[slug] = palette.build_palette(cover_abs)
    seed_service.write_palette_assets(palettes)


def _copy_into_library(src: Path, music_root: Path) -> Path:
    """把库外音频复制进 data/music（同名不同大小则追加短哈希，避免覆盖）。"""
    dest = music_root / src.name
    if dest.exists() and dest.resolve() != src.resolve() and dest.stat().st_size != src.stat().st_size:
        dest = music_root / f"{src.stem}-{make_slug(src.name)[4:]}{src.suffix}"
    if not dest.exists():
        shutil.copy2(src, dest)
    return dest


def _upsert_track(slug: str, values: dict) -> bool:
    """返回 True 表示新增，False 表示更新。"""
    with database.get_conn() as conn:
        row = conn.execute("SELECT id FROM tracks WHERE slug = ?", (slug,)).fetchone()
        payload = (
            values["title"], values["artist"], values["album"], values["genre"], values["bpm"],
            values["duration"], values["audio"], values["cover"], ",".join(values["moods"]),
        )
        if row:
            conn.execute(
                """UPDATE tracks SET title=?, artist=?, album=?, genre=?, bpm=?,
                   duration_sec=?, audio=?, cover=?, moods=? WHERE id=?""",
                (*payload, row["id"]),
            )
            return False
        conn.execute(
            """INSERT INTO tracks(slug, title, artist, album, genre, bpm, duration_sec, audio, cover, moods)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (slug, *payload),
        )
        return True


def import_music(
    music_dir: str | Path | None = None,
    *,
    moods: list[str] | None = None,
    dry_run: bool = False,
    log=print,
) -> dict:
    """扫描目录并导入；返回 {'total', 'added', 'updated', 'failed'}。"""
    music_root = config.MUSIC_DIR
    music_root.mkdir(parents=True, exist_ok=True)
    scan_dir = Path(music_dir or music_root)
    scan_dir.mkdir(parents=True, exist_ok=True)
    files = sorted(
        p for p in scan_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in AUDIO_EXTS and not p.name.startswith(".")
    )
    stats = {"total": len(files), "added": 0, "updated": 0, "failed": 0}
    if not files:
        log(f"没有找到可导入的音频（支持 {' / '.join(sorted(AUDIO_EXTS))}）：{scan_dir}")
        return stats

    database.init_db()
    existing_slugs = {t["slug"] for t in library.all_tracks()}
    touched: set[str] = set()

    for path in files:
        # 统一相对 data/music 计算路径：/media 挂载的是 data/music，库外文件先复制进来
        try:
            rel = path.resolve().relative_to(music_root.resolve()).as_posix()
        except ValueError:
            if dry_run:
                rel = path.name
            else:
                path = _copy_into_library(path, music_root)
                rel = path.relative_to(music_root).as_posix()
        slug = make_slug(rel)
        try:
            meta = read_meta(path)
        except Exception as exc:  # noqa: BLE001 —— 单个文件失败不影响其他文件
            stats["failed"] += 1
            log(f"  [失败] {rel}：{exc}")
            continue

        title = meta["title"] or path.stem
        artist = meta["artist"] or "未知艺人"
        album = meta["album"] or "未命名专辑"
        genre = meta["genre"] or "未分类"
        bpm = meta["bpm"] or DEFAULT_BPM
        track_moods = list(moods) if moods else guess_moods(genre, bpm)
        exists = slug in existing_slugs
        tag = "更新" if exists else "新增"

        if dry_run:
            stats["updated" if exists else "added"] += 1
            log(f"  [{tag}] {title} — {artist}（{bpm} BPM，{meta['duration']} 秒，"
                f"封面：{'内嵌' if meta['cover'] else '生成'}，氛围：{','.join(track_moods)}）")
            continue

        if meta["cover"]:
            data, _mime = meta["cover"]
            cover_file = config.COVER_DIR / f"{slug}.jpg"
            img = Image.open(io.BytesIO(data)).convert("RGB")
            side = min(img.size)
            left, top = (img.width - side) // 2, (img.height - side) // 2
            img = img.crop((left, top, left + side, top + side)).resize((600, 600), Image.LANCZOS)
            cover_file.parent.mkdir(parents=True, exist_ok=True)
            img.save(cover_file, "JPEG", quality=88, optimize=True)
        else:
            cover_file = config.COVER_DIR / f"{slug}.png"
            generate_cover(rel + title, cover_file)

        added = _upsert_track(slug, {
            "title": title, "artist": artist, "album": album, "genre": genre, "bpm": bpm,
            "duration": meta["duration"],
            "audio": "/media/" + quote(rel, safe="/"),
            "cover": f"/static/covers/{cover_file.name}",
            "moods": track_moods,
        })
        stats["added" if added else "updated"] += 1
        touched.add(slug)
        log(f"  [{tag}] {title} — {artist}（{bpm} BPM，{meta['duration']} 秒）")

    if not dry_run and touched:
        refresh_palettes(touched)
    return stats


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
