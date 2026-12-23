"""REST API：曲库、取色、播放事件、收藏、周报、歌曲分析（AI）。"""
from __future__ import annotations

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from ..core import config
from ..services import analytics, library, palette, song_analysis, translation, uploads

router = APIRouter()


class PlayIn(BaseModel):
    track_id: int


class AnalyzeIn(BaseModel):
    track_id: int
    force: bool = False


class AIConfigIn(BaseModel):
    base_url: str = Field(default="", max_length=300)
    api_key: str = Field(default="", max_length=300)
    model: str = Field(default="", max_length=120)
    clear: bool = False


class TranslateIn(BaseModel):
    track_id: int
    lang: str = Field(default="zh", max_length=8)
    force: bool = False


def _ai_config_public() -> dict:
    """返回给前端的接口配置：API Key 只返回是否已设置，不回显明文。"""
    s = config.get_ai_settings()
    return {
        "enabled": s["enabled"],
        "base_url": s["base_url"],
        "model": s["model"],
        "has_api_key": bool(s["api_key"]),
        "source": s["source"],
        "provider": "deepseek" if config.is_deepseek(s["base_url"]) else "",
    }


def _cover_abs(track: dict):
    return config.ROOT / track["cover"].lstrip("/")


@router.get("/health")
def health() -> dict:
    settings = config.get_ai_settings()
    return {"status": "ok", "ai_enabled": settings["enabled"], "ai_model": settings["model"]}


@router.get("/tracks")
def list_tracks() -> list[dict]:
    return library.all_tracks()


@router.post("/tracks/upload")
def upload_tracks(files: list[UploadFile] = File(...)) -> dict:
    """上传任意格式音乐（可一次多个文件，单文件 ≤ 300 MB）。

    浏览器能直接播的原样保存；其余由 ffmpeg 解码后无损转成 FLAC。
    逐文件处理、单个失败不影响其他文件；返回每个文件的结果与汇总计数。
    """
    results = []
    for item in files:
        try:
            results.append(uploads.handle_upload(item.filename or "未命名", item.file))
        except Exception as exc:  # noqa: BLE001 —— 单个文件异常不应让整批 500
            results.append({"file": item.filename or "未命名", "status": "failed", "error": f"导入失败：{exc}"})
        finally:
            item.file.close()
    return {
        "results": results,
        "added": sum(1 for r in results if r["status"] == "added"),
        "updated": sum(1 for r in results if r["status"] == "updated"),
        "failed": sum(1 for r in results if r["status"] == "failed"),
    }


@router.get("/tracks/{track_id}/palette")
def track_palette(track_id: int) -> dict:
    track = library.get_track(track_id)
    if not track:
        raise HTTPException(status_code=404, detail="track not found")
    return palette.build_palette(_cover_abs(track))


@router.post("/player/play")
def player_play(body: PlayIn) -> dict:
    if not library.get_track(body.track_id):
        raise HTTPException(status_code=404, detail="track not found")
    library.record_play(body.track_id)
    return {"ok": True}


@router.post("/favorites/{track_id}")
def toggle_favorite(track_id: int) -> dict:
    if not library.get_track(track_id):
        raise HTTPException(status_code=404, detail="track not found")
    return {"favorited": library.toggle_favorite(track_id)}


@router.get("/report/weekly")
def weekly_report() -> dict:
    return analytics.weekly_report()


@router.post("/ai/analyze")
def ai_analyze(body: AnalyzeIn) -> dict:
    """分析一首歌：配置了 API 时调用大模型，否则/失败时降级为本地规则分析，结果写入缓存。"""
    track = library.get_track(body.track_id)
    if not track:
        raise HTTPException(status_code=404, detail="track not found")
    return song_analysis.analyze(track, force=body.force)


@router.get("/ai/analysis/{track_id}")
def ai_analysis(track_id: int) -> dict:
    """读取已缓存的分析结果；还没分析过返回 404。"""
    if not library.get_track(track_id):
        raise HTTPException(status_code=404, detail="track not found")
    cached = song_analysis.get_cached(track_id)
    if not cached:
        raise HTTPException(status_code=404, detail="尚未分析")
    return cached


@router.post("/lyrics/translate")
def lyrics_translate(body: TranslateIn) -> dict:
    """AI 翻译歌词：逐句译成目标语言并缓存；未配置接口 / 调用失败时如实报错，不编造译文。"""
    track = library.get_track(body.track_id)
    if not track:
        raise HTTPException(status_code=404, detail="track not found")
    try:
        return translation.translate(track, lang=body.lang, force=body.force)
    except translation.TranslateError as exc:
        status = 400 if exc.code in ("not_configured", "bad_lang", "no_lyrics") else 502
        raise HTTPException(status_code=status, detail={"code": exc.code, "message": exc.message}) from exc


@router.get("/ai/config")
def ai_config() -> dict:
    return _ai_config_public()


@router.post("/ai/config")
def ai_config_update(body: AIConfigIn) -> dict:
    """保存 / 清除大模型接口配置（只写入本机 data/ai_config.json，不回显 API Key）。"""
    config.save_ai_settings(
        base_url=body.base_url,
        api_key=body.api_key,
        model=body.model,
        clear=body.clear,
    )
    return _ai_config_public()
