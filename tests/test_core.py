"""核心逻辑与页面冒烟测试：python -m pytest -q"""
from __future__ import annotations

import colorsys
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app.core import config  # noqa: E402
from app.main import app  # noqa: E402
from app.services import analytics, lyrics, palette, song_analysis, translation  # noqa: E402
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


def test_palette_extracts_seed_and_schemes(tmp_path):
    res = palette.build_palette(config.COVER_DIR / COVER)
    assert res["seed"]["hex"].startswith("#") and len(res["seed"]["hex"]) == 7
    assert {"light", "dark"} <= set(res)
    assert REQUIRED_KEYS <= set(res["light"]) and REQUIRED_KEYS <= set(res["dark"])
    assert ACCENT_KEYS <= set(res["light"]) and ACCENT_KEYS <= set(res["dark"])
    # 《無能》封面是枯叶橄榄绿：色相应落在黄绿区间（30°–90°）
    assert 30 <= res["seed"]["h"] <= 90
    assert res["light"]["primary"] != res["dark"]["primary"]
    assert res["light"]["accent"] != res["dark"]["accent"]

    # 有色封面（《無能》橄榄 #B0AC8E）：判为有色，发光色相 = 种子 +38°
    assert res["seed"]["neutral"] is False and res["seed"]["chroma"] >= 0.05
    assert _hue_gap(_hex_hue(res["glass"]["glow"]), (res["seed"]["h"] + 38) % 360) < 2.5

    # 近黑封面（如《Dark》#141611）：不能把量化噪声当色相去 +38° 造绿，应落到黑灰白
    from PIL import Image

    black = tmp_path / "black.jpg"
    Image.new("RGB", (600, 600), (20, 22, 17)).save(black)
    dark = palette.build_palette(black)
    assert dark["seed"]["neutral"] is True and dark["seed"]["chroma"] < 0.05
    for key in ("glow", "glow-hi", "glow-deep", "glow-soft", "edge"):
        rgb = [int(dark["glass"][key][i:i + 2], 16) for i in (1, 3, 5)]
        assert max(rgb) - min(rgb) <= 12  # 灰白，不再带绿色
    assert palette.luminance(dark["light"]["accent"]) < 0.06  # 亮色主题用近黑强调
    assert palette.luminance(dark["dark"]["accent"]) > 0.55  # 暗色主题用灰白强调
    for mode, bg in (("light", LIGHT_BG), ("dark", DARK_BG)):
        scheme = dark[mode]
        assert contrast_ratio(scheme["accent-text"], bg) >= 4.5
        assert contrast_ratio("#FFFFFF", scheme["accent-fill"]) >= 4.5
        assert contrast_ratio(scheme["on-surface"], scheme["surface"]) >= 4.5
    assert contrast_ratio(dark["glass"]["ink"], "#050706") >= 7

    # 合成红色封面（类似《Flower Dance》#8F221C）：有色封面仍走 +38°，发光为暖金而非灰白
    red = tmp_path / "red.jpg"
    Image.new("RGB", (600, 600), (143, 34, 28)).save(red)
    warm = palette.build_palette(red)
    assert warm["seed"]["neutral"] is False
    assert _hue_gap(_hex_hue(warm["glass"]["glow"]), (warm["seed"]["h"] + 38) % 360) < 2.5

    # 合成中性灰封面（通道极差 0）：同样走中性分支，不造出彩色发光
    gray = tmp_path / "gray.jpg"
    Image.new("RGB", (600, 600), (128, 128, 128)).save(gray)
    gray_pal = palette.build_palette(gray)
    assert gray_pal["seed"]["neutral"] is True
    for key in ("glow", "glow-hi"):
        rgb = [int(gray_pal["glass"][key][i:i + 2], 16) for i in (1, 3, 5)]
        assert max(rgb) - min(rgb) <= 12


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
    assert a["stage"] == b["stage"]


STAGE_KEYS = {"ink", "chalk", "line", "dot", "page-bg", "bg-core", "bg-mid", "bg-deep",
              "bg-top", "bg-mid2", "bg-bottom", "blob-hi", "blob", "blob-mid", "blob-deep", "blob-shade"}


def _hex_hue(value: str) -> float:
    v = value.lstrip("#")
    r, g, b = (int(v[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return colorsys.rgb_to_hsv(r, g, b)[0] * 360


def _hue_gap(a: float, b: float) -> float:
    return abs((a - b + 180) % 360 - 180)


def test_stage_palette_follows_cover_hue_and_stays_readable():
    """歌词舞台配色由封面种子色相推导：水彩色块用邻近色相、涂鸦与网点用互补色相，粉笔字对深色舞台高对比。"""
    res = palette.build_palette(config.COVER_DIR / COVER)
    st = res["stage"]
    assert set(st) == STAGE_KEYS
    assert all(isinstance(v, str) and v.startswith("#") and len(v) == 7 for v in st.values())
    seed_h = res["seed"]["h"]
    # 水彩色块：种子色相 +38°（《無能》橄榄 → 嫩绿，与改造前的手绘配色几乎一致）
    assert _hue_gap(_hex_hue(st["blob"]), seed_h + 38) < 2.5
    # 涂鸦 / 网点：种子色相 -40° / -32°（《無能》→ 暖棕 / 暖粉）
    assert _hue_gap(_hex_hue(st["line"]), seed_h - 40) < 3
    assert _hue_gap(_hex_hue(st["dot"]), seed_h - 32) < 3
    # 舞台始终是深色底，粉笔字与最暗底色对比度 ≥ 7:1（AAA 正文）
    assert palette.luminance(st["bg-deep"]) < 0.05 and palette.luminance(st["bg-core"]) < 0.08
    assert contrast_ratio(st["ink"], st["bg-deep"]) >= 7
    # 换一张红橙封面：水彩变暖金、线条变玫瑰粉，两张封面配色不同
    other = palette.stage_scheme({"h": 3.1, "s": 0.804, "v": 0.561})
    assert _hue_gap(_hex_hue(other["blob"]), 3.1 + 38) < 2.5
    assert other["blob"] != st["blob"] and other["line"] != st["line"]
    assert contrast_ratio(other["ink"], other["bg-deep"]) >= 7


GLASS_KEYS = {"glow", "glow-hi", "glow-deep", "glow-soft", "tint", "edge", "ink", "mist"}


def test_glass_scheme_follows_cover_hue_and_stays_readable():
    """玻璃界面发光配色：与 stage 同源（种子色相 +38°），并保证大字 / 浅色字在黑底上可读。"""
    res = palette.build_palette(config.COVER_DIR / COVER)
    gl = res["glass"]
    assert set(gl) == GLASS_KEYS
    assert all(isinstance(v, str) and v.startswith("#") and len(v) == 7 for v in gl.values())
    seed_h = res["seed"]["h"]
    assert _hue_gap(_hex_hue(gl["glow"]), seed_h + 38) < 2.5
    assert _hue_gap(_hex_hue(gl["glow-hi"]), seed_h + 38) < 2.5
    # 发光色本身要够亮、够饱和（黑底上的玻璃高光）；墨色接近白色，作正文时对黑底对比度 ≥ 7:1
    assert palette.luminance(gl["glow"]) > 0.3
    assert contrast_ratio(gl["ink"], "#050706") >= 7
    # 换一张红橙封面：发光从黄绿变暖金，两组配色不同
    other = palette.glass_scheme({"h": 3.1, "s": 0.804, "v": 0.561})
    assert _hue_gap(_hex_hue(other["glow"]), 3.1 + 38) < 2.5
    assert other["glow"] != gl["glow"]


def test_local_song_analysis_reads_lyrics_and_metadata():
    """本地规则分析：读元数据、BPM 与内嵌歌词的表层统计，不调用任何外部接口。"""
    from app.services import library

    track = library.get_track(1)
    features = song_analysis.collect_features(track)
    assert features["title"] == "無能" and features["bpm"] == 90
    assert features["has_lyrics"] is True and features["lyrics_lines"] >= 20
    assert "夢を見たんだよ" in features["lyrics"]
    assert "[" not in features["lyrics"]  # LRC 时间戳已去掉

    res = song_analysis.local_analysis(features)
    assert set(res) == {"summary", "style", "mood", "energy", "themes", "lyrics", "sound",
                        "scenes", "highlights", "references"}
    assert "無能" in res["summary"] and "90 BPM" in res["summary"]
    assert 1 <= res["energy"] <= 10
    assert res["mood"] == "夜晚"
    assert "日文歌词" in res["themes"]
    assert "38 行" in res["lyrics"] or "行" in res["lyrics"]
    assert res["scenes"] and res["highlights"]
    # 本地规则不编造风格参考
    assert res["references"] == []


def test_song_analysis_coerce_and_validation():
    """大模型输出先宽松清洗（截断超长字段、夹紧能量值）再严格校验。"""
    import pytest

    cleaned = song_analysis._coerce({
        "summary": "一首适合夜晚的作品",
        "style": "独立流行" * 10,
        "mood": "忧郁",
        "energy": 99,
        "themes": "夜晚、独处、回忆",
        "lyrics": "关于成长与告别",
        "sound": ["钢琴", "弦乐"],
        "scenes": ["夜晚独处"],
        "highlights": "旋律抓耳",
        "references": None,
    })
    parsed = song_analysis.SongAnalysis.model_validate(cleaned)
    assert parsed.energy == 10
    assert len(parsed.style) <= 24
    assert parsed.themes == ["夜晚", "独处", "回忆"]
    assert parsed.references == []

    with pytest.raises(ValueError):
        song_analysis._coerce({"summary": "", "themes": []})
    with pytest.raises(Exception):
        song_analysis.SongAnalysis.model_validate({"summary": "x", "themes": []})


def test_llm_song_analysis_parses_and_falls_back(monkeypatch):
    """配置 API 后调用 OpenAI 兼容接口；返回不合法时自动降级本地规则。"""
    import json

    import httpx

    from app.services import library

    track = library.get_track(1)
    settings = {"base_url": "https://example.test/v1", "api_key": "sk-test", "model": "demo-llm", "enabled": True}
    monkeypatch.setattr(config, "get_ai_settings", lambda: settings)

    calls = []
    payload = {
        "summary": "一首关于童年幻想的暗色系歌曲",
        "style": "实验流行",
        "mood": "忧郁而躁动",
        "energy": 7,
        "themes": ["童年", "失真", "告别"],
        "lyrics": "歌词从梦境写到成长中的失望。",
        "sound": "钢琴与失真音色交替，副歌情绪爆发。",
        "scenes": ["夜晚独处", "深夜通勤"],
        "highlights": ["意象密集", "动态跨度大"],
        "references": ["暗色系独立流行"],
    }

    class FakeResp:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "```json\n" + json.dumps(payload, ensure_ascii=False) + "\n```"}}]}

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        return FakeResp()

    monkeypatch.setattr(httpx, "post", fake_post)
    res = song_analysis.analyze_track(track, use_api=True, save=False)
    assert res["engine"] == "llm" and res["model"] == "demo-llm" and res["fallback_reason"] == ""
    assert res["summary"] == payload["summary"] and res["themes"] == payload["themes"]
    assert calls and calls[0][0] == "https://example.test/v1/chat/completions"
    assert calls[0][1]["headers"]["Authorization"] == "Bearer sk-test"
    assert calls[0][1]["json"]["model"] == "demo-llm"
    user_msg = calls[0][1]["json"]["messages"][1]["content"]
    assert "夢を見たんだよ" in user_msg  # 歌词被送进模型

    # 模型返回非 JSON：不抛异常，降级本地规则并标记原因
    class BadResp(FakeResp):
        def json(self):
            return {"choices": [{"message": {"content": "抱歉，我无法分析"}}]}

    monkeypatch.setattr(httpx, "post", lambda *a, **k: BadResp())
    bad = song_analysis.analyze_track(track, use_api=True, save=False)
    assert bad["engine"] == "local" and bad["fallback_reason"] == "llm_unavailable"
    assert "無能" in bad["summary"]


def test_deepseek_preset_config_and_payload(monkeypatch, tmp_path):
    """DeepSeek 接入：预设保存自动补 deepseek-flash、规整 /v1、转发关闭思考 + JSON 输出。"""
    import json

    import httpx

    from app.services import library

    # 1) 只填地址 + Key（模型留空）：自动补 deepseek-flash，并把 /v1/ 规整成官方 base_url
    with TestClient(app) as client:
        res = client.post("/api/ai/config", json={
            "base_url": "https://api.deepseek.com/v1/", "api_key": "sk-ds-secret", "model": "",
        })
        body = res.json()
        assert res.status_code == 200
        assert body["enabled"] is True and body["provider"] == "deepseek"
        assert body["base_url"] == "https://api.deepseek.com" and body["model"] == "deepseek-flash"
        assert "sk-ds-secret" not in res.text
        assert config.is_deepseek("https://api.deepseek.com") and not config.is_deepseek("https://example.test/v1")
        # 歌词页与歌曲分析页都带 DeepSeek 预设按钮
        lyr = client.get("/lyrics/1").text
        assert 'data-ly-preset' in lyr and 'data-base="https://api.deepseek.com"' in lyr
        assert "data-model=\"deepseek-flash\"" in lyr and "data-model=\"deepseek-v4-pro\"" in lyr
        ai_page = client.get("/ai").text
        assert 'data-ai-preset="deepseek"' in ai_page and "deepseek-flash" in ai_page
        client.post("/api/ai/config", json={"clear": True})

    # 2) 没写配置文件、只在环境里放了 DEEPSEEK_API_KEY：按 DeepSeek 默认配置生效
    monkeypatch.setattr(config, "AI_CONFIG_PATH", tmp_path / "missing.json")
    monkeypatch.setattr(config, "AI_BASE_URL", config.DEEPSEEK_BASE_URL)
    monkeypatch.setattr(config, "AI_MODEL", config.DEEPSEEK_MODEL)
    monkeypatch.setattr(config, "AI_API_KEY", "sk-env")
    env = config.get_ai_settings()
    assert env["enabled"] is True and env["source"] == "env"
    assert env["base_url"] == "https://api.deepseek.com" and env["model"] == "deepseek-flash"

    # 3) 翻译请求：DeepSeek 域名带上 thinking=disabled 与 response_format=json_object；其它域名不带
    track = library.get_track(1)
    seen = []

    class FakeResp:
        def __init__(self, content):
            self.content = content

        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": self.content}}]}

    def fake_post(url, **kwargs):
        seen.append((url, kwargs["json"]))
        lines = json.loads(kwargs["json"]["messages"][1]["content"])["lines"]
        return FakeResp(json.dumps({"translations": [f"译<{i}>" for i in range(len(lines))]}, ensure_ascii=False))

    monkeypatch.setattr(httpx, "post", fake_post)
    ds = {"base_url": "https://api.deepseek.com", "api_key": "sk-test", "model": "deepseek-flash", "enabled": True}
    monkeypatch.setattr(config, "get_ai_settings", lambda: ds)
    translation.translate(track, lang="zh", save=False)
    assert seen[-1][0] == "https://api.deepseek.com/chat/completions"
    assert seen[-1][1]["model"] == "deepseek-flash"
    assert seen[-1][1]["thinking"] == {"type": "disabled"}
    assert seen[-1][1]["response_format"] == {"type": "json_object"}

    seen.clear()
    other = {"base_url": "https://example.test/v1", "api_key": "sk-test", "model": "demo-llm", "enabled": True}
    monkeypatch.setattr(config, "get_ai_settings", lambda: other)
    translation.translate(track, lang="zh", save=False)
    assert seen[-1][0] == "https://example.test/v1/chat/completions"
    assert "thinking" not in seen[-1][1] and "response_format" not in seen[-1][1]


def test_ai_config_endpoint_saves_and_masks_key():
    """页面「API 设置」保存到本机文件，接口不回显 API Key；清除后回退 .env。"""
    with TestClient(app) as client:
        assert client.get("/api/ai/config").json()["enabled"] is False
        res = client.post("/api/ai/config", json={
            "base_url": "https://example.test/v1/", "api_key": "sk-secret-value", "model": "demo-model",
        })
        assert res.status_code == 200
        body = res.json()
        assert body["enabled"] is True and body["has_api_key"] is True and body["source"] == "file"
        assert body["base_url"] == "https://example.test/v1" and body["model"] == "demo-model"
        assert "sk-secret-value" not in res.text
        assert "sk-secret-value" not in client.get("/api/ai/config").text
        assert config.AI_CONFIG_PATH.exists()
        assert "sk-secret-value" in config.AI_CONFIG_PATH.read_text(encoding="utf-8")
        assert client.get("/api/health").json()["ai_enabled"] is True

        # 留空 API Key 再次保存：保持原 Key，不会把它清掉
        again = client.post("/api/ai/config", json={"base_url": "https://example.test/v1", "model": "demo-model2"}).json()
        assert again["has_api_key"] is True and again["model"] == "demo-model2"
        assert config.get_ai_settings()["api_key"] == "sk-secret-value"

        cleared = client.post("/api/ai/config", json={"clear": True}).json()
        assert cleared["enabled"] is False and cleared["source"] == "none"
        assert not config.AI_CONFIG_PATH.exists()
        assert client.get("/api/health").json()["ai_enabled"] is False


def test_weekly_report_shape():
    report = analytics.weekly_report()
    assert len(report["daily"]) == 7
    assert report["total_min"] > 0
    assert "小时" in report["total_text"]
    assert 0 <= report["peak_idx"] <= 6
    assert 0 < report["max_minutes"] <= max(d["minutes"] for d in report["daily"])
    assert report["top_artist"] and report["top_track"]
    assert report["keywords"] and report["ai_summary"]


def test_lrc_parse_and_demo_lyrics_sync():
    """LRC 解析：多时间戳展开、元数据标签跳过、间奏空行丢弃；演示曲读到内嵌同步歌词。"""
    parsed = lyrics.parse_lrc(
        "[ti:测试]\n[ar:某人]\n[00:01.50]第一句\n[00:05.000][00:10.25]副歌\n[00:08.00]\n"
        "[00:12:5]冒号毫秒\n[00:00.20]作词 : 署名\n[00:00.80]编曲 : 署名\n"
    )
    assert parsed["synced"] is True
    texts = [line["text"] for line in parsed["lines"]]
    assert texts.count("副歌") == 2
    assert "测试" not in texts and "某人" not in texts
    assert "作词 : 署名" not in texts and "编曲 : 署名" not in texts  # 带时间戳的署名行也跳过
    assert [line["t"] for line in parsed["lines"]] == [1.5, 5.0, 10.25, 12.5]

    plain = lyrics.parse_lrc("没有时间戳的第一行\n\n第二行")
    assert plain["synced"] is False
    assert [line["text"] for line in plain["lines"]] == ["没有时间戳的第一行", "第二行"]
    assert all(line["t"] is None for line in plain["lines"])

    from app.services import library

    track = library.all_tracks()[0]
    got = lyrics.get_lyrics(track)
    assert got["synced"] is True and got["lines"]
    assert "夢を見たんだよ" in [line["text"] for line in got["lines"]]
    first_sung = next(line for line in got["lines"] if line["text"] == "夢を見たんだよ")
    assert 9.5 < first_sung["t"] < 10.5
    # 演示曲内嵌 LRC 开头两行是「作词 / 作曲 : 高橋國光」署名，不算歌词：第一句就是第一句唱词
    assert got["lines"][0]["text"] == "夢を見たんだよ"
    assert not any("作词" in line["text"] or "作曲" in line["text"] for line in got["lines"])


def test_lyrics_translation_service_without_api(monkeypatch):
    """未配置 AI 接口：翻译如实报 not_configured，不编造译文；不支持的语言 / 无歌词也如实报错。"""
    import pytest

    from app.services import library

    track = library.get_track(1)
    disabled = {"base_url": "", "api_key": "", "model": "", "enabled": False, "source": "none"}
    monkeypatch.setattr(config, "get_ai_settings", lambda: disabled)
    with pytest.raises(translation.TranslateError) as err:
        translation.translate(track, lang="zh", save=False)
    assert err.value.code == "not_configured"
    assert "AI" in err.value.message

    with pytest.raises(translation.TranslateError) as err:
        translation.translate(track, lang="xx", save=False)
    assert err.value.code == "bad_lang"

    empty = {"id": 9999, "title": "无歌词", "artist": "x", "audio": "/media/none.mp3"}
    with pytest.raises(translation.TranslateError) as err:
        translation.translate(empty, lang="zh", save=False)
    assert err.value.code == "no_lyrics"


def test_lyrics_translation_calls_llm_dedupes_and_aligns_lines(monkeypatch):
    """翻译：去重后送模型、译文按原顺序对回每一句、行数不符会重试、仍不符则报错。"""
    import json

    import httpx
    import pytest

    from app.services import library

    track = library.get_track(1)
    got = lyrics.get_lyrics(track)
    texts = [line["text"] for line in got["lines"]]
    unique = list(dict.fromkeys(texts))
    assert len(unique) < len(texts)  # 演示曲有重复句（副歌 / 多时间戳），应去重后再送模型

    settings = {"base_url": "https://example.test/v1", "api_key": "sk-test", "model": "demo-llm", "enabled": True}
    monkeypatch.setattr(config, "get_ai_settings", lambda: settings)
    calls = []

    class FakeResp:
        def __init__(self, content):
            self.content = content

        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": self.content}}]}

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        body = json.loads(kwargs["json"]["messages"][1]["content"])
        assert body["target_language"] == "简体中文"
        lines = body["lines"]
        payload = {"translations": [f"译文<{i}>" for i in range(len(lines))]}
        return FakeResp("```json\n" + json.dumps(payload, ensure_ascii=False) + "\n```")

    monkeypatch.setattr(httpx, "post", fake_post)
    res = translation.translate(track, lang="zh", save=False)
    assert res["engine"] == "llm" and res["model"] == "demo-llm" and res["cached"] is False
    assert res["lang"] == "zh" and res["langLabel"] == "中文" and res["sourceLang"] == "ja"
    assert len(res["translations"]) == len(texts) == res["lines"]
    # 去重后只发一次；重复句映射到同一句译文
    assert len(calls) == 1 and calls[0][0] == "https://example.test/v1/chat/completions"
    sent = json.loads(calls[0][1]["json"]["messages"][1]["content"])["lines"]
    assert sent == unique
    by_text = {text: f"译文<{i}>" for i, text in enumerate(unique)}
    assert res["translations"] == [by_text[text] for text in texts]
    # 相同原文的句子译文一致（取任意一句重复出现的歌词）
    rep = next(t for t in unique if texts.count(t) > 1)
    first = texts.index(rep)
    dup = texts.index(rep, first + 1)
    assert res["translations"][first] == res["translations"][dup] == by_text[rep]

    # 第一次返回行数不对 → 自动重试一次并成功
    calls.clear()
    state = {"n": 0}

    def flaky_post(url, **kwargs):
        calls.append(url)
        state["n"] += 1
        body = json.loads(kwargs["json"]["messages"][1]["content"])
        if state["n"] == 1:
            return FakeResp('{"translations": ["只有一句"]}')
        payload = {"translations": [f"重试<{i}>" for i in range(len(body["lines"]))]}
        return FakeResp(json.dumps(payload, ensure_ascii=False))

    monkeypatch.setattr(httpx, "post", flaky_post)
    ok = translation.translate(track, lang="zh", save=False)
    assert len(calls) == 2 and ok["translations"][0] == "重试<0>"

    # 两次都少行：报错，不硬凑译文
    monkeypatch.setattr(httpx, "post", lambda *a, **k: FakeResp('{"translations": ["只有一句"]}'))
    with pytest.raises(translation.TranslateError) as err:
        translation.translate(track, lang="zh", save=False)
    assert err.value.code == "llm_unavailable"

    # 接口抛网络错误：转成可读错误
    def boom(*a, **k):
        raise RuntimeError("connection refused")

    monkeypatch.setattr(httpx, "post", boom)
    with pytest.raises(translation.TranslateError) as err:
        translation.translate(track, lang="zh", save=False)
    assert err.value.code == "llm_unavailable" and "connection refused" in err.value.message


def test_lyrics_translation_cache_invalidates_with_lyrics(tmp_path, monkeypatch):
    """译文缓存：同一歌词指纹命中；歌词变化后签名不一致自动失效。"""
    from app.core import database

    db = tmp_path / "translation.db"
    monkeypatch.setattr(config, "DB_PATH", db)
    database.init_db()
    texts_a = ["夢を見たんだよ", "夢を見たんだよ", "朝が来る"]
    texts_b = ["夢を見たんだよ", "別の歌詞"]
    sig = translation.signature_of(texts_a)
    translation._save_cache(1, "zh", "llm", "demo-llm", sig, {"translations": ["我做了个梦", "我做了个梦", "清晨到来"]})

    hit = translation.get_cached(1, "zh", texts_a)
    assert hit and hit["cached"] is True and len(hit["translations"]) == 3
    assert hit["translations"][0] == "我做了个梦" and hit["model"] == "demo-llm"
    assert translation.get_cached(1, "zh", texts_b) is None  # 歌词变了 → 旧缓存作废
    assert translation.get_cached(1, "en", texts_a) is None   # 不同语种互不影响


def test_lyrics_translate_api_and_controls(monkeypatch):
    """接口：未配置 AI → 400 not_configured；曲目不存在 → 404；歌词页有翻译入口、前奏提示与配置面板。"""
    disabled = {"base_url": "", "api_key": "", "model": "", "enabled": False, "source": "none"}
    monkeypatch.setattr(config, "get_ai_settings", lambda: disabled)
    with TestClient(app) as client:
        res = client.post("/api/lyrics/translate", json={"track_id": 1, "lang": "zh"})
        assert res.status_code == 400
        detail = res.json()["detail"]
        assert detail["code"] == "not_configured" and detail["message"]
        assert client.post("/api/lyrics/translate", json={"track_id": 9999}).status_code == 404
        res = client.post("/api/lyrics/translate", json={"track_id": 1, "lang": "xx"})
        assert res.status_code == 400 and res.json()["detail"]["code"] == "bad_lang"

        lyrics_page = client.get("/lyrics/1").text
        assert "data-ly-translate" in lyrics_page and "data-ly-lang" in lyrics_page
        assert "data-ly-ai-panel" in lyrics_page and "data-ly-ai-form" in lyrics_page
        assert "data-ly-intro" in lyrics_page
        assert '"defaultLang": "zh"' in lyrics_page and '"sourceLang": "ja"' in lyrics_page
        assert '"aiEnabled": false' in lyrics_page
        # 默认目标是中文（日文歌词），下拉框含 4 个语种
        for label in ("中文", "English", "日本語", "한국어"):
            assert f">{label}</option>" in lyrics_page


def test_pages_and_api_smoke():
    with TestClient(app) as client:
        home = client.get("/")
        assert home.status_code == 200
        assert "现在就听" in home.text
        # 封面取色卡已从页面移除（取色只作为主题与 /api/tracks/{id}/palette 数据保留）
        assert "封面取色" not in home.text
        assert "theme-wu-neng" in home.text
        # 品牌已改为「一」，旧品牌字样不再出现
        assert "Monet Music" not in home.text and "莫奈音乐" not in home.text

        player = client.get("/player/1")
        assert player.status_code == 200
        assert "無能" in player.text and "theme-wu-neng" in player.text
        assert "封面取色" not in player.text and "看歌词" not in player.text

        for path, marker in [("/library", "资料库"), ("/report", "本周回顾"), ("/ai", "歌曲分析")]:
            res = client.get(path)
            assert res.status_code == 200 and marker in res.text

        # 歌词页入口只保留「单击歌曲」：首页与资料库的歌曲都指向 /lyrics/{id}，侧栏不再有歌词导航
        assert 'href="/lyrics/1"' in home.text
        library_html = client.get("/library").text
        assert 'href="/lyrics/1"' in library_html
        assert 'href="/player/1" data-track-id' not in library_html and 'href="/player/1" data-track-id' not in home.text
        assert 'class="nav-item" href="/lyrics"' not in library_html

        # 底部播放栏里的歌曲指向全屏歌词页（单击播放栏歌曲进入歌词界面）
        assert 'class="pb-now" href="/lyrics/1" data-pb-link' in home.text
        assert 'class="pb-now" href="/lyrics/1" data-pb-link' in library_html
        # 页面数据改成 application/json 数据块（SPA 导航时直接解析，不用 eval），不再用 window.MONET 内联脚本
        assert '<script type="application/json" id="monet-data">' in home.text
        assert "window.MONET" not in home.text

        lyrics_page = client.get("/lyrics/1")
        assert lyrics_page.status_code == 200
        assert "歌词 · 無能" in lyrics_page.text
        # 动态歌词动画舞台 + 隐藏的逐句歌词数据；歌词设置界面（样式网格 / 参数面板）已移除
        assert "data-lyrics-root" in lyrics_page.text and "data-ly-stage" in lyrics_page.text
        assert "data-ly-source" in lyrics_page.text and "夢を見たんだよ" in lyrics_page.text
        assert "ly-doodle" in lyrics_page.text and "ly-blob" in lyrics_page.text
        assert "ly-style-grid" not in lyrics_page.text and "data-ly-panel" not in lyrics_page.text
        assert "歌词样式" not in lyrics_page.text and "data-ly-range" not in lyrics_page.text
        # 歌词页全屏：舞台容器带 is-stage（固定盖住侧栏与播放条），顶部浮层有退出按钮
        assert 'class="screen lyrics is-stage"' in lyrics_page.text
        assert 'data-ly-back' in lyrics_page.text and 'ly-topbar' in lyrics_page.text
        assert client.get("/lyrics").status_code == 200
        assert client.get("/lyrics/9999").status_code == 404

        analysis_page = client.get("/ai?track_id=1")
        assert analysis_page.status_code == 200
        assert "API 设置" in analysis_page.text and "analysis-summary" in analysis_page.text
        assert "歌曲分析 · 一" in analysis_page.text

        assert client.get("/player/9999").status_code == 404
        assert client.get("/api/health").json()["status"] == "ok"
        tracks = client.get("/api/tracks").json()
        assert len(tracks) >= 1 and tracks[0]["id"] == 1
        pal = client.get("/api/tracks/1/palette").json()
        assert pal["seed"]["hex"].startswith("#")
        assert pal["light"]["accent-fill"] and pal["dark"]["accent-fill"]
        # 歌词舞台配色随调色板接口一起返回，并以内联 --ly-* 变量渲染到舞台上
        assert set(pal["stage"]) == STAGE_KEYS
        assert f"--ly-blob: {pal['stage']['blob']};" in lyrics_page.text
        assert f"--ly-line: {pal['stage']['line']};" in lyrics_page.text
        weekly = client.get("/api/report/weekly").json()
        assert weekly["total_min"] == report_total()
        analysis = client.post("/api/ai/analyze", json={"track_id": 1, "force": True}).json()
        assert analysis["track_id"] == 1 and analysis["engine"] == "local"
        assert analysis["summary"] and analysis["themes"] and analysis["scenes"]
        assert client.get("/api/ai/analysis/1").json()["signature"] == analysis["signature"]
        assert client.post("/api/ai/analyze", json={"track_id": 9999}).status_code == 404
        assert client.get("/api/ai/analysis/9999").status_code == 404


def test_no_lyrics_page_shows_instrumental_message(monkeypatch):
    """无歌词曲目：舞台显示「纯音乐请欣赏」，徽标写「纯音乐」，隐藏翻译入口，舞台仍用封面取色渲染。"""
    from app import main

    monkeypatch.setattr(main.lyrics, "get_lyrics", lambda track: {"source": "none", "lines": [], "synced": False})
    with TestClient(app) as client:
        res = client.get("/lyrics/1")
        assert res.status_code == 200
        html = res.text
        assert "纯音乐请欣赏" in html
        assert "这首歌还没有歌词" not in html and "暂无歌词" not in html
        assert "· 纯音乐" in html  # 顶部徽标：曲名 · 纯音乐
        assert "data-ly-instrumental" in html and "ly-eq" in html
        # 无歌词时不出翻译按钮、配置面板、歌词数据与逐句脚本
        assert "data-ly-translate" not in html and "data-ly-ai-panel" not in html
        assert "data-ly-source" not in html and "data-ly-intro" not in html
        # 舞台配色依然来自封面取色
        stage = client.get("/api/tracks/1/palette").json()["stage"]
        assert f"--ly-blob: {stage['blob']};" in html and "--ly-ink:" in html


def test_home_picker_fan_and_lyrics_glass_stage():
    """选歌台：3D 封面扇面（克隆补位），不再压悬浮信息卡；歌词页：玻璃面板 + 封面扇面 + 取色变量。"""
    with TestClient(app) as client:
        home = client.get("/").text
        assert "data-picker" in home and "data-fan-deck" in home
        # 曲目不足 7 首时复制 5 轮补满扇面（如 3 首 → 15 张卡片），但「已选中」只标当前曲目
        from app.services import library

        tracks = library.all_tracks()
        expected_cards = len(tracks) * (5 if len(tracks) < 7 else 1)
        assert home.count("data-fan-card") == expected_cards
        # 主界面不再有悬浮小信息卡：选中的歌由居中封面承载，点它直接进歌词
        assert "pick-tile" not in home and "data-pick-go" not in home
        assert 'data-lyrics-url="/lyrics/1"' in home and ">無能</b>" in home
        assert 'data-seed="#B0AC8E"' in home
        assert "任意格式" in home and "封面取色" not in home

        page = client.get("/lyrics/1").text
        assert "ly-panel" in page and "ly-sheet" in page and "ly-info" in page
        assert "data-ly-count" in page and "data-ly-bar" in page
        assert "data-ly-intro" in page and "ly-typo" in page
        assert "--ly-glow:" in page and "--ly-glow-deep:" in page
        assert "粉笔字" not in page and "ly-defs" not in page
        # 新歌词排版不再用散点绝对定位的旧舞台（镜头 / 拍立得取景）
        assert "data-ly-camera" not in page
        # 本机可能额外上传过歌曲（如《Flower Dance, Pt. 2》《Dark》）：有第二首时也验证它出现在扇面并能打开歌词页
        if len(tracks) > 1:
            second = tracks[1]
            assert second["title"] in home
            assert "ly-panel" in client.get(f"/lyrics/{second['id']}").text


def test_picker_morph_transition_and_first_line_wait_state():
    """交互契约：选歌台点封面进歌词时卡片先短暂悬浮、换页后飞到左侧卡面落位；歌词首句在时间戳之前以等待态预显，到点原地高亮。"""
    js = (config.STATIC_DIR / "js" / "app.js").read_text(encoding="utf-8")
    css = (config.STATIC_DIR / "css" / "desktop.css").read_text(encoding="utf-8")
    # 选歌台 → 歌词：转场层克隆选中卡内容 → 抬起悬浮（is-lifting）→ 换页后量左侧 .ly-sheet--1 的位置飞过去（is-flying）→ 落位交叉溶解（is-card-landed）
    assert "morph: card" in js and "startPickerMorph" in js and "MORPH_SWAP_MS" in js and "MORPH_FLY_MS" in js
    assert "is-lifting" in js and "is-flying" in js and "is-card-landed" in js
    assert "ly-stack .ly-sheet--1" in js and "el.innerHTML = sleeve.innerHTML" in js
    assert "is-lyrics-enter" in js and "is-revealing" in js
    assert ".pick-morph" in css and ".picker.is-picking" in css
    assert ".pick-morph.is-lifting" in css and ".pick-morph.is-flying" in css
    assert "ly-stage-fade" in css and "is-card-landed .ly-stack .ly-sheet--1" in css
    assert "ly-stage-in" not in css and "is-expanding" not in js
    # 主界面小玻璃信息卡的样式与事件都已清掉
    assert ".pick-tile" not in css and "data-pick-go" not in js and "data-pick-title" not in js
    # 歌词首句：前奏阶段不再是一片空白，而是以 is-wait 等待态预显第一句；到点去掉等待态加 is-in
    assert "function showWait" in js and "is-wait" in js and "showWait();" in js
    assert ".ly-phrase.is-wait .ly-row" in css and "showPhrase(idx, cur);" in js
    # 等待态是暗淡轻虚焦，不是高亮；高亮态才带发光字晕与发光竖条
    assert "opacity: 0.34" in css and "scaleY(0)" in css and ".ly-phrase.is-in .ly-rows::before" in css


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


def test_desktop_only_shell_without_mobile_layout():
    """纯桌面端作品：无手机 PWA / 响应式折叠，窄窗口只给提示，也不留局域网分享入口。"""
    with TestClient(app) as client:
        home = client.get("/")
        assert home.status_code == 200
        assert 'rel="manifest"' not in home.text
        assert "mobile-web-app-capable" not in home.text
        assert "apple-mobile-web-app-capable" not in home.text
        assert "/static/icons/apple-touch-icon.png" not in home.text
        assert client.get("/static/manifest.json").status_code == 404

    css = (ROOT / "static" / "css" / "desktop.css").read_text(encoding="utf-8")
    for mobile in ("max-width: 900px", "max-width: 960px", "max-width: 560px"):
        assert f"@media ({mobile})" not in css
    assert "@media (max-width: 899px)" in css and "桌面端作品" in css
    assert not (ROOT / "run-phone.bat").exists()
    run_src = (ROOT / "run.py").read_text(encoding="utf-8")
    assert "--lan" not in run_src and "_lan_ip" not in run_src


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
