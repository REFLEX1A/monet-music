"""本地音乐导入测试：带标签/带封面的 WAV、无标签文件、dry-run、幂等与坏文件。"""
from __future__ import annotations

import io
import json
import math
import struct
import sys
import wave
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
for _p in (ROOT, ROOT / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import pytest  # noqa: E402
from PIL import Image  # noqa: E402
from mutagen.id3 import APIC, TALB, TBPM, TCON, TIT2, TPE1  # noqa: E402
from mutagen.wave import WAVE  # noqa: E402

import import_music  # noqa: E402
from app.core import config  # noqa: E402
from app.services import library  # noqa: E402


def _quiet(*_args, **_kwargs) -> None:
    pass


def _write_wav(path: Path, seconds: float = 1.0, rate: int = 8000) -> None:
    frames = bytearray()
    for i in range(int(seconds * rate)):
        frames += struct.pack("<h", int(6000 * math.sin(2 * math.pi * 440 * i / rate)))
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(bytes(frames))


def _tag_wav(path: Path, with_cover: bool = True) -> None:
    wav = WAVE(str(path))
    if wav.tags is None:
        wav.add_tags()
    wav.tags.add(TIT2(encoding=3, text=["夜色温柔"]))
    wav.tags.add(TPE1(encoding=3, text=["测试歌手"]))
    wav.tags.add(TALB(encoding=3, text=["测试专辑"]))
    wav.tags.add(TCON(encoding=3, text=["Synthwave"]))
    wav.tags.add(TBPM(encoding=3, text=["128"]))
    if with_cover:
        buf = io.BytesIO()
        Image.new("RGB", (80, 80), (40, 120, 200)).save(buf, "JPEG")
        wav.tags.add(APIC(encoding=3, mime="image/jpeg", type=3, desc="Cover", data=buf.getvalue()))
    wav.save()


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """把数据库 / 封面 / 静态目录 / 音乐目录全部重定向到临时目录。"""
    music = tmp_path / "music"
    music.mkdir()
    static = tmp_path / "static"
    (static / "css").mkdir(parents=True)
    covers = static / "covers"  # 与生产一致：封面位于 static/covers
    covers.mkdir()
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "COVER_DIR", covers)
    monkeypatch.setattr(config, "STATIC_DIR", static)
    monkeypatch.setattr(config, "DATA_DIR", data)
    monkeypatch.setattr(config, "MUSIC_DIR", music)
    return {"music": music, "covers": covers, "css": static / "css", "data": data}


def test_import_tagged_and_untagged(sandbox):
    tagged_file = sandbox["music"] / "01 夜航.wav"
    _write_wav(tagged_file)
    _tag_wav(tagged_file)
    _write_wav(sandbox["music"] / "untagged.wav", seconds=0.6)

    stats = import_music.import_music(sandbox["music"], log=_quiet)
    assert stats == {"total": 2, "added": 2, "updated": 0, "failed": 0}

    tracks = library.all_tracks()
    assert len(tracks) == 2
    by_title = {t["title"]: t for t in tracks}

    tagged = by_title["夜色温柔"]
    assert tagged["artist"] == "测试歌手"
    assert tagged["album"] == "测试专辑"
    assert tagged["genre"] == "Synthwave"
    assert tagged["bpm"] == 128
    assert tagged["duration_sec"] == 1
    assert tagged["moods"] == ["合成器", "活力"]
    assert tagged["audio"] == "/media/" + quote("01 夜航.wav")
    assert tagged["cover"] == f"/static/covers/{tagged['slug']}.jpg"
    assert (sandbox["covers"] / f"{tagged['slug']}.jpg").exists()

    untagged = by_title["untagged"]
    assert untagged["artist"] == "未知艺人"
    assert untagged["bpm"] == 90
    assert untagged["cover"] == f"/static/covers/{untagged['slug']}.png"
    assert (sandbox["covers"] / f"{untagged['slug']}.png").exists()
    assert untagged["moods"]

    palettes = json.loads((sandbox["data"] / "palettes.json").read_text(encoding="utf-8"))
    css = (sandbox["css"] / "themes.css").read_text(encoding="utf-8")
    for track in tracks:
        assert track["slug"] in palettes
        assert f".theme-{track['slug']} {{" in css
        # 暗色主题写在 prefers-color-scheme 媒体查询里（跟随系统，不切 .scheme-dark 类）
        assert "prefers-color-scheme: dark" in css


def test_dry_run_writes_nothing_and_reimport_is_idempotent(sandbox):
    _write_wav(sandbox["music"] / "a.wav")

    stats = import_music.import_music(sandbox["music"], dry_run=True, log=_quiet)
    assert stats == {"total": 1, "added": 1, "updated": 0, "failed": 0}
    assert library.all_tracks() == []
    assert not (sandbox["covers"] / f"{import_music.make_slug('a.wav')}.png").exists()
    assert not (sandbox["data"] / "palettes.json").exists()

    import_music.import_music(sandbox["music"], log=_quiet)
    first = library.all_tracks()[0]
    stats = import_music.import_music(sandbox["music"], log=_quiet)
    assert stats == {"total": 1, "added": 0, "updated": 1, "failed": 0}
    again = library.all_tracks()[0]
    assert again["id"] == first["id"]
    assert again["slug"] == first["slug"]


def test_force_moods_and_broken_file(sandbox):
    _write_wav(sandbox["music"] / "b.wav")
    (sandbox["music"] / "broken.mp3").write_bytes(b"not really audio")

    stats = import_music.import_music(sandbox["music"], moods=["夜晚", "专注"], log=_quiet)
    assert stats == {"total": 2, "added": 1, "updated": 0, "failed": 1}
    track = library.all_tracks()[0]
    assert track["moods"] == ["夜晚", "专注"]


def test_slug_stability_and_mood_guessing():
    assert import_music.make_slug("A/b.mp3") == import_music.make_slug("a/B.MP3")
    assert import_music.make_slug("x.mp3").startswith("imp-")
    assert import_music.guess_moods("Lo-Fi", 68)[0] == "放松"
    assert "夜晚" in import_music.guess_moods("", 60)
    assert "活力" in import_music.guess_moods("", 128)
    assert len(import_music.guess_moods("Rock", 130)) <= 3
