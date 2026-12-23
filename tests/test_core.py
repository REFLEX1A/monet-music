"""核心逻辑与页面冒烟测试：python -m pytest -q"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app.core import config  # noqa: E402
from app.main import app  # noqa: E402
from app.services import ai_dj, analytics, palette  # noqa: E402
from app.services.palette import (  # noqa: E402
    _DARK_TINT as DARK_TINT,
    _LIGHT_TINT as LIGHT_TINT,
    contrast_ratio,
)

REQUIRED_KEYS = {"primary", "on-primary", "primary-container", "surface", "on-surface",
                 "surface-high", "surface-highest", "tertiary"}
ACCENT_KEYS = {"accent", "accent-text", "accent-fill", "accent-on"}
LIGHT_BG, DARK_BG = "#F2F2F7", "#1C1C1E"  # 与 desktop.css 的 --bg-grouped 一致
COVER = "wu-neng.jpg"


def test_palette_extracts_seed_and_schemes():
    res = palette.build_palette(config.COVER_DIR / COVER)
    assert res["seed"]["hex"].startswith("#") and len(res["seed"]["hex"]) == 7
    assert {"light", "dark"} <= set(res)
    assert REQUIRED_KEYS <= set(res["light"]) and REQUIRED_KEYS <= set(res["dark"])
    assert ACCENT_KEYS <= set(res["light"]) and ACCENT_KEYS <= set(res["dark"])
    # 《無能》封面是枯叶橄榄绿：色相应落在黄绿区间（30°–90°）
    assert 30 <= res["seed"]["h"] <= 90
    assert res["light"]["primary"] != res["dark"]["primary"]
    assert res["light"]["accent"] != res["dark"]["accent"]


def test_palette_accent_meets_wcag_contrast():
    """取色得到的强调色必须保证正文与按钮文字达到 WCAG AA（4.5:1）。"""
    res = palette.build_palette(config.COVER_DIR / COVER)
    for mode, bg in (("light", LIGHT_BG), ("dark", DARK_BG)):
        scheme = res[mode]
        # 强调色文字（链接、选中态、强调标签）对页面底色
        assert contrast_ratio(scheme["accent-text"], bg) >= 4.5
        # 以及最坏情况：--fill-2 填充底（选中导航项 / 胶囊标签 / MP3 标签）
        assert contrast_ratio(scheme["accent-text"], LIGHT_TINT if mode == "light" else DARK_TINT) >= 4.5
        # 强调色按钮上的白字
        assert contrast_ratio(scheme["accent-on"], scheme["accent-fill"]) >= 4.5
        assert contrast_ratio("#FFFFFF", scheme["accent-fill"]) >= 4.5
        # 正文对卡片底色（明暗两套调色板自带的 surface）
        assert contrast_ratio(scheme["on-surface"], scheme["surface"]) >= 4.5


def test_palette_is_deterministic():
    a = palette.build_palette(config.COVER_DIR / COVER)
    b = palette.build_palette(config.COVER_DIR / COVER)
    assert a["swatches"] == b["swatches"]


def test_rule_based_ai_playlist():
    from app.services import library

    tracks = library.all_tracks()
    assert len(tracks) >= 1
    run = ai_dj.rule_based("夜跑的时候听", tracks)
    assert run["engine"] == "rules"
    assert run["name"] == "夜跑律动电台"
    assert 1 <= len(run["track_ids"]) <= 4
    assert len(set(run["track_ids"])) == len(run["track_ids"])
    valid = {t["id"] for t in tracks}
    assert set(run["track_ids"]) <= valid
    # 理由覆盖每首歌
    assert set(map(str, run["track_ids"])) <= set(run["reasons"])

    focus = ai_dj.rule_based("专注学习，别太吵", tracks)
    assert focus["name"] == "专注心流电台"
    night = ai_dj.rule_based("夜晚睡前放松", tracks)
    assert night["name"] == "夜色放空电台"


def test_ai_pick_schema_validation():
    ok = ai_dj.AIPlaylist.model_validate({"name": "夜航", "intro": "适合夜晚", "picks": [{"track_id": 2, "reason": "氛围"}]})
    assert ok.picks[0].track_id == 2
    import pydantic
    import pytest

    with pytest.raises(pydantic.ValidationError):
        ai_dj.AIPlaylist.model_validate({"name": "", "picks": []})


def test_weekly_report_shape():
    report = analytics.weekly_report()
    assert len(report["daily"]) == 7
    assert report["total_min"] > 0
    assert "小时" in report["total_text"]
    assert 0 <= report["peak_idx"] <= 6
    assert 0 < report["max_minutes"] <= max(d["minutes"] for d in report["daily"])
    assert report["top_artist"] and report["top_track"]
    assert report["keywords"] and report["ai_summary"]


def test_pages_and_api_smoke():
    with TestClient(app) as client:
        home = client.get("/")
        assert home.status_code == 200
        assert "现在就听" in home.text and "封面取色" in home.text
        assert "theme-wu-neng" in home.text
        # 品牌已改为「一」，旧品牌字样不再出现
        assert "Monet Music" not in home.text and "莫奈音乐" not in home.text

        player = client.get("/player/1")
        assert player.status_code == 200
        assert "無能" in player.text and "theme-wu-neng" in player.text

        for path, marker in [("/library", "资料库"), ("/report", "本周回顾"), ("/ai", "AI 电台")]:
            res = client.get(path)
            assert res.status_code == 200 and marker in res.text

        assert client.get("/player/9999").status_code == 404
        assert client.get("/api/health").json()["status"] == "ok"
        assert len(client.get("/api/tracks").json()) == 1
        pal = client.get("/api/tracks/1/palette").json()
        assert pal["seed"]["hex"].startswith("#")
        assert pal["light"]["accent-fill"] and pal["dark"]["accent-fill"]
        weekly = client.get("/api/report/weekly").json()
        assert weekly["total_min"] == report_total()
        ai = client.post("/api/ai/playlist", json={"prompt": "夜跑"}).json()
        assert ai["name"] == "夜跑律动电台" and ai["items"]


def report_total() -> int:
    return analytics.weekly_report()["total_min"]


def test_track_back_stats_from_real_events():
    from app.services import library

    tracks = library.all_tracks()
    played = library.track_stats(tracks[0]["id"])
    assert played["plays"] >= 1
    assert "月" in played["first_text"]
    assert ":" in played["last_text"]
    assert "分" in played["total_text"]
    assert played["favorited"] in (True, False)

    empty = library.track_stats(9999)
    assert empty["plays"] == 0
    assert empty["first_text"] == "还没听过"
    assert empty["total_text"] == "0 分钟"


def test_player_page_has_flip_back_card():
    with TestClient(app) as client:
        html = client.get("/player/1").text
    assert 'data-flip' in html
    assert "这首歌的背面" in html
    assert "播放次数" in html and "累计时长" in html
    # 背面数字来自真实播放记录，不是写死的占位
    assert "次</b>" in html


def test_pwa_manifest_and_icons_for_phone_home_screen():
    """手机“添加到主屏幕”所需资源：manifest、图标、iOS meta 都能访问。"""
    with TestClient(app) as client:
        home = client.get("/")
        assert 'rel="manifest"' in home.text
        assert "apple-mobile-web-app-capable" in home.text
        assert "/static/icons/apple-touch-icon.png" in home.text
        manifest = client.get("/static/manifest.json")
        assert manifest.status_code == 200
        data = manifest.json()
        assert data["short_name"] == "一"
        assert data["name"].startswith("一")
        assert data["display"] == "standalone"
        for icon in data["icons"]:
            res = client.get(icon["src"])
            assert res.status_code == 200 and len(res.content) > 1000


def test_brand_and_any_format_copy():
    """品牌文案统一为「一」，上传文案说明支持任意格式音乐。"""
    with TestClient(app) as client:
        home = client.get("/").text
        assert 'class="brand-word"' in home and ">一<" in home
        assert "<title>现在就听 · 一</title>" in home
        assert "任意格式" in home

        library_html = client.get("/library").text
        assert "任意格式" in library_html
        assert 'accept="audio/*' in library_html and ".mp3" in library_html and ".wma" in library_html
        assert "Monet Music" not in library_html and "莫奈音乐" not in library_html
