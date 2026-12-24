"""FastAPI 应用入口：多页面路由（首页 / 播放页 / 资料库 / 报告 / 歌曲分析）+ REST API。"""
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
from .services import analytics, demo_assets, library, lyrics, palette, seed, song_analysis, translation

ROOT = Path(__file__).resolve().parents[1]
templates = Jinja2Templates(directory=str(ROOT / "app" / "templates"))

WEEKDAYS_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def _mmss(seconds) -> str:
    seconds = int(seconds or 0)
    return f"{seconds // 60}:{seconds % 60:02d}"


def _fmt_label(audio_url: str) -> str:
    """曲目格式标签：取音频路径后缀（wav / flac / mp3 ...）。"""
    suffix = Path(str(audio_url or "").split("?", 1)[0]).suffix.lstrip(".").upper()
    return suffix or "AUDIO"


templates.env.filters["mmss"] = _mmss
templates.env.filters["fmt_label"] = _fmt_label

# 歌词来源的页内徽标文案
LYRICS_SOURCE_LABEL = {
    "sidecar": "同目录 LRC",
    "embedded": "内嵌 LRC",
    "none": "纯音乐",
}

_palettes_cache: dict | None = None


def palettes() -> dict:
    """封面取色结果（seed_demo / import_music 生成；缺失的曲目即时补算）。"""
    global _palettes_cache
    if _palettes_cache is None:
        palettes_file = config.DATA_DIR / "palettes.json"
        if palettes_file.exists():
            _palettes_cache = json.loads(palettes_file.read_text(encoding="utf-8"))
        else:
            _palettes_cache = {}
            for t in demo_assets.TRACKS:
                cover = config.ROOT / t["cover"].lstrip("/")
                if cover.exists():
                    _palettes_cache[t["slug"]] = palette.build_palette(cover)
    for track in library.all_tracks():
        if track["slug"] not in _palettes_cache:
            cover = config.ROOT / track["cover"].lstrip("/")
            if cover.exists():
                _palettes_cache[track["slug"]] = palette.build_palette(cover)
    return _palettes_cache


def _theme_slug(preferred: str | None = None) -> str:
    """优先使用当前曲目的主题；不在调色板里时退回任一可用主题（空曲库返回空串，用默认强调色）。"""
    pal = palettes()
    if preferred and preferred in pal:
        return preferred
    now = _now_playing()
    if now and now["slug"] in pal:
        return now["slug"]
    return next(iter(pal), "")


def _accent_for(slug: str | None = None) -> dict:
    """当前主题的暗色强调色（玻璃界面固定深色，不随系统外观切换）。

    以服务端内联变量的形式写进 .app，避免浅色系统下 themes.css 的亮色强调色落到黑底上。
    """
    pal = palettes().get(slug or "") if slug else None
    if not pal:
        pal = next(iter(palettes().values()), None)
    if not pal:
        return {}
    dark = pal["dark"]
    return {k: dark[k] for k in ("seed", "accent", "accent-text", "accent-fill", "accent-on")}


def _glass_for(track: dict | None) -> dict | None:
    """曲目的玻璃界面发光配色（旧 palettes.json 没有 glass 字段时按种子色即时补算）。"""
    if not track:
        return None
    pal = palettes().get(track["slug"])
    seed = (pal or {}).get("seed")
    if seed is None:
        cover = config.ROOT / str(track.get("cover") or "").lstrip("/")
        if not cover.exists():
            return None
        seed = palette.extract_seed(cover)
    if pal is not None:
        if "glass" not in pal:
            pal["glass"] = palette.glass_scheme(seed)
        return pal["glass"]
    return palette.glass_scheme(seed)


def _stage_for(track: dict | None) -> dict | None:
    """全屏歌词舞台的封面取色（色相派生）：优先用缓存，缓存里缺 stage 时按封面即时补算。"""
    if not track:
        return None
    pal = palettes().get(track["slug"])
    if pal and pal.get("stage"):
        return pal["stage"]
    cover = config.ROOT / str(track.get("cover") or "").lstrip("/")
    if not cover.exists():
        return None
    stage = palette.stage_scheme(palette.extract_seed(cover))
    if pal is not None:
        pal["stage"] = stage
    return stage


def _today_label() -> str:
    today = date.today()
    return f"{today.month}月{today.day}日 · {WEEKDAYS_CN[today.weekday()]}"


def _demo_slug() -> str:
    return demo_assets.TRACKS[0]["slug"] if demo_assets.TRACKS else ""


def _now_playing() -> dict | None:
    """默认播放对象：演示曲目在库里就用它，否则用曲库第一首（上传/替换曲库后仍然成立）。"""
    return library.get_track_by_slug(_demo_slug()) or (library.all_tracks() or [None])[0]


def _reco_reason(track: dict) -> str:
    moods = track.get("moods") or []
    if moods:
        return f"贴合「{moods[0]}」的氛围"
    return "来自你的本地曲库"


def _next_url(track: dict | None) -> str:
    if not track:
        return "/"
    return f"/player/{track['id']}"


# ────────────────────────── 页面上下文 ──────────────────────────

def home_context() -> dict:
    """选歌台：所有曲目做成可翻动的封面扇面，当前曲目（正在播放或第一首）居中高亮。"""
    tracks = library.all_tracks()
    now = _now_playing()
    featured = now or (tracks[0] if tracks else None)
    active_id = featured["id"] if featured else 0

    # 曲目不足 7 首时把列表重复几轮，扇面两侧才不会空荡（重复卡片只是同一首歌的镜像）
    repeat = 5 if 0 < len(tracks) < 7 else 1
    fan_tracks = []
    for _ in range(repeat):
        for idx, t in enumerate(tracks, start=1):
            glass = _glass_for(t) or {}
            seed = (palettes().get(t["slug"]) or {}).get("seed") or {}
            fan_tracks.append({
                **t,
                "no": idx,
                "total": len(tracks),
                "seed_hex": seed.get("hex", ""),
                "glass": glass,
                "fmt": _fmt_label(t["audio"]),
            })

    theme_slug = _theme_slug(featured["slug"] if featured else None)
    stage = _stage_for(featured)
    glass = _glass_for(featured) or {}
    return {
        "tracks": tracks,
        "fan_tracks": fan_tracks,
        "active": next((t for t in fan_tracks if t["id"] == active_id), None),
        "active_id": active_id,
        "now_playing": now,
        "theme_slug": theme_slug,
        "accent": _accent_for(theme_slug),
        "picker_glass": glass,
        "picker_seed": ((palettes().get(featured["slug"]) if featured else None) or {}).get("seed", {}).get("hex", ""),
        "today_label": _today_label(),
        "next_url": _next_url(now),
        "prev_url": _next_url(now),
    }


def player_context(track_id: int) -> dict | None:
    track = library.get_track(track_id)
    if not track:
        return None
    prev_track, next_track = library.neighbors(track_id)
    return {
        "track": track,
        "prev_track": prev_track,
        "next_track": next_track,
        "favorite": library.is_favorite(track_id),
        "back": library.track_stats(track_id),
        "now_playing": _now_playing(),
        "theme_slug": track["slug"],
        "accent": _accent_for(track["slug"]),
        "next_url": f"/player/{next_track['id']}",
        "prev_url": f"/player/{prev_track['id']}",
    }


def lyrics_context(track_id: int | None = None) -> dict | None:
    """歌词页：默认当前曲目，可指定 track_id；读取带时间戳的歌词供动态歌词舞台逐句播放，
    并带上 AI 翻译所需的接口状态、语言选项与已缓存的译文。"""
    track = library.get_track(track_id) if track_id is not None else None
    if track_id is not None and track is None:
        return None
    if track is None:
        track = _now_playing() or (library.all_tracks() or [None])[0]
    data = lyrics.get_lyrics(track) if track else {"source": "none", "lines": [], "synced": False}
    prev_track, next_track = library.neighbors(track["id"]) if track else (None, None)
    settings = config.get_ai_settings()
    texts = [str(line["text"]) for line in data["lines"]]
    source_lang = translation.detect_language(texts) if texts else ""
    default_lang = translation.default_target(source_lang)
    saved = translation.cached_all(track["id"], texts) if (track and texts) else {}
    theme_slug = _theme_slug(track["slug"] if track else None)
    pal = palettes().get(track["slug"]) if track else None
    return {
        "track": track,
        "lyrics": data,
        "lyrics_label": LYRICS_SOURCE_LABEL.get(data["source"], "暂无歌词"),
        "prev_track": prev_track,
        "next_track": next_track,
        "now_playing": track or _now_playing(),
        "theme_slug": theme_slug,
        "accent": _accent_for(theme_slug),
        "stage": _stage_for(track),
        "glass": _glass_for(track),
        "seed_hex": ((pal or {}).get("seed") or {}).get("hex", ""),
        "fmt": _fmt_label(track["audio"]) if track else "",
        "next_url": f"/lyrics/{next_track['id']}" if next_track else "/lyrics",
        "prev_url": f"/lyrics/{prev_track['id']}" if prev_track else "/lyrics",
        "langs": translation.public_languages(),
        "source_lang": source_lang,
        "default_lang": default_lang,
        "translations": saved,
        "ai_enabled": settings["enabled"],
        "ai_base_url": settings["base_url"],
        "ai_model": settings["model"],
        "ai_has_key": bool(settings["api_key"]),
        "ai_presets": config.AI_PRESETS,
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
        "theme_slug": _theme_slug(),
        "accent": _accent_for(_theme_slug()),
        "next_url": _next_url(now),
        "prev_url": _next_url(now),
    }


def report_context() -> dict:
    now = _now_playing()
    return {
        "r": analytics.weekly_report(),
        "theme_slug": _theme_slug(),
        "accent": _accent_for(_theme_slug()),
        "now_playing": now,
        "next_url": _next_url(now),
        "prev_url": _next_url(now),
    }


def ai_context(track_id: int | None = None) -> dict:
    """歌曲分析页：首屏展示已缓存的分析；没有缓存时即时给一份本地规则预览（不调用 API）。"""
    tracks = library.all_tracks()
    now = _now_playing()
    selected = None
    if track_id is not None:
        selected = library.get_track(track_id)
    if selected is None:
        selected = now or (tracks[0] if tracks else None)
    analysis = song_analysis.preview(selected) if selected else None
    settings = config.get_ai_settings()
    theme_slug = _theme_slug(selected["slug"] if selected else None)
    return {
        "tracks": tracks,
        "selected": selected,
        "analysis": analysis,
        "ai_enabled": settings["enabled"],
        "ai_model": settings["model"] or "—",
        "ai_base_url": settings["base_url"],
        "ai_source": settings["source"],
        "ai_presets": config.AI_PRESETS,
        "now_playing": now or selected,
        "theme_slug": theme_slug,
        "accent": _accent_for(theme_slug),
        "next_url": _next_url(now),
        "prev_url": _next_url(now),
    }


# ────────────────────────── 应用装配 ──────────────────────────

@asynccontextmanager
async def lifespan(_: FastAPI):
    seed.ensure_seeded()
    yield


app = FastAPI(title="一 · 本地音乐播放器", version="0.12.0", lifespan=lifespan)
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
def page_ai(request: Request, track_id: int | None = None):
    return templates.TemplateResponse(request, "pages/ai.html", ai_context(track_id))


@app.get("/lyrics", response_class=HTMLResponse)
def page_lyrics(request: Request):
    return templates.TemplateResponse(request, "pages/lyrics.html", lyrics_context())


@app.get("/lyrics/{track_id}", response_class=HTMLResponse)
def page_lyrics_track(request: Request, track_id: int):
    ctx = lyrics_context(track_id)
    if ctx is None:
        raise HTTPException(status_code=404, detail="曲目不存在")
    return templates.TemplateResponse(request, "pages/lyrics.html", ctx)
