"""网页上传无损音乐测试：FLAC / WAV 入库与幂等、坏文件/非无损拒绝、ALAC→FLAC 转码、大小上限。"""
from __future__ import annotations

import io
import math
import struct
import subprocess
import sys
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from mutagen.flac import FLAC
from mutagen.mp4 import MP4

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core import config, database  # noqa: E402
from app.main import app  # noqa: E402
from app.services import importer, library, uploads  # noqa: E402


def _wav_bytes(seconds: float = 0.8, rate: int = 8000) -> bytes:
    frames = bytearray()
    for i in range(int(seconds * rate)):
        frames += struct.pack("<h", int(5000 * math.sin(2 * math.pi * 440 * i / rate)))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(bytes(frames))
    return buf.getvalue()


def _ffmpeg() -> str | None:
    return importer.ffmpeg_exe()


def _encode(src_bytes: bytes, src_suffix: str, args: list[str], out_suffix: str) -> bytes:
    exe = _ffmpeg()
    if not exe:
        pytest.skip("未找到 ffmpeg，跳过转码相关测试")
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / f"src{src_suffix}"
        dst = Path(tmp) / f"out{out_suffix}"
        src.write_bytes(src_bytes)
        proc = subprocess.run([exe, "-y", "-v", "error", "-i", str(src), *args, str(dst)],
                              capture_output=True)
        assert proc.returncode == 0, proc.stderr.decode(errors="ignore")
        return dst.read_bytes()


def _flac_bytes(seconds: float = 0.8) -> bytes:
    data = _encode(_wav_bytes(seconds), ".wav", ["-c:a", "flac"], ".flac")
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "tag.flac"
        p.write_bytes(data)
        f = FLAC(str(p))
        f["title"] = "夜曲"
        f["artist"] = "测试歌手"
        f["album"] = "无损测试集"
        f["genre"] = "Classical"
        f.save()
        return p.read_bytes()


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    music = tmp_path / "music"
    music.mkdir()
    static = tmp_path / "static"
    (static / "css").mkdir(parents=True)
    covers = static / "covers"
    covers.mkdir()
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "COVER_DIR", covers)
    monkeypatch.setattr(config, "STATIC_DIR", static)
    monkeypatch.setattr(config, "DATA_DIR", data)
    monkeypatch.setattr(config, "MUSIC_DIR", music)
    database.init_db()
    return {"music": music, "covers": covers, "css": static / "css", "data": data}


def _post(client: TestClient, files: list[tuple[str, bytes, str]]):
    return client.post(
        "/api/tracks/upload",
        files=[("files", (name, content, mime)) for name, content, mime in files],
    )


def test_upload_flac_and_wav_via_api(sandbox):
    client = TestClient(app)
    res = _post(client, [
        ("夜曲.flac", _flac_bytes(), "audio/flac"),
        ("wave.wav", _wav_bytes(), "audio/wav"),
    ])
    assert res.status_code == 200
    body = res.json()
    assert body["added"] == 2 and body["failed"] == 0 and body["updated"] == 0

    by_file = {r["file"]: r for r in body["results"]}
    assert by_file["夜曲.flac"]["format"] == "FLAC"
    assert by_file["夜曲.flac"]["title"] == "夜曲"
    assert by_file["夜曲.flac"]["artist"] == "测试歌手"
    assert by_file["夜曲.flac"]["transcoded"] is False
    assert by_file["wave.wav"]["format"] == "WAV"
    assert by_file["wave.wav"]["title"] == "wave"

    tracks = library.all_tracks()
    assert len(tracks) == 2
    assert (sandbox["music"] / "夜曲.flac").exists()
    assert (sandbox["music"] / "wave.wav").exists()
    flac_track = next(t for t in tracks if t["title"] == "夜曲")
    assert flac_track["album"] == "无损测试集"
    assert flac_track["bpm"] == 90  # 无 BPM 标签时的默认值
    assert (sandbox["covers"] / f"{flac_track['slug']}.png").exists()

    # 莫奈取色链路：新曲目写入 palettes.json，并生成对应主题 CSS
    import json

    palettes = json.loads((sandbox["data"] / "palettes.json").read_text(encoding="utf-8"))
    css = (sandbox["css"] / "themes.css").read_text(encoding="utf-8")
    for t in tracks:
        assert t["slug"] in palettes
        assert f".theme-{t['slug']} {{" in css
        assert t["audio"].startswith("/media/")

    # 同一文件重复上传：幂等更新，不新增曲目
    again = _post(client, [("夜曲.flac", _flac_bytes(), "audio/flac")]).json()
    assert again["added"] == 0 and again["updated"] == 1 and again["failed"] == 0
    assert len(library.all_tracks()) == 2

    # 同名不同内容：保留原文件，新文件追加短哈希
    new_wav = _wav_bytes(seconds=1.5)
    conflict = _post(client, [("wave.wav", new_wav, "audio/wav")]).json()
    assert conflict["added"] == 1 and conflict["failed"] == 0
    assert len(library.all_tracks()) == 3
    names = sorted(p.name for p in sandbox["music"].glob("wave*.wav"))
    assert len(names) == 2


def test_upload_rejects_bad_inputs(sandbox):
    client = TestClient(app)
    res = _post(client, [
        ("song.mp3", b"ID3fake", "audio/mpeg"),
        ("broken.flac", b"not a real flac", "audio/flac"),
        ("empty.wav", b"", "audio/wav"),
        ("notes.txt", b"hello", "text/plain"),
    ])
    assert res.status_code == 200
    body = res.json()
    assert body["added"] == 0 and body["updated"] == 0 and body["failed"] == 4
    errors = {r["file"]: r["error"] for r in body["results"]}
    assert "无损格式" in errors["song.mp3"]
    assert errors["empty.wav"] == "空文件"
    assert library.all_tracks() == []
    assert not list(sandbox["music"].glob("*.wav")) and not list(sandbox["music"].glob("*.flac"))
    # 临时目录不应残留 .part 文件
    assert not list((sandbox["music"] / ".uploading").glob("*"))


def test_upload_alac_transcodes_to_flac_and_rejects_aac(sandbox):
    alac = _encode(_wav_bytes(), ".wav", ["-c:a", "alac"], ".m4a")
    aac = _encode(_wav_bytes(), ".wav", ["-c:a", "aac"], ".m4a")
    client = TestClient(app)
    body = _post(client, [
        ("lossless_alac.m4a", alac, "audio/mp4"),
        ("lossy_aac.m4a", aac, "audio/mp4"),
    ]).json()
    by_file = {r["file"]: r for r in body["results"]}

    ok = by_file["lossless_alac.m4a"]
    assert ok["status"] == "added"
    assert ok["format"] == "FLAC" and ok["transcoded"] is True and ok["source_format"] == "M4A"
    out = sandbox["music"] / "lossless_alac.flac"
    assert out.exists() and not (sandbox["music"] / "lossless_alac.m4a").exists()
    assert type(MP4) is not None
    assert FLAC(str(out)).info.length > 0

    bad = by_file["lossy_aac.m4a"]
    assert bad["status"] == "failed" and "ALAC" in bad["error"]
    assert not (sandbox["music"] / "lossy_aac.flac").exists()
    assert [t["title"] for t in library.all_tracks()] == ["lossless_alac"]


def test_upload_size_limit(sandbox, monkeypatch):
    monkeypatch.setattr(uploads, "MAX_UPLOAD_BYTES", 128)
    client = TestClient(app)
    body = _post(client, [("big.wav", _wav_bytes(), "audio/wav")]).json()
    assert body["failed"] == 1 and "上限" in body["results"][0]["error"]
    assert library.all_tracks() == []
    assert not list(sandbox["music"].glob("*.wav"))


def test_library_search_filters_tracks():
    client = TestClient(app)
    res = client.get("/library", params={"q": "青黛"})
    assert res.status_code == 200
    assert "青黛夜航" in res.text
    assert "琥珀黄昏" not in res.text
    empty = client.get("/library", params={"q": "不存在的关键词xyz"})
    assert empty.status_code == 200 and "没有找到匹配" in empty.text
