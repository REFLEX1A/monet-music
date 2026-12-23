"""REST API：曲库、取色、播放事件、收藏、周报、AI 歌单。"""
from __future__ import annotations

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from ..core import config
from ..services import ai_dj, analytics, library, palette, uploads

router = APIRouter()


class PlayIn(BaseModel):
    track_id: int


class PromptIn(BaseModel):
    prompt: str = Field(default="", max_length=120)


def _cover_abs(track: dict):
    return config.ROOT / track["cover"].lstrip("/")


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "ai_enabled": config.AI_ENABLED}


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


@router.post("/ai/playlist")
def ai_playlist(body: PromptIn) -> dict:
    result = ai_dj.recommend_playlist(body.prompt)
    by_id = {t["id"]: t for t in library.all_tracks()}
    result["items"] = [
        {
            "id": tid,
            "title": by_id[tid]["title"],
            "artist": by_id[tid]["artist"],
            "cover": by_id[tid]["cover"],
            "reason": result["reasons"].get(str(tid), ""),
        }
        for tid in result["track_ids"]
        if tid in by_id
    ]
    return result
