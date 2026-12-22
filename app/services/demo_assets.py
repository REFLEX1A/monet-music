"""演示资产：程序生成的专辑封面（Pillow）与占位音频（标准库 wave）。

说明：作品不内置任何版权音乐；示例封面为原创抽象图形，示例音频为程序合成的和弦片段。
替换成真实音乐时，只需把 mp3/flac 放进 data/music/ 并重跑 scripts/seed_demo.py。
"""
from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from ..core.config import AUDIO_DIR, COVER_DIR

SIZE = 600
AUDIO_SECONDS = 16.0
AUDIO_RATE = 22050

TRACKS: list[dict] = [
    {
        "slug": "amber", "title": "琥珀黄昏", "artist": "林间电台", "album": "Late Amber",
        "genre": "Lo-fi", "bpm": 82, "duration_sec": 222, "texture": "pad",
        "moods": ["傍晚", "放松", "治愈"],
        "chords": [[261.63, 329.63, 392.00, 493.88], [220.00, 261.63, 329.63, 392.00],
                   [174.61, 220.00, 261.63, 329.63], [196.00, 246.94, 293.66, 392.00]],
    },
    {
        "slug": "jade", "title": "青黛夜航", "artist": "夜航船", "album": "Indigo Tide",
        "genre": "氛围电子", "bpm": 92, "duration_sec": 245, "texture": "pad",
        "moods": ["夜晚", "专注", "氛围"],
        "chords": [[146.83, 220.00, 261.63, 329.63], [130.81, 196.00, 246.94, 293.66],
                   [174.61, 220.00, 293.66, 349.23], [164.81, 207.65, 261.63, 329.63]],
    },
    {
        "slug": "violet", "title": "紫罗兰信号", "artist": "Mono Garden", "album": "Violet Signal",
        "genre": "合成器流行", "bpm": 112, "duration_sec": 198, "texture": "arp",
        "moods": ["通勤", "活力", "合成器"],
        "chords": [[293.66, 349.23, 440.00, 523.25], [261.63, 329.63, 392.00, 493.88],
                   [220.00, 277.18, 329.63, 440.00], [246.94, 293.66, 369.99, 493.88]],
    },
    {
        "slug": "mist", "title": "雾海清晨", "artist": "Daily Drift", "album": "Fog Sea",
        "genre": "原声吉他", "bpm": 74, "duration_sec": 176, "texture": "arp",
        "moods": ["清晨", "治愈", "放松"],
        "chords": [[261.63, 329.63, 392.00], [220.00, 261.63, 329.63],
                   [174.61, 220.00, 261.63], [196.00, 246.94, 293.66]],
    },
    {
        "slug": "coral", "title": "珊瑚潮汐", "artist": "Coastline", "album": "Coral",
        "genre": "Dream Pop", "bpm": 88, "duration_sec": 211, "texture": "pad",
        "moods": ["海边", "夏日", "梦幻"],
        "chords": [[246.94, 311.13, 369.99, 493.88], [220.00, 261.63, 329.63, 440.00],
                   [196.00, 246.94, 293.66, 392.00], [233.08, 293.66, 349.23, 466.16]],
    },
    {
        "slug": "turquoise", "title": "松石漫步", "artist": "Tin Roof", "album": "Turquoise Walk",
        "genre": "独立民谣", "bpm": 98, "duration_sec": 252, "texture": "arp",
        "moods": ["午后", "轻快", "旅途"],
        "chords": [[261.63, 329.63, 392.00, 440.00], [196.00, 246.94, 293.66, 392.00],
                   [220.00, 277.18, 329.63, 440.00], [174.61, 220.00, 261.63, 349.23]],
    },
]


# ────────────────────────── 封面绘制 ──────────────────────────

def _vgrad(stops: list[tuple[float, tuple[int, int, int]]]) -> Image.Image:
    img = Image.new("RGB", (SIZE, SIZE))
    draw = ImageDraw.Draw(img)
    for y in range(SIZE):
        t = y / (SIZE - 1)
        color = stops[-1][1]
        for i in range(len(stops) - 1):
            p0, c0 = stops[i]
            p1, c1 = stops[i + 1]
            if p0 <= t <= p1:
                k = 0.0 if p1 == p0 else (t - p0) / (p1 - p0)
                color = tuple(round(c0[j] + (c1[j] - c0[j]) * k) for j in range(3))
                break
        draw.line([(0, y), (SIZE, y)], fill=color)
    return img


def _overlay(base: Image.Image, layer: Image.Image, blur: float = 0) -> Image.Image:
    if blur:
        layer = layer.filter(ImageFilter.GaussianBlur(blur))
    return Image.alpha_composite(base.convert("RGBA"), layer)


def _new_layer() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    layer = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    return layer, ImageDraw.Draw(layer)


def _cover_amber() -> Image.Image:
    img = _vgrad([(0, (44, 20, 18)), (0.42, (128, 54, 34)), (0.74, (224, 120, 56)), (1, (250, 186, 102))])
    layer, d = _new_layer()
    d.ellipse((292, 86, 566, 360), fill=(255, 206, 132, 215))
    img = _overlay(img, layer, blur=68)
    layer, d = _new_layer()
    d.ellipse((372, 166, 518, 312), fill=(255, 224, 166, 255))
    img = _overlay(img, layer, blur=1.5)
    layer, d = _new_layer()
    d.polygon([(0, 468), (150, 428), (322, 478), (470, 436), (600, 462), (600, 600), (0, 600)], fill=(40, 17, 17, 235))
    img = _overlay(img, layer, blur=1.2)
    layer, d = _new_layer()
    d.polygon([(0, 522), (210, 470), (415, 520), (600, 484), (600, 600), (0, 600)], fill=(23, 10, 11, 248))
    return _overlay(img, layer, blur=1.2).convert("RGB")


def _cover_jade() -> Image.Image:
    img = _vgrad([(0, (3, 12, 24)), (0.4, (7, 44, 58)), (0.75, (10, 100, 104)), (1, (62, 184, 164))])
    layer, d = _new_layer()
    d.ellipse((326, 62, 568, 304), fill=(150, 240, 220, 120))
    img = _overlay(img, layer, blur=62)
    layer, d = _new_layer()
    d.ellipse((400, 118, 512, 230), fill=(226, 248, 238, 240))
    img = _overlay(img, layer, blur=1.2)
    layer, d = _new_layer()
    for i, y in enumerate((392, 426, 460, 494, 528)):
        d.arc((-240, y, 840, y + 280), start=205, end=335, fill=(168, 236, 220, 118 - i * 12), width=3)
    for cx, cy, r in ((92, 104, 3), (170, 74, 2), (548, 320, 2), (132, 236, 2)):
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(220, 245, 235, 200))
    return _overlay(img, layer).convert("RGB")


def _cover_violet() -> Image.Image:
    img = _vgrad([(0, (26, 8, 50)), (0.5, (84, 34, 142)), (0.85, (168, 66, 190)), (1, (236, 120, 200))])
    layer, d = _new_layer()
    d.ellipse((90, 70, 420, 400), fill=(255, 170, 230, 70))
    img = _overlay(img, layer, blur=60)
    layer, d = _new_layer()
    d.ellipse((258, 138, 534, 414), outline=(255, 184, 238, 200), width=30)
    img = _overlay(img, layer, blur=1)
    layer, d = _new_layer()
    d.polygon([(0, 430), (600, 300), (600, 362), (0, 492)], fill=(255, 196, 240, 90))
    d.polygon([(0, 520), (600, 390), (600, 420), (0, 550)], fill=(255, 196, 240, 55))
    for cx, cy, r in ((120, 140, 3), (500, 470, 3), (200, 470, 2), (72, 320, 2)):
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 235, 250, 220))
    return _overlay(img, layer).convert("RGB")


def _cover_mist() -> Image.Image:
    img = _vgrad([(0, (176, 198, 214)), (0.45, (158, 188, 202)), (0.72, (214, 222, 214)), (1, (248, 214, 182))])
    layer, d = _new_layer()
    d.ellipse((368, 286, 536, 454), fill=(255, 236, 198, 200))
    img = _overlay(img, layer, blur=42)
    layer, d = _new_layer()
    d.ellipse((404, 322, 500, 418), fill=(255, 238, 204, 235))
    img = _overlay(img, layer, blur=3)
    layer, d = _new_layer()
    d.polygon([(0, 424), (130, 356), (290, 400), (440, 344), (600, 392), (600, 600), (0, 600)], fill=(112, 142, 160, 170))
    img = _overlay(img, layer, blur=9)
    layer, d = _new_layer()
    d.polygon([(0, 486), (180, 438), (350, 478), (520, 444), (600, 462), (600, 600), (0, 600)], fill=(78, 110, 130, 190))
    img = _overlay(img, layer, blur=7)
    layer, d = _new_layer()
    d.rectangle((0, 470, 600, 600), fill=(240, 244, 240, 46))
    return _overlay(img, layer, blur=26).convert("RGB")


def _cover_coral() -> Image.Image:
    img = _vgrad([(0, (62, 16, 42)), (0.45, (198, 62, 90)), (0.8, (250, 126, 100)), (1, (255, 194, 148))])
    layer, d = _new_layer()
    d.ellipse((168, 118, 436, 386), fill=(255, 214, 168, 190))
    img = _overlay(img, layer, blur=64)
    layer, d = _new_layer()
    d.ellipse((212, 162, 392, 342), fill=(255, 224, 182, 245))
    img = _overlay(img, layer, blur=1.5)
    layer, d = _new_layer()
    for i, y in enumerate((420, 452, 484, 516)):
        d.arc((-200, y, 800, y + 250), start=205, end=335, fill=(255, 226, 206, 130 - i * 18), width=4)
    return _overlay(img, layer, blur=0.8).convert("RGB")


def _cover_turquoise() -> Image.Image:
    img = _vgrad([(0, (6, 40, 42)), (0.5, (10, 106, 102)), (0.85, (40, 170, 152)), (1, (142, 220, 186))])
    layer, d = _new_layer()
    d.ellipse((40, 40, 372, 372), fill=(186, 242, 214, 66))
    img = _overlay(img, layer, blur=14)
    layer, d = _new_layer()
    d.ellipse((300, 248, 668, 616), outline=(232, 250, 232, 96), width=44)
    img = _overlay(img, layer, blur=1)
    layer, d = _new_layer()
    d.ellipse((120, 372, 216, 468), fill=(232, 250, 232, 180))
    d.polygon([(0, 520), (600, 460), (600, 600), (0, 600)], fill=(6, 54, 54, 130))
    return _overlay(img, layer, blur=2).convert("RGB")


_COVER_BUILDERS = {
    "amber": _cover_amber, "jade": _cover_jade, "violet": _cover_violet,
    "mist": _cover_mist, "coral": _cover_coral, "turquoise": _cover_turquoise,
}


# ────────────────────────── 音频合成 ──────────────────────────

def synth_audio(path: Path, track: dict) -> None:
    """合成一段 16 秒的和弦/琶音片段（占位音频，非版权音乐）。"""
    bpm = track["bpm"]
    beat = 60.0 / bpm
    chords = track["chords"]
    n = int(AUDIO_RATE * AUDIO_SECONDS)
    amp = 21000 if track["texture"] == "pad" else 19000
    frames = bytearray()
    pack = struct.Struct("<h").pack
    for i in range(n):
        t = i / AUDIO_RATE
        if track["texture"] == "pad":
            chord = chords[int(t / (beat * 4)) % len(chords)]
            value = sum(math.sin(2 * math.pi * f * t + 0.4 * k) for k, f in enumerate(chord)) / len(chord)
            lfo = 0.82 + 0.18 * math.sin(2 * math.pi * 0.18 * t)
        else:
            step = beat / 2
            chord = chords[int(t / (step * 4)) % len(chords)]
            note = chord[int(t / step) % len(chord)]
            if int(t / step) % 8 == 7:
                note *= 2
            value = math.sin(2 * math.pi * note * t) * math.exp(-5.5 * ((t / step) % 1))
            lfo = 1.0
        edge = min(1.0, t / 0.4) * min(1.0, (AUDIO_SECONDS - t) / 1.0)
        frames += pack(int(max(-1.0, min(1.0, value * lfo * edge * 0.8)) * amp))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(AUDIO_RATE)
        wav.writeframes(bytes(frames))


def ensure_assets(force: bool = False) -> None:
    """生成全部封面与示例音频（已存在则跳过）。"""
    COVER_DIR.mkdir(parents=True, exist_ok=True)
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    for track in TRACKS:
        slug = track["slug"]
        cover_path = COVER_DIR / f"{slug}.png"
        audio_path = AUDIO_DIR / f"{slug}.wav"
        if force or not cover_path.exists():
            _COVER_BUILDERS[slug]().save(cover_path, optimize=True)
        if force or not audio_path.exists():
            synth_audio(audio_path, track)
