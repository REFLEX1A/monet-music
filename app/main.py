"""FastAPI 应用入口：多页面路由（首页 / 播放页 / 资料库 / 报告 / AI 电台）+ REST API。"""
from __future__ import annotations

import json
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .api.routes import router as api_router
from .core import config
from .services import ai_dj, analytics, demo_assets, library, palette, seed

ROOT = Path(__file__).resolve().parents[1]
templates = Jinja2Templates(directory=str(ROOT / "app" / "templates"))

WEEKDAYS_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
RECO_REASONS = {
    "amber": "适合傍晚的松弛 Lo-fi",
    "jade": "夜色里的氛围电子",
    "violet": "通勤路上的合成器律动",
    "mist": "清晨醒来的原声吉他",
}
DEFAULT_AI_PROMPT = "夜晚睡前放松"


def _mmss(seconds) -> str:
    seconds = int(seconds or 0)
    return f"{seconds // 60}:{seconds % 60:02d}"


def _fmt_label(audio_url: str) -> str:
    """曲目格式标签：取音频路径后缀（wav / flac / mp3 ...）。"""
    suffix = Path(str(audio_url or "").split("?", 1)[0]).suffix.lstrip(".").upper()
    return suffix or "AUDIO"


templates.env.filters["mmss"] = _mmss
templates.env.filters["fmt_label"] = _fmt_label

_palettes_cache: dict | None = None


def palettes() -> dict:
    """封面取色结果（seed_demo / import_music 生成；缺失的曲目即时补算）。"""
    global _palettes_cache
    if _palettes_cache is None:
        palettes_file = config.DATA_DIR / "palettes.json"
        if palettes_file.exists():
            _palettes_cache = json.loads(palettes_file.read_text(encoding="utf-8"))
        else:
            _palettes_cache = {
                t["slug"]: palette.build_palette(config.COVER_DIR / f"{t['slug']}.png")
                for t in demo_assets.TRACKS
                if (config.COVER_DIR / f"{t['slug']}.png").exists()
            }
    for track in library.all_tracks():
        if track["slug"] not in _palettes_cache:
            cover = config.ROOT / track["cover"].lstrip("/")
            if cover.exists():
                _palettes_cache[track["slug"]] = palette.build_palette(cover)
    return _palettes_cache


def _theme_slug(preferred: str) -> str:
    """优先使用页面设定的主题曲目；该曲目不在曲库时退回任一可用主题。"""
    pal = palettes()
    if preferred in pal:
        return preferred
    return next(iter(pal), preferred)


def _today_label() -> str:
    today = date.today()
    return f"{today.month}月{today.day}日 · {WEEKDAYS_CN[today.weekday()]}"


def _now_playing() -> dict | None:
    return library.get_track_by_slug("jade") or (library.all_tracks() or [None])[0]


def _next_url(track: dict | None) -> str:
    if not track:
        return "/"
    return f"/player/{track['id']}"


# ────────────────────────── 页面上下文 ──────────────────────────

def home_context() -> dict:
    tracks = library.all_tracks()
    by_slug = {t["slug"]: t for t in tracks}
    now = _now_playing()
    featured = by_slug.get("amber") or tracks[0]
    recent = library.recent_tracks(3) or tracks[:3]
    recommended = [
        {"track": by_slug[slug], "reason": RECO_REASONS[slug]}
        for slug in ("amber", "jade", "violet")
        if slug in by_slug
    ]
    pal = palettes()[featured["slug"]]
    return {
        "recent": recent,
        "recommended": recommended,
        "now_playing": now,
        "theme_slug": featured["slug"],
        "scheme_dark": False,
        "theme_track": featured["title"],
        "swatches": pal["swatches"],
        "seed_hex": pal["seed"]["hex"],
        "mini_progress": 36,
        "today_label": _today_label(),
        "next_url": _next_url(now),
        "prev_url": _next_url(now),
    }


def player_context(track_id: int) -> dict | None:
    track = library.get_track(track_id)
    if not track:
        return None
    prev_track, next_track = library.neighbors(track_id)
    pal = palettes()[track["slug"]]
    dark = pal["dark"]
    return {
        "track": track,
        "prev_track": prev_track,
        "next_track": next_track,
        "favorite": library.is_favorite(track_id),
        "back": library.track_stats(track_id),
        "seed_hex": pal["seed"]["hex"],
        "swatch_hexes": [dark["primary"], dark["tertiary"], dark["secondary"],
                         dark["primary-container"], dark["surface-highest"]],
        "progress_pct": 38,
        "progress_sec": 93,
        "now_playing": _now_playing(),
        "theme_slug": track["slug"],
        "scheme_dark": True,
        "next_url": f"/player/{next_track['id']}",
        "prev_url": f"/player/{prev_track['id']}",
    }


def library_context(q: str | None = None) -> dict:
    now = _now_playing()
    all_tracks = library.all_tracks()
    query = (q or "").strip()[:60]
    tracks = all_tracks
    if query:
        needle = query.lower()
        tracks = [
            t for t in all_tracks
            if any(needle in str(t.get(key) or "").lower()
                   for key in ("title", "artist", "album", "genre"))
        ]
    return {
        "tracks": tracks,
        "total_count": len(all_tracks),
        "query": query,
        "now_playing": now,
        "theme_slug": _theme_slug("mist"),
        "scheme_dark": False,
        "preview_mode": False,
        "next_url": _next_url(now),
        "prev_url": _next_url(now),
        "mini_progress": 36,
    }


def report_context() -> dict:
    now = _now_playing()
    return {
        "r": analytics.weekly_report(),
        "theme_slug": _theme_slug("violet"),
        "scheme_dark": False,
        "now_playing": now,
        "next_url": _next_url(now),
        "prev_url": _next_url(now),
        "mini_progress": 36,
    }


def ai_context(prompt: str | None = None) -> dict:
    prompt = (prompt or DEFAULT_AI_PROMPT).strip()[:80] or DEFAULT_AI_PROMPT
    playlist = ai_dj.recommend_playlist(prompt)
    by_id = {t["id"]: t for t in library.all_tracks()}
    items = [
        {
            "id": tid,
            "title": by_id[tid]["title"],
            "artist": by_id[tid]["artist"],
            "cover": by_id[tid]["cover"],
            "reason": playlist["reasons"].get(str(tid), ""),
        }
        for tid in playlist["track_ids"]
        if tid in by_id
    ]
    now = _now_playing()
    return {
        "prompt": prompt,
        "playlist": playlist,
        "items": items,
        "ai_enabled": config.AI_ENABLED,
        "ai_model": config.AI_MODEL or "—",
        "now_playing": now,
        "theme_slug": _theme_slug("coral"),
        "scheme_dark": False,
        "next_url": _next_url(now),
        "prev_url": _next_url(now),
        "mini_progress": 36,
    }


# ────────────────────────── 应用装配 ──────────────────────────

@asynccontextmanager
async def lifespan(_: FastAPI):
    seed.ensure_seeded()
    yield


app = FastAPI(title="Monet Music · 莫奈音乐", version="0.2.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(config.STATIC_DIR)), name="static")
# 本地导入的音乐（scripts/import_music.py）直接挂载 data/music 提供播放，不复制、不转码
config.MUSIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/media", StaticFiles(directory=str(config.MUSIC_DIR)), name="media")
app.include_router(api_router, prefix="/api")


@app.get("/", response_class=HTMLResponse)
def page_home(request: Request):
    return templates.TemplateResponse(request, "pages/home.html", home_context())


@app.get("/player/{track_id}", response_class=HTMLResponse)
def page_player(request: Request, track_id: int):
    ctx = player_context(track_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="曲目不存在")
    return templates.TemplateResponse(request, "pages/player.html", ctx)


@app.get("/library", response_class=HTMLResponse)
def page_library(request: Request, q: str | None = None):
    return templates.TemplateResponse(request, "pages/library.html", library_context(q))


@app.get("/report", response_class=HTMLResponse)
def page_report(request: Request):
    return templates.TemplateResponse(request, "pages/report.html", report_context())


@app.get("/ai", response_class=HTMLResponse)
def page_ai(request: Request, q: str | None = None):
    return templates.TemplateResponse(request, "pages/ai.html", ai_context(q))
