"""AI 歌词翻译：把整首歌词逐句翻译成目标语言，供全屏歌词舞台作为随歌字幕显示。

- 复用「歌曲分析」保存的同一套 OpenAI 兼容接口（data/ai_config.json / .env）；
- 重复的句子（副歌、多时间戳展开的行）只送一次模型，结果按原顺序映射回每一句；
- 模型必须返回与输入等长的 JSON 译文数组，行数不一致视为失败，不硬凑；
- 与歌曲分析不同，翻译没有本地规则可降级：未配置接口、调用失败都如实报错，不编造译文；
- 成功结果按 (曲目, 目标语言) 缓存在 SQLite（签名随歌词文本变化自动失效）。
"""
from __future__ import annotations

import hashlib
import json
import re

from ..core import config, database
from . import lyrics

LANGUAGES: dict[str, dict[str, str]] = {
    "zh": {"label": "中文", "prompt": "简体中文"},
    "en": {"label": "English", "prompt": "English"},
    "ja": {"label": "日本語", "prompt": "日本語"},
    "ko": {"label": "한국어", "prompt": "한국어"},
}
DEFAULT_LANG = "zh"
MAX_BATCH = 40  # 每次请求最多翻译的「去重后」句子数
MAX_LINE_CHARS = 200

SYSTEM_PROMPT = (
    "你是专业的歌词翻译。把用户给出的每一句歌词逐句翻译成目标语言，只输出严格的 JSON："
    '{"translations":["第 1 句译文","第 2 句译文", ...]}。'
    "要求：translations 数组的长度必须与输入句子数完全一致，顺序一一对应；"
    "每句只译一遍，不合并、不拆分、不增删句子，也不要照抄原文；"
    "译文自然、口语化，适合作为随歌字幕阅读；人名、地名等专有名词保留原文或使用通用译名；"
    "不要输出 JSON 以外的任何内容。"
)


class TranslateError(Exception):
    """翻译失败的统一错误：code 供前端判断（未配置时弹出配置面板）。"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def public_languages() -> list[dict[str, str]]:
    """前端语言下拉框的选项。"""
    return [{"code": code, "label": meta["label"]} for code, meta in LANGUAGES.items()]


def detect_language(texts: list[str]) -> str:
    """按字符分布粗判歌词语种：ja / ko / en / zh，判断不出返回空串。"""
    joined = "\n".join(texts)
    kana = len(re.findall(r"[\u3040-\u30ff]", joined))
    hangul = len(re.findall(r"[\uac00-\ud7af]", joined))
    han = len(re.findall(r"[\u4e00-\u9fff]", joined))
    latin = len(re.findall(r"[A-Za-z]", joined))
    if hangul >= 4 and hangul * 2 >= han:
        return "ko"
    if kana >= 4 and kana * 2 >= han:
        return "ja"
    if latin > (han + kana + hangul) * 1.5 and latin > 20:
        return "en"
    if han >= 4:
        return "zh"
    return ""


def default_target(source_lang: str) -> str:
    """默认译入语：中文歌默认译成英文，其余默认译成中文。"""
    return "en" if source_lang == "zh" else DEFAULT_LANG


def signature_of(texts: list[str]) -> str:
    """歌词文本指纹：歌词变了，旧缓存自动失效。"""
    unique = list(dict.fromkeys(texts))
    payload = json.dumps(unique, ensure_ascii=False)
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:16]


def _normalize_lang(lang: str) -> str:
    code = str(lang or "").strip().lower()
    if code not in LANGUAGES:
        raise TranslateError("bad_lang", "不支持的目标语言")
    return code


# ────────────────────────── 大模型调用 ──────────────────────────

def _extract_json(text: str):
    text = (text or "").strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.S)
    if fenced:
        text = fenced.group(1).strip()
    starts = [i for i in (text.find("{"), text.find("[")) if i != -1]
    if not starts:
        raise ValueError("model did not return JSON")
    start = min(starts)
    end = max(text.rfind("}"), text.rfind("]"))
    if end <= start:
        raise ValueError("model did not return JSON")
    return json.loads(text[start : end + 1])


def _parse_translations(content: str, expected: int) -> list[str]:
    """从模型输出里取出译文数组，并严格校验行数。"""
    data = _extract_json(content)
    if isinstance(data, dict):
        for key in ("translations", "lines", "result", "items"):
            if key in data:
                data = data[key]
                break
        else:
            if data and all(str(k).lstrip("-").isdigit() for k in data):
                data = [data[k] for k in sorted(data, key=lambda x: int(x))]
    if not isinstance(data, list):
        raise ValueError("translations is not a list")
    out: list[str] = []
    for item in data:
        if isinstance(item, dict):
            value = next((v for v in item.values() if isinstance(v, str)), "")
        else:
            value = item
        text = re.sub(r"\s+", " ", str(value if value is not None else "")).strip()
        out.append(text[:MAX_LINE_CHARS])
    if len(out) != expected:
        raise ValueError(f"expected {expected} lines, got {len(out)}")
    if any(not line for line in out):
        raise ValueError("empty translation line")
    return out


def _call_llm(batch: list[str], target: str, settings: dict) -> list[str]:
    """调用 OpenAI 兼容的 /chat/completions，返回与 batch 等长的译文列表。

    DeepSeek 官方接口（默认接入方）额外带两个参数：
    - `thinking: {"type": "disabled"}`：关闭思考模式，字幕翻译更快、更省 token（思考模式下 temperature 不生效）；
    - `response_format: {"type": "json_object"}`：JSON 输出模式，配合提示词里的 JSON 字样保证返回可解析。
    其它 OpenAI 兼容服务不加这两个字段，保持最大兼容。
    """
    import httpx

    payload: dict = {
        "model": settings["model"],
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": json.dumps({"target_language": target, "lines": batch}, ensure_ascii=False),
            },
        ],
    }
    if config.is_deepseek(settings.get("base_url")):
        payload["thinking"] = {"type": "disabled"}
        payload["response_format"] = {"type": "json_object"}
    resp = httpx.post(
        f"{settings['base_url']}/chat/completions",
        headers={
            "Authorization": f"Bearer {settings['api_key']}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=90,
    )
    resp.raise_for_status()
    try:
        content = resp.json()["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise ValueError("大模型返回格式不完整") from exc
    if not isinstance(content, str) or not content.strip():
        raise ValueError("大模型没有返回译文内容")
    return _parse_translations(content, len(batch))


# ────────────────────────── 缓存（SQLite lyrics_translations） ──────────────────────────

def _save_cache(track_id: int, lang: str, engine: str, model: str, signature: str, data: dict) -> str:
    with database.get_conn() as conn:
        conn.execute(
            """
            INSERT INTO lyrics_translations(track_id, lang, engine, model, signature, result, created_at)
            VALUES (?, ?, ?, ?, ?, ?, datetime('now', 'localtime'))
            ON CONFLICT(track_id, lang) DO UPDATE SET
                engine = excluded.engine,
                model = excluded.model,
                signature = excluded.signature,
                result = excluded.result,
                created_at = excluded.created_at
            """,
            (track_id, lang, engine, model, signature, json.dumps(data, ensure_ascii=False)),
        )
        row = conn.execute(
            "SELECT created_at FROM lyrics_translations WHERE track_id = ? AND lang = ?",
            (track_id, lang),
        ).fetchone()
    return row["created_at"] if row else ""


def get_cached(track_id: int, lang: str, texts: list[str] | None = None) -> dict | None:
    """读取缓存译文；传 texts 时校验歌词指纹，不一致视为过期。"""
    with database.get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM lyrics_translations WHERE track_id = ? AND lang = ?",
            (track_id, lang),
        ).fetchone()
    if not row:
        return None
    if texts is not None and row["signature"] != signature_of(texts):
        return None
    if lang not in LANGUAGES:
        return None
    try:
        data = json.loads(row["result"])
    except ValueError:
        return None
    translations = data.get("translations") if isinstance(data, dict) else None
    if not isinstance(translations, list):
        return None
    if texts is not None and len(translations) != len(texts):
        return None
    return {
        "track_id": row["track_id"],
        "lang": lang,
        "langLabel": LANGUAGES[lang]["label"],
        "translations": [str(x) for x in translations],
        "lines": len(translations),
        "engine": row["engine"],
        "model": row["model"],
        "created_at": row["created_at"],
        "cached": True,
    }


def cached_all(track_id: int, texts: list[str]) -> dict[str, dict]:
    """某首歌全部语种的有效缓存译文：{lang: {lang, langLabel, translations, model}}。"""
    out: dict[str, dict] = {}
    for code in LANGUAGES:
        hit = get_cached(track_id, code, texts)
        if hit:
            out[code] = {
                "lang": hit["lang"],
                "langLabel": hit["langLabel"],
                "translations": hit["translations"],
                "model": hit["model"],
            }
    return out


# ────────────────────────── 对外入口 ──────────────────────────

def translate(track: dict, *, lang: str = DEFAULT_LANG, force: bool = False, save: bool = True) -> dict:
    """把一首歌的歌词逐句翻译成 lang；有效缓存直接复用，否则调用大模型。"""
    code = _normalize_lang(lang)
    data = lyrics.get_lyrics(track)
    lines = data.get("lines") or []
    if not lines:
        raise TranslateError("no_lyrics", "这首歌还没有歌词，无法翻译")
    texts = [str(line["text"]) for line in lines]
    signature = signature_of(texts)
    source_lang = detect_language(texts)

    cached = get_cached(track["id"], code, texts)
    if cached and not force:
        cached["sourceLang"] = source_lang
        return cached

    settings = config.get_ai_settings()
    if not settings["enabled"]:
        raise TranslateError("not_configured", "还没有配置 AI 接口：填写 Base URL、模型与 API Key 后即可翻译。")

    # 重复句（副歌、多时间戳展开）只翻一次，再按原顺序映射回去
    unique = list(dict.fromkeys(texts))
    target = LANGUAGES[code]["prompt"]
    translated: list[str] = []
    try:
        for start in range(0, len(unique), MAX_BATCH):
            batch = unique[start : start + MAX_BATCH]
            try:
                translated.extend(_call_llm(batch, target, settings))
            except ValueError:
                # 行数对不上 / JSON 残缺：重试一次，仍失败则如实报错
                translated.extend(_call_llm(batch, target, settings))
    except TranslateError:
        raise
    except Exception as exc:  # noqa: BLE001 —— 网络、超时、结构不合法统一转成可读错误
        raise TranslateError("llm_unavailable", f"大模型接口调用失败：{exc}") from exc
    if len(translated) != len(unique):
        raise TranslateError("llm_unavailable", "大模型返回的译文行数与歌词不一致")

    mapping = dict(zip(unique, translated))
    translations = [mapping[text] for text in texts]
    created_at = ""
    if save:
        created_at = _save_cache(
            track["id"], code, "llm", settings["model"], signature, {"translations": translations}
        )
    return {
        "track_id": track["id"],
        "lang": code,
        "langLabel": LANGUAGES[code]["label"],
        "translations": translations,
        "lines": len(translations),
        "engine": "llm",
        "model": settings["model"],
        "signature": signature,
        "created_at": created_at,
        "cached": False,
        "sourceLang": source_lang,
    }
