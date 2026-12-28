"""AI 歌曲分析：曲目特征 → 结构化解读。

两级策略：
1. 配置了 OpenAI 兼容接口（页面「API 设置」保存到 data/ai_config.json，或 .env 里的
   MONET_AI_BASE_URL / MONET_AI_API_KEY / MONET_AI_MODEL）时，调用大模型，返回经 Pydantic
   校验的结构化分析：风格、情绪、能量、主题、歌词解读、编曲听感、适合场景、亮点、风格参考；
2. 未配置、超时或返回不合法时，自动降级为本地规则分析：只依据元数据、BPM 与内嵌歌词的
   表层统计（行数、语种、重复句、感叹/疑问），不做语义编造，离线也能演示。
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from urllib.parse import unquote

import mutagen
from pydantic import BaseModel, Field

from ..core import config, database
from . import library

MAX_LYRICS_CHARS = 2400
LOCAL_MODEL = "本地规则引擎"
LRC_TIME = re.compile(r"\[\d{1,2}:\d{1,3}(?:[.:]\d{1,3})?\]")


class SongAnalysis(BaseModel):
    """歌曲分析结果（大模型输出与本地规则输出共用同一份结构）。"""

    summary: str = Field(min_length=4, max_length=120)
    style: str = Field(min_length=1, max_length=24)
    mood: str = Field(min_length=1, max_length=24)
    energy: int = Field(ge=1, le=10)
    themes: list[str] = Field(min_length=1, max_length=8)
    lyrics: str = Field(default="", max_length=360)
    sound: str = Field(default="", max_length=360)
    scenes: list[str] = Field(default_factory=list, max_length=6)
    highlights: list[str] = Field(default_factory=list, max_length=5)
    references: list[str] = Field(default_factory=list, max_length=4)


# ────────────────────────── 特征采集 ──────────────────────────

def _audio_path(track: dict) -> Path | None:
    """把曲目里保存的访问地址还原成本机文件路径（/static/… 或 /media/…）。"""
    url = str(track.get("audio") or "")
    path = unquote(url.split("?", 1)[0])
    if path.startswith("/static/"):
        return config.STATIC_DIR / path[len("/static/"):]
    if path.startswith("/media/"):
        return config.MUSIC_DIR / path[len("/media/"):]
    return None


def _strip_lrc(text: str) -> str:
    """去掉 LRC 时间戳与空行，保留纯歌词文本。"""
    lines: list[str] = []
    for raw in str(text).replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = LRC_TIME.sub("", raw).strip()
        if not line:
            continue
        if re.fullmatch(r"[《\[（(]?\s*(END|end|完)\s*[》\]）)]?", line):
            continue
        lines.append(line)
    return "\n".join(lines)


def read_lyrics(track: dict) -> str:
    """读取音频内嵌歌词：ID3 USLT / Vorbis LYRICS / MP4 ©lyr / ASF WM/Lyrics，失败返回空串。"""
    path = _audio_path(track)
    if not path or not path.exists():
        return ""
    try:
        raw = mutagen.File(str(path), easy=False)
    except Exception:  # noqa: BLE001 —— 读不到歌词不影响分析
        return ""
    if raw is None:
        return ""
    tags = getattr(raw, "tags", None)
    if tags is None:
        return ""
    kind = type(raw).__name__
    text = ""
    try:
        if hasattr(tags, "getall"):  # ID3（MP3 / WAV / AIFF / AAC / DSF / TTA）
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
        else:  # Vorbis Comment（FLAC / OGG / Opus）/ APEv2（APE / WV / MPC / TTA）
            for key in ("lyrics", "LYRICS", "unsyncedlyrics", "UNSYNCEDLYRICS", "syncedlyrics"):
                value = tags.get(key)
                if value:
                    text = str(value[0] if isinstance(value, (list, tuple)) else value)
                    break
    except Exception:  # noqa: BLE001
        return ""
    return _strip_lrc(text)[:MAX_LYRICS_CHARS]


def _lyric_language(lyrics: str) -> str:
    """按字符分布粗判歌词语种（只做表层统计，用于本地规则模式）。"""
    if not lyrics:
        return ""
    kana = len(re.findall(r"[\u3040-\u30ff]", lyrics))
    han = len(re.findall(r"[\u4e00-\u9fff]", lyrics))
    latin = len(re.findall(r"[A-Za-z]", lyrics))
    if kana >= 4 and kana * 2 >= han:
        return "日文"
    if latin > (han + kana) * 1.5 and latin > 20:
        return "英文"
    if han >= 4:
        return "中文"
    return ""


def collect_features(track: dict) -> dict:
    """整理送给分析器的曲目特征（元数据 + BPM + 内嵌歌词）。"""
    lyrics = read_lyrics(track)
    lines = [line for line in lyrics.splitlines() if line.strip()]
    return {
        "track_id": track["id"],
        "title": track["title"],
        "artist": track["artist"],
        "album": track.get("album") or "",
        "genre": (track.get("genre") or "").strip(),
        "bpm": int(track.get("bpm") or 0),
        "duration_sec": int(track.get("duration_sec") or 0),
        "moods": list(track.get("moods") or []),
        "lyrics": lyrics,
        "has_lyrics": bool(lines),
        "lyrics_lines": len(lines),
        "lyrics_chars": len("".join(lines)),
    }


def signature_of(features: dict) -> str:
    """曲目特征指纹：曲目信息或歌词变化后，旧的分析缓存自动失效。"""
    payload = json.dumps(
        {
            "title": features["title"],
            "artist": features["artist"],
            "album": features["album"],
            "genre": features["genre"],
            "bpm": features["bpm"],
            "duration_sec": features["duration_sec"],
            "moods": features["moods"],
            "lyrics": hashlib.sha1(features["lyrics"].encode("utf-8")).hexdigest()[:16],
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:16]


# ────────────────────────── 本地规则分析 ──────────────────────────

def _tempo_word(bpm: int) -> str:
    if not bpm:
        return "节奏未标注"
    if bpm < 70:
        return "慢板"
    if bpm < 90:
        return "行板"
    if bpm < 110:
        return "中板"
    if bpm < 130:
        return "中快板"
    return "快板"


def _energy_of(bpm: int) -> int:
    if bpm <= 0:
        return 5  # 未知时取中性值
    if bpm < 70:
        return 3
    if bpm < 90:
        return 4
    if bpm < 110:
        return 6
    if bpm < 130:
        return 7
    if bpm < 150:
        return 8
    return 9


def _mmss(seconds: int) -> str:
    seconds = max(0, int(seconds or 0))
    return f"{seconds // 60}:{seconds % 60:02d}"


def _scenes_of(moods: list[str], bpm: int) -> list[str]:
    scenes: list[str] = []

    def add(text: str) -> None:
        if text not in scenes:
            scenes.append(text)

    joined = " ".join(moods)
    if any(k in joined for k in ("夜晚", "治愈", "放松", "氛围")):
        add("夜晚独处")
        add("睡前放松")
    if "专注" in joined or "氛围" in joined:
        add("专注阅读")
    if bpm >= 115 or any(k in joined for k in ("活力", "动感", "通勤")):
        add("运动通勤")
    if not scenes:
        add("日常聆听")
    return scenes[:3]


def local_analysis(features: dict) -> dict:
    """本地规则分析：只依据元数据、BPM 与歌词表层统计，不做语义编造。"""
    title = features["title"]
    bpm = features["bpm"]
    genre = features["genre"]
    moods = features["moods"]
    tempo = _tempo_word(bpm)
    energy = _energy_of(bpm)
    mood = moods[0] if moods else ("舒缓" if bpm < 80 else "平稳" if bpm < 115 else "明快")
    known_genre = bool(genre) and genre not in ("未分类", "未知", "Unknown", "unknown")
    style = genre if known_genre else f"未标注流派 · {tempo}"
    scenes = _scenes_of(moods, bpm)
    lyrics = features["lyrics"]

    lang = _lyric_language(lyrics)
    themes: list[str] = []
    for item in [*moods[:3], tempo]:
        if item and item not in themes:
            themes.append(item)
    if lang:
        themes.append(f"{lang}歌词")
    if not themes:
        themes.append("待补充标签")
    themes = themes[:8]

    lines = [line for line in lyrics.splitlines() if line.strip()]
    if lines:
        counts: dict[str, int] = {}
        for line in lines:
            counts[line] = counts.get(line, 0) + 1
        repeated = sum(1 for n in counts.values() if n >= 2)
        exclaim = sum(1 for line in lines if "！" in line or "!" in line)
        question = sum(1 for line in lines if "？" in line or "?" in line)
        lyric_reading = (
            f"检测到内嵌歌词 {len(lines)} 行（{lang or '未判定语种'}），"
            f"其中 {repeated} 句重复出现、{exclaim} 处感叹句、{question} 处疑问句。"
            "本地规则模式只做表层统计；接入大模型 API 后可解读歌词意象与主题。"
        )
    elif features["has_lyrics"]:
        lyric_reading = "音频内嵌歌词较短，暂无可统计内容；接入大模型 API 后可进一步解读。"
    else:
        lyric_reading = "音频文件未内嵌歌词，无法进行歌词解读；接入大模型 API 后可结合元数据做综合判断。"

    sound = (
        f"{bpm} BPM，属{tempo}；时长 {_mmss(features['duration_sec'])}"
        + (f"，流派标注为「{genre}」" if known_genre else "，未标注流派")
        + (f"，氛围标签「{' / '.join(moods)}」" if moods else "，暂无氛围标签")
        + "。本地规则模式不做编曲分析；接入大模型 API 后可解读配器、结构与听感。"
    )
    highlights = [f"节奏 {bpm} BPM · {tempo}" if bpm else "节奏未标注"]
    highlights.append(f"时长 {_mmss(features['duration_sec'])}")
    if lines:
        highlights.append(f"内嵌歌词 {len(lines)} 行（{lang or '未判定语种'}）")
    if moods:
        highlights.append(f"氛围标签：{' / '.join(moods)}")

    summary = (
        f"《{title}》是一首 {bpm} BPM 的{tempo}作品，氛围偏「{mood}」，适合{scenes[0]}。"
        if bpm
        else f"《{title}》的节奏信息未标注，氛围偏「{mood}」，适合{scenes[0]}。"
    )
    payload = {
        "summary": summary[:120],
        "style": style[:24],
        "mood": mood[:24],
        "energy": max(1, min(10, energy)),
        "themes": themes,
        "lyrics": lyric_reading,
        "sound": sound,
        "scenes": scenes,
        "highlights": highlights[:5],
        "references": [],
    }
    return SongAnalysis.model_validate(_coerce(payload)).model_dump()



# ────────────────────────── 大模型分析 ──────────────────────────

SYSTEM_PROMPT = (
    "你是音乐分析编辑。根据给定的歌曲元数据、BPM 与歌词，输出严格的 JSON："
    '{"summary":"一句话总评(不超过60字)","style":"风格(不超过12字)","mood":"情绪(不超过12字)",'
    '"energy":1到10的整数,"themes":["主题标签",3到6个,每个不超过8字],"lyrics":"歌词解读(不超过140字,没有歌词时说明)",'
    '"sound":"编曲与听感(不超过140字)","scenes":["适合场景",2到4个],"highlights":["亮点",2到4条],'
    '"references":["风格参考",1到3个]}。'
    "只依据给定资料作答，资料不足时明确说明；不要编造发行时间、奖项、销量、榜单等未提供的事实。"
    "不要输出 JSON 以外的任何内容。"
)


def _extract_json(text: str) -> dict:
    text = (text or "").strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fenced:
        text = fenced.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("model did not return JSON")
    return json.loads(text[start : end + 1])


def _as_text(value, limit: int) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        value = "、".join(str(v) for v in value if v is not None)
    return re.sub(r"\s+", " ", str(value)).strip()[:limit]


def _as_list(value, limit: int, item_limit: int = 16) -> list[str]:
    if isinstance(value, str):
        value = [part for part in re.split(r"[、,，/;；\n]+", value) if part.strip()]
    if not isinstance(value, (list, tuple)):
        return []
    out: list[str] = []
    for item in value:
        text = _as_text(item, item_limit)
        if text and text not in out:
            out.append(text)
        if len(out) >= limit:
            break
    return out


def _coerce(data: dict) -> dict:
    """宽松清洗大模型返回的字段（截断超长文本、夹紧能量值），再用 SongAnalysis 严格校验。"""
    if not isinstance(data, dict):
        raise ValueError("analysis payload is not an object")
    try:
        energy = int(round(float(data.get("energy", 5))))
    except (TypeError, ValueError):
        energy = 5
    themes = _as_list(data.get("themes"), 8, 14)
    summary = _as_text(data.get("summary"), 120)
    if not summary:
        raise ValueError("summary is required")
    if not themes:
        themes = [_as_text(data.get("mood"), 14) or "未标注"]
    return {
        "summary": summary,
        "style": _as_text(data.get("style"), 24) or "未分类",
        "mood": _as_text(data.get("mood"), 24) or "平静",
        "energy": max(1, min(10, energy)),
        "themes": themes,
        "lyrics": _as_text(data.get("lyrics"), 360),
        "sound": _as_text(data.get("sound"), 360),
        "scenes": _as_list(data.get("scenes"), 6, 14),
        "highlights": _as_list(data.get("highlights"), 5, 30),
        "references": _as_list(data.get("references"), 4, 28),
    }


def _user_prompt(features: dict) -> str:
    payload = {
        "歌名": features["title"],
        "艺人": features["artist"],
        "专辑": features["album"],
        "流派标签": features["genre"] or "未标注",
        "BPM": features["bpm"] or "未标注",
        "时长秒": features["duration_sec"],
        "氛围标签": features["moods"],
        "是否内嵌歌词": features["has_lyrics"],
        "歌词": features["lyrics"][:MAX_LYRICS_CHARS] if features["has_lyrics"] else "",
    }
    return json.dumps(payload, ensure_ascii=False)


def _call_llm(features: dict, settings: dict) -> dict:
    """调用 OpenAI 兼容的 /chat/completions 接口，返回解析出的 JSON 对象。"""
    import httpx

    payload: dict = {
        "model": settings["model"],
        "temperature": 0.4,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": _user_prompt(features)},
        ],
    }
    if config.is_deepseek(settings.get("base_url")):
        # DeepSeek 官方接口：关闭思考模式（更快更省）、开启 JSON 输出模式
        payload["thinking"] = {"type": "disabled"}
        payload["response_format"] = {"type": "json_object"}
    resp = httpx.post(
        f"{settings['base_url']}/chat/completions",
        headers={
            "Authorization": f"Bearer {settings['api_key']}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=40,
    )
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"]
    return _extract_json(content)


# ────────────────────────── 缓存（SQLite track_analyses） ──────────────────────────

def _save_cache(track_id: int, engine: str, model: str, signature: str, data: dict) -> str:
    with database.get_conn() as conn:
        conn.execute(
            """
            INSERT INTO track_analyses(track_id, engine, model, signature, result, created_at)
            VALUES (?, ?, ?, ?, ?, datetime('now', 'localtime'))
            ON CONFLICT(track_id) DO UPDATE SET
                engine = excluded.engine,
                model = excluded.model,
                signature = excluded.signature,
                result = excluded.result,
                created_at = excluded.created_at
            """,
            (track_id, engine, model, signature, json.dumps(data, ensure_ascii=False)),
        )
        row = conn.execute(
            "SELECT created_at FROM track_analyses WHERE track_id = ?", (track_id,)
        ).fetchone()
    return row["created_at"] if row else ""


def get_cached(track_id: int, signature: str | None = None) -> dict | None:
    """读取缓存的分析结果；传入 signature 且与缓存不一致时视为过期。"""
    with database.get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM track_analyses WHERE track_id = ?", (track_id,)
        ).fetchone()
    if not row:
        return None
    if signature is not None and row["signature"] != signature:
        return None
    try:
        data = json.loads(row["result"])
    except ValueError:
        return None
    return {
        **data,
        "track_id": row["track_id"],
        "engine": row["engine"],
        "model": row["model"],
        "signature": row["signature"],
        "created_at": row["created_at"],
        "cached": True,
        "fallback_reason": "",
    }


# ────────────────────────── 对外入口 ──────────────────────────

def analyze_track(track: dict, *, use_api: bool = True, save: bool = True) -> dict:
    """分析一首歌：配置了 API 且 use_api 时调用大模型，否则/失败时走本地规则。"""
    features = collect_features(track)
    signature = signature_of(features)
    settings = config.get_ai_settings()
    engine, model, fallback = "local", LOCAL_MODEL, ""
    data: dict | None = None

    if use_api and settings["enabled"]:
        try:
            raw = _call_llm(features, settings)
            data = SongAnalysis.model_validate(_coerce(raw)).model_dump()
            engine, model = "llm", settings["model"]
        except Exception:  # noqa: BLE001 —— 网络/超时/结构不合法统一降级，保证功能可用
            data = None
            fallback = "llm_unavailable"

    if data is None:
        data = local_analysis(features)

    created_at = ""
    if save:
        created_at = _save_cache(track["id"], engine, model, signature, data)

    return {
        **data,
        "track_id": track["id"],
        "engine": engine,
        "model": model,
        "signature": signature,
        "created_at": created_at,
        "cached": False,
        "fallback_reason": fallback,
        "lyrics_lines": features["lyrics_lines"],
        "lyrics_chars": features["lyrics_chars"],
    }


def analyze(track: dict, *, force: bool = False) -> dict:
    """按钮/接口入口：有效缓存直接复用；配置了 API 时优先调用 API，失败自动降级并写入缓存。"""
    features = collect_features(track)
    signature = signature_of(features)
    cached = get_cached(track["id"], signature)
    api_enabled = config.get_ai_settings()["enabled"]
    if cached and not force and (cached["engine"] == "llm" or not api_enabled):
        cached.setdefault("lyrics_lines", features["lyrics_lines"])
        cached.setdefault("lyrics_chars", features["lyrics_chars"])
        return cached
    return analyze_track(track, use_api=True, save=True)


def preview(track: dict) -> dict:
    """页面首屏：有缓存用缓存；没有就即时算一份本地规则分析（不落库、不调用 API）。"""
    features = collect_features(track)
    signature = signature_of(features)
    cached = get_cached(track["id"], signature)
    if cached:
        cached.setdefault("lyrics_lines", features["lyrics_lines"])
        cached.setdefault("lyrics_chars", features["lyrics_chars"])
        return cached
    data = local_analysis(features)
    return {
        **data,
        "track_id": track["id"],
        "engine": "local",
        "model": LOCAL_MODEL,
        "signature": signature,
        "created_at": "",
        "cached": False,
        "fallback_reason": "",
        "lyrics_lines": features["lyrics_lines"],
        "lyrics_chars": features["lyrics_chars"],
    }


def analysis_for(track_id: int, *, force: bool = False) -> dict | None:
    """按曲目 ID 分析；曲目不存在返回 None。"""
    track = library.get_track(track_id)
    if not track:
        return None
    return analyze(track, force=force)
