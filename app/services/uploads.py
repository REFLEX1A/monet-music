"""上传无损音乐：校验格式 → 落盘 data/music → 必要时无损转为 FLAC → 登记曲库并重算莫奈取色。

浏览器原生可播放的无损格式：FLAC / WAV（直接保存，不转码）。
其余无损容器：ALAC(M4A) / AIFF / APE / WavPack —— 用 ffmpeg 无损转为 FLAC 后再登记，
保证任何浏览器都能直接播放；ALAC 要求 M4A 里的编码确实是 alac，AAC 有损文件会被拒绝。
"""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
import tempfile
from pathlib import Path

import mutagen
from mutagen.flac import FLAC, Picture

from ..core import config, database
from . import importer, library

MAX_UPLOAD_BYTES = 300 * 1024 * 1024
LOSSLESS_LABEL = "FLAC / WAV / AIFF / ALAC(M4A) / APE / WavPack"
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


def _unique_dest(root: Path, stem: str, suffix: str, digest: str, *, transcoded: bool = False) -> Path:
    """同名文件：同内容复用；不同内容追加短哈希，避免覆盖。"""
    cand = root / f"{stem}{suffix}"
    if not cand.exists():
        return cand
    if not transcoded and _sha256_file(cand) == digest:
        return cand
    return root / f"{stem}-{digest[:8]}{suffix}"


def _assert_lossless_codec(path: Path, ext: str) -> None:
    if ext != ".m4a":
        return
    raw = mutagen.File(str(path))
    codec = (getattr(getattr(raw, "info", None), "codec", "") or "").lower()
    if codec != "alac":
        raise ValueError("这个 .m4a 里的编码不是 ALAC 无损（可能是 AAC 有损），未导入")


def _transcode_to_flac(src: Path, dest: Path, cover) -> None:
    exe = importer.ffmpeg_exe()
    if not exe:
        raise ValueError("浏览器无法直接播放该格式，且未找到 ffmpeg，无法无损转为 FLAC；请改传 FLAC 或 WAV")
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        exe, "-y", "-v", "error", "-i", str(src),
        "-map", "0:a:0", "-map_metadata", "0",
        "-c:a", "flac", "-compression_level", "5",
        str(dest),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError(f"转码失败：{exc}") from exc
    if proc.returncode != 0 or not dest.exists() or dest.stat().st_size < 64:
        tail = (proc.stderr or "").strip().splitlines()
        raise ValueError("转码失败：" + (tail[-1] if tail else "ffmpeg 返回错误"))
    # ffmpeg 只取了音频流；内嵌封面用 mutagen 补写到 FLAC，保留「封面决定主题色」链路
    if cover:
        data, mime = cover
        try:
            flac = FLAC(str(dest))
            if not flac.pictures:
                pic = Picture()
                pic.type = 3
                pic.mime = mime or "image/jpeg"
                pic.data = data
                flac.add_picture(pic)
                flac.save()
        except Exception:  # noqa: BLE001 —— 封面补写失败不影响音频播放
            pass


def handle_upload(filename: str, stream) -> dict:
    """处理单个上传文件；永远返回结果字典（不向调用方抛异常）。"""
    display = Path((filename or "未命名").replace("\\", "/")).name or "未命名"
    ext = Path(display).suffix.lower()
    if ext not in importer.LOSSLESS_EXTS:
        return {"file": display, "status": "failed",
                "error": f"不是支持的无损格式（支持 {LOSSLESS_LABEL}）"}

    music_root = config.MUSIC_DIR
    music_root.mkdir(parents=True, exist_ok=True)
    database.init_db()
    tmp_dir = music_root / ".uploading"
    tmp_dir.mkdir(exist_ok=True)
    stem = _safe_stem(display)
    native = ext in importer.NATIVE_PLAY_EXTS
    temp_path: Path | None = None
    created_dest: Path | None = None
    try:
        fd, tmp_name = tempfile.mkstemp(prefix="up-", suffix=".part", dir=str(tmp_dir))
        os.close(fd)
        temp_path = Path(tmp_name)
        digest = _stream_to_temp(stream, temp_path)

        if native:
            dest = _unique_dest(music_root, stem, ext, digest)
            if dest.exists():  # 内容一致：复用已有文件，只更新元数据
                temp_path.unlink(missing_ok=True)
            else:
                os.replace(temp_path, dest)
                created_dest = dest
        else:
            _assert_lossless_codec(temp_path, ext)
            preview = importer.read_meta(temp_path)  # 坏文件在这里就拦下
            dest = _unique_dest(music_root, stem, ".flac", digest, transcoded=True)
            if not dest.exists():
                _transcode_to_flac(temp_path, dest, preview.get("cover"))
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
            "source_format": ext.lstrip(".").upper(),
            "transcoded": not native,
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
