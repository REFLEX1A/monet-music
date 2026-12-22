"""AI 电台：自然语言 → 歌单。

两级策略：
1. 配置了 OpenAI 兼容大模型（MONET_AI_BASE_URL / KEY / MODEL）时，调用 LLM 并做 Pydantic 结构化校验；
2. 未配置、超时或返回不合法时，自动降级为本地「氛围标签 + BPM 区间」规则引擎，保证离线可演示。
"""
from __future__ import annotations

import json
import re

from pydantic import BaseModel, Field, ValidationError

from ..core import config
from . import library

# (触发词, 目标氛围标签, BPM 下限, BPM 上限, 场景名)
MOOD_RULES: list[tuple[tuple[str, ...], list[str], int, int, str]] = [
    (("跑", "运动", "健身", "燃", "能量", "冲"), ["活力", "通勤", "夏日"], 95, 135, "夜跑律动"),
    (("学习", "专注", "工作", "写", "代码", "自习", "看书", "刷题"), ["专注", "氛围", "轻快"], 65, 110, "专注心流"),
    (("通勤", "路上", "地铁", "公交", "开车"), ["通勤", "轻快", "活力"], 85, 125, "通勤路上"),
    (("清晨", "早上", "醒来", "早安", "治愈"), ["清晨", "治愈", "原声"], 60, 100, "清晨苏醒"),
    (("海", "夏", "旅行", "公路", "午后", "阳光", "散步"), ["海边", "夏日", "旅途", "午后"], 75, 120, "午后漫游"),
    (("夜", "晚", "睡", "失眠", "放空", "安静", "睡前"), ["夜晚", "氛围", "治愈"], 60, 100, "夜色放空"),
    (("放松", "chill", "休息", "发呆"), ["放松", "治愈", "傍晚"], 65, 105, "松弛时刻"),
]


class AIPick(BaseModel):
    track_id: int
    reason: str = ""


class AIPlaylist(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    intro: str = Field(default="", max_length=120)
    picks: list[AIPick] = Field(min_length=1, max_length=6)


def _match_rule(prompt: str):
    text = prompt.lower()
    for keywords, moods, lo, hi, scene in MOOD_RULES:
        if any(k.lower() in text for k in keywords):
            return keywords, moods, lo, hi, scene
    return ((), ["放松", "轻快"], 70, 120, "随意漫游")


def rule_based(prompt: str, tracks: list[dict]) -> dict:
    """本地规则引擎：氛围标签匹配 3 分、BPM 落入区间 2 分。"""
    keywords, target_moods, lo, hi, scene = _match_rule(prompt)
    scored: list[tuple[float, dict, str]] = []
    for t in tracks:
        hits = [m for m in t["moods"] if m in target_moods]
        score = 3.0 * len(hits)
        if lo <= t["bpm"] <= hi:
            score += 2.0 - abs(t["bpm"] - (lo + hi) / 2) / 100
        if any(k in t["title"] or k in t["genre"] for k in keywords):
            score += 1.0
        if hits:
            reason = f"贴合「{' / '.join(hits)}」的氛围"
        elif lo <= t["bpm"] <= hi:
            reason = f"{t['bpm']} BPM 落在需要的节奏区间"
        else:
            reason = f"{t['genre']} · {t['moods'][0]}，用来换个心情"
        scored.append((score, t, reason))
    scored.sort(key=lambda item: (-item[0], item[1]["id"]))
    picks = scored[:4]
    names = "、".join(t["title"] for _, t, _ in picks[:3])
    return {
        "name": f"{scene}电台",
        "intro": f"听懂了你说的「{prompt}」：挑了 {len(picks)} 首（{names} 等）。",
        "track_ids": [t["id"] for _, t, _ in picks],
        "reasons": {str(t["id"]): reason for _, t, reason in picks},
        "engine": "rules",
    }


def _extract_json(text: str) -> dict:
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fenced:
        text = fenced.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("model did not return JSON")
    return json.loads(text[start : end + 1])


def llm_recommend(prompt: str, tracks: list[dict]) -> dict:
    """调用 OpenAI 兼容接口；任何异常由上层捕获并降级。"""
    import httpx

    catalog = [
        {"id": t["id"], "title": t["title"], "artist": t["artist"], "genre": t["genre"],
         "bpm": t["bpm"], "moods": t["moods"]}
        for t in tracks
    ]
    system = (
        "你是音乐电台的选曲编辑。只能从给定曲库中选 3-4 首，返回严格的 JSON："
        '{"name":"歌单名(≤12字)","intro":"一句话推荐语(≤40字)","picks":[{"track_id":1,"reason":"理由(≤18字)"}]}。'
        "不要输出 JSON 以外的内容。"
    )
    user = f"曲库：{json.dumps(catalog, ensure_ascii=False)}\n用户诉求：{prompt}"
    resp = httpx.post(
        f"{config.AI_BASE_URL}/chat/completions",
        headers={"Authorization": f"Bearer {config.AI_API_KEY}", "Content-Type": "application/json"},
        json={
            "model": config.AI_MODEL,
            "temperature": 0.6,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        },
        timeout=20,
    )
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"]
    data = _extract_json(content)
    playlist = AIPlaylist.model_validate(data)

    valid_ids = {t["id"] for t in tracks}
    picks = [p for p in playlist.picks if p.track_id in valid_ids]
    if not picks:
        raise ValueError("no valid track ids")
    return {
        "name": playlist.name,
        "intro": playlist.intro,
        "track_ids": [p.track_id for p in picks],
        "reasons": {str(p.track_id): p.reason for p in picks},
        "engine": "llm",
    }


def recommend_playlist(prompt: str) -> dict:
    """对外入口：LLM 优先，失败自动降级规则引擎。"""
    prompt = (prompt or "").strip() or "随便来点适合现在听的"
    tracks = library.all_tracks()
    if not tracks:
        return {"name": "空曲库", "intro": "先导入歌曲再来生成歌单。", "track_ids": [], "reasons": {}, "engine": "rules"}
    if config.AI_ENABLED:
        try:
            result = llm_recommend(prompt, tracks)
        except (Exception, ValidationError):  # noqa: BLE001 —— 降级必须兜住所有网络/解析异常
            result = rule_based(prompt, tracks)
            result["fallback_reason"] = "llm_unavailable"
    else:
        result = rule_based(prompt, tracks)
    result["prompt"] = prompt
    return result
