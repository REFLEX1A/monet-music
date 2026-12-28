"""上传任意格式音乐：落盘 → 判断浏览器能否直接播 → 必要时转成 FLAC → 登记曲库并重算封面取色。

不再用扩展名白名单拒绝文件，判断依据是内容：
- 浏览器原生可播（MP3 / FLAC / WAV / OGG / Opus / AAC-M4A）：原样保存到 data/music，不转码；
- 其余只要能被 ffmpeg 解码（ALAC、AIFF、APE、WavPack、WMA、mka、AC-3、TTA …）：解码后无损封进 FLAC
  （解码出的 PCM 逐位保留，不产生二次有损；体积会比有损原文件大）；
- 不是音频或文件损坏：返回失败原因，不留下任何残留文件。
"""
from __future__ import annotations

import hashlib
import os
import re
import tempfile
from pathlib import Path

from ..core import config, database
from . import importer, library

MAX_UPLOAD_BYTES = 300 * 1024 * 1024
SUPPORTED_LABEL = "MP3 / FLAC / WAV / M4A / AAC / OGG / Opus / AIFF / APE / WavPack / WMA 等"
_WIN_RESERVED = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {f"LPT{i}" for i in range(1, 10)}


def _safe_stem(filename: str) -> str:
    """去掉路径与非法字符，只留安全的文件名主干（保留中文）。"""
    base = Path((filename or "").replace("\\", "/")).name.strip()
    stem = Path(base).stem.strip() or "未命名"
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", stem).strip(" .")
    stem = stem[:80] or "未命名"
    if stem.upper() in _WIN_RESERVED:
        stem = f"track-{stem}"
    return stem


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _stream_to_temp(src, temp_path: Path) -> str:
    """把上传流写到临时文件，同时算 sha256；超过上限立即抛 ValueError。"""
    digest = hashlib.sha256()
    size = 0
    with open(temp_path, "wb") as out:
        while True:
            chunk = src.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            if size > MAX_UPLOAD_BYTES:
                raise ValueError(f"文件超过 {MAX_UPLOAD_BYTES // (1024 * 1024)} MB 上限")
            digest.update(chunk)
            out.write(chunk)
    if size == 0:
        raise ValueError("空文件")
    return digest.hexdigest()


def _unique_dest(root: Path, stem: str, suffix: str, digest: str) -> Path:
    """原样保存的文件：同名同内容复用；同名不同内容追加短哈希，避免覆盖。"""
    cand = root / f"{stem}{suffix}"
    if not cand.exists():
        return cand
    if _sha256_file(cand) == digest:
        return cand
    return root / f"{stem}-{digest[:8]}{suffix}"


def handle_upload(filename: str, stream) -> dict:
    """处理单个上传文件；永远返回结果字典（不向调用方抛异常）。"""
    display = Path((filename or "未命名").replace("\\", "/")).name or "未命名"
    ext = Path(display).suffix.lower()

    music_root = config.MUSIC_DIR
    music_root.mkdir(parents=True, exist_ok=True)
    database.init_db()
    tmp_dir = music_root / ".uploading"
    tmp_dir.mkdir(exist_ok=True)
    stem = _safe_stem(display)
    temp_path: Path | None = None
    created_dest: Path | None = None
    try:
        fd, tmp_name = tempfile.mkstemp(prefix="up-", suffix=".part", dir=str(tmp_dir))
        os.close(fd)
        temp_path = Path(tmp_name)
        digest = _stream_to_temp(stream, temp_path)

        # 内容决定路线：原生容器且编码可播 → 原样保存；否则解码转 FLAC
        use_native = importer.is_browser_playable(temp_path, ext)
        if use_native:
            importer.read_meta(temp_path)  # 坏文件在这里就拦下
            dest = _unique_dest(music_root, stem, ext, digest)
            if dest.exists():  # 内容一致：复用已有文件，只更新元数据
                temp_path.unlink(missing_ok=True)
            else:
                os.replace(temp_path, dest)
                created_dest = dest
        else:
            preview = importer.read_meta(temp_path)  # 不是音频 / 已损坏 → ValueError
            # 转码产物按源文件内容哈希命名：同一文件重复上传命中同一个文件，天然幂等
            dest = music_root / f"{stem}-{digest[:8]}.flac"
            if not dest.exists():
                importer.transcode_to_flac(temp_path, dest, preview.get("cover"))
                created_dest = dest

        res = importer.register_track(dest, dest.name)
        importer.refresh_palettes({res["slug"]})
        track = library.get_track_by_slug(res["slug"])
        return {
            "file": display,
            "status": "added" if res["added"] else "updated",
            "title": res["title"],
            "artist": res["artist"],
            "format": dest.suffix.lstrip(".").upper(),
            "source_format": ext.lstrip(".").upper() or "未知",
            "transcoded": dest.suffix.lower() != ext,
            "track_id": track["id"] if track else None,
        }
    except ValueError as exc:
        if created_dest and created_dest.exists():
            created_dest.unlink(missing_ok=True)
        return {"file": display, "status": "failed", "error": str(exc)}
    except Exception as exc:  # noqa: BLE001 —— 单个文件失败不影响整批
        if created_dest and created_dest.exists():
            created_dest.unlink(missing_ok=True)
        return {"file": display, "status": "failed", "error": f"导入失败：{exc}"}
    finally:
        if temp_path and temp_path.exists():
            temp_path.unlink(missing_ok=True)
