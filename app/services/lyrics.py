"""歌词服务：读取带时间戳的歌词（内嵌 LRC 或同目录 .lrc），供「歌词」页逐行同步。

- 内嵌歌词容器与 song_analysis 一致：ID3 USLT（MP3 / WAV / AIFF …）、MP4 ©lyr、
  Vorbis LYRICS（FLAC / OGG / Opus）、ASF WM/Lyrics；
- 也读取音频同目录、同文件名的 `.lrc` 文件（优先；UTF-8 / GB18030 自动识别）；
- 解析 `[mm:ss.xx]` / `[mm:ss:xx]` / `[mm:ss]`，一行多个时间戳（副歌复用）展开成多行；
- 没有任何时间戳时返回 synced=False 的纯文本歌词，前端按每行约 4 秒估算推进。
"""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import unquote

import mutagen

from ..core import config

MAX_LINES = 300

# [00:09.960] / [00:09:96] / [01:02]
_LRC_TIME = re.compile(r"\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]")
_META_TAG = re.compile(r"^\[[a-zA-Z#]+:.*\]$")

# 歌词样式预设（歌词页「样式」网格；外观由 desktop.css 的 [data-style="…"] 规则实现）
STYLES: list[dict] = [
    {"id": "liuguang", "name": "流光", "glyph": "光", "desc": "默认：当前句高亮，带柔和光晕，其余歌词退到后方"},
    {"id": "yingse", "name": "映色", "glyph": "色", "desc": "当前句取封面主题色，随每首歌的封面变化"},
    {"id": "dazi", "name": "大字", "glyph": "大", "desc": "当前句放大加粗，适合投影或远距离观看"},
    {"id": "fuguang", "name": "浮光", "glyph": "浮", "desc": "当前句上浮，其余歌词轻微虚化，像景深"},
    {"id": "mowen", "name": "墨文", "glyph": "墨", "desc": "衬线字体与舒展字距，留白更多"},
    {"id": "huaji", "name": "划记", "glyph": "记", "desc": "当前句铺一层强调色底，像荧光记号笔"},
    {"id": "yuye", "name": "雨夜", "glyph": "夜", "desc": "细字宽距、低饱和，安静的夜间氛围"},
    {"id": "jijian", "name": "极简", "glyph": "简", "desc": "等宽字体，只显示当前句与下一句"},
]


def _audio_path(track: dict) -> Path | None:
    """把曲目里保存的访问地址还原成本机文件路径（/static/… 或 /media/…）。"""
    url = str(track.get("audio") or "")
    path = unquote(url.split("?", 1)[0])
    if path.startswith("/static/"):
        return config.STATIC_DIR / path[len("/static/"):]
    if path.startswith("/media/"):
        return config.MUSIC_DIR / path[len("/media/"):]
    return None


def _embedded_raw(path: Path) -> str:
    """读取音频容器里的原始歌词文本（保留 LRC 时间戳），读不到返回空串。"""
    try:
        raw = mutagen.File(str(path), easy=False)
    except Exception:  # noqa: BLE001 —— 读不到歌词不影响页面
        return ""
    if raw is None:
        return ""
    tags = getattr(raw, "tags", None)
    if tags is None:
        return ""
    kind = type(raw).__name__
    text = ""
    try:
        if hasattr(tags, "getall"):  # ID3
            frames = tags.getall("USLT")
            if frames:
                text = str(getattr(frames[0], "text", "") or "")
            if not text:
                text = str(tags.get("lyrics", "") or "")
        elif kind == "MP4":
            value = tags.get("\xa9lyr")
            if value:
                text = str(value[0])
        elif kind == "ASF":
            value = tags.get("WM/Lyrics") or tags.get("Lyrics")
            if value:
                text = str(value[0] if isinstance(value, (list, tuple)) else value)
        else:  # Vorbis Comment / APEv2
            for key in ("lyrics", "LYRICS", "syncedlyrics", "SYNCEDLYRICS", "unsyncedlyrics", "UNSYNCEDLYRICS"):
                value = tags.get(key)
                if value:
                    text = str(value[0] if isinstance(value, (list, tuple)) else value)
                    break
    except Exception:  # noqa: BLE001
        return ""
    return text or ""


def _read_text_file(path: Path) -> str:
    """按常见编码读取 .lrc 文本（UTF-8 BOM / UTF-8 / GB18030）。"""
    data = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="ignore")


def _stamp_seconds(match: re.Match) -> float:
    minutes = int(match.group(1))
    seconds = int(match.group(2))
    frac = match.group(3)
    if frac:
        millis = int(frac.ljust(3, "0")[:3]) / 1000.0
    else:
        millis = 0.0
    return round(minutes * 60 + seconds + millis, 3)


def parse_lrc(text: str) -> dict:
    """把 LRC / 纯文本歌词解析成 {"lines": [{"t": 秒或 None, "text": …}], "synced": bool}。"""
    timed: list[tuple[float, str]] = []
    plain: list[str] = []
    normalized = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    for raw_line in normalized.split("\n"):
        line = raw_line.strip()
        if not line:
            continue
        times: list[float] = []
        pos = 0
        while True:
            m = _LRC_TIME.match(line, pos)
            if not m:
                break
            times.append(_stamp_seconds(m))
            pos = m.end()
        if times:
            content = _LRC_TIME.sub("", line[pos:]).strip()
            if content:
                timed.extend((t, content) for t in times)
            # 空文本的时间戳是间奏占位，跳过
            continue
        if _META_TAG.match(line):
            continue
        plain.append(line)

    if timed:
        timed.sort(key=lambda item: (item[0], item[1]))
        lines: list[dict] = []
        last: tuple[float, str] | None = None
        for t, content in timed:
            if last is not None and abs(last[0] - t) < 1e-6 and last[1] == content:
                continue
            last = (t, content)
            lines.append({"t": t, "text": content})
            if len(lines) >= MAX_LINES:
                break
        return {"lines": lines, "synced": True}

    return {"lines": [{"t": None, "text": line} for line in plain[:MAX_LINES]], "synced": False}


def get_lyrics(track: dict) -> dict:
    """读取一首歌的歌词：同目录 .lrc 优先，其次音频内嵌歌词；都没有时返回空列表。"""
    path = _audio_path(track)
    if path and path.exists():
        sidecar = path.with_suffix(".lrc")
        if sidecar.exists():
            parsed = parse_lrc(_read_text_file(sidecar))
            if parsed["lines"]:
                return {"source": "sidecar", "lines": parsed["lines"], "synced": parsed["synced"]}
        raw = _embedded_raw(path)
        if raw.strip():
            parsed = parse_lrc(raw)
            if parsed["lines"]:
                return {"source": "embedded", "lines": parsed["lines"], "synced": parsed["synced"]}
    return {"source": "none", "lines": [], "synced": False}
