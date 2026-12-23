"""导出视觉预览板：preview/board.html（自包含、图片已内联，可直接双击打开）。

用法：python scripts/export_preview.py
素材来源：preview/ 下的桌面端实机截图（home / player / flip-back / library / report / ai）。
"""
from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core import config  # noqa: E402

PALETTE_SLUG = "wu-neng"

SHOTS = [
    ("home.png", "首页 · 现在就听", "Apple 语义色 · Liquid Glass 侧栏与播放坞", True),
    ("player.png", "播放页 · 無能", "封面主题随曲目切换 · 翻面卡 · 播放记录", False),
    ("flip-back.png", "封面翻面 · 这首歌的背面", "真实播放记录聚合 · 不新增表", False),
    ("library.png", "资料库 · 任意格式上传", "MP3 / FLAC / WAV / M4A / AIFF / WMA …", False),
    ("report.png", "听歌报告 · 本周回顾", "周聚合 · 环比 · 每日分布 · AI 小结", False),
    ("ai.png", "歌曲分析 · 接入 API 的歌曲解读", "元数据 + 内嵌歌词 · LLM + Pydantic 校验 · 本地规则兜底", True),
    ("lyrics.png", "全屏动态歌词 · 严格跟歌同步", "点歌 / 点播放栏歌曲即入：整屏舞台（暗色网点底 + 手绘涂鸦 + 绿色色块 + 镜头缓推），前奏不提前出字、到点逐句入场，右上可开 AI 翻译字幕，切页不断播", True),
]

BOARD_CSS = """
*{box-sizing:border-box;margin:0;padding:0}
html{background:#F2F2F7}
body{background:#F2F2F7;color:#1D1D1F;font-family:-apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;-webkit-font-smoothing:antialiased}
.board{position:relative;width:1440px;margin:0 auto;padding:48px 56px 44px;overflow:hidden;background:#F2F2F7}
.b-head{display:flex;justify-content:space-between;align-items:flex-start;gap:36px}
.b-kicker{font-size:11.5px;font-weight:700;letter-spacing:2.4px;color:#6E6E73}
.b-brand{display:flex;align-items:center;gap:18px;margin-top:14px}
.b-mark{width:84px;height:84px;border-radius:20px;display:grid;place-items:center;background:#1D1D1F;color:#F2F2F7;
  font-family:ui-serif,"New York","Songti SC","STSong",serif;font-size:46px;line-height:1;font-weight:600}
.b-title{font-size:54px;font-weight:700;letter-spacing:-1.8px;line-height:1;color:#1D1D1F}
.b-title em{font-style:normal;color:#6D6424}
.b-cn{margin-top:10px;font-size:19px;font-weight:600;letter-spacing:.2px;color:#3A3A3C}
.b-desc{margin-top:12px;font-size:13px;color:#6E6E73;line-height:1.65;max-width:760px}
.b-badges{margin-top:14px;display:flex;gap:8px;flex-wrap:wrap}
.b-badge{font-size:11px;font-weight:600;color:#3A3A3C;padding:5px 11px;border-radius:20px;background:#FFFFFF;border:0.5px solid rgba(60,60,67,.18)}
.b-pals-wrap{flex:none;padding-top:2px}
.b-pals-label{font-size:10.5px;font-weight:700;letter-spacing:1.6px;color:#6E6E73;margin-bottom:8px}
.b-pals{display:flex;gap:10px}
.pal{width:176px;padding:10px;border-radius:20px;background:#FFFFFF;box-shadow:0 10px 24px -18px rgba(0,0,0,.35),0 0 0 0.5px rgba(60,60,67,.12)}
.pal-strip{display:flex;border-radius:12px;overflow:hidden;height:56px}
.pal-strip i{flex:1;display:block}
.pal small{margin-top:9px;display:block;font-size:11px;font-weight:700;color:#1D1D1F}
.pal b{display:block;margin-top:3px;font-size:9.5px;font-weight:600;color:#6E6E73;letter-spacing:.4px;font-variant-numeric:tabular-nums}
.pal span{display:block;margin-top:4px;font-size:10px;color:#6E6E73;line-height:1.45}
.b-grid{display:grid;grid-template-columns:1fr 1fr;gap:22px;margin-top:32px}
.b-slot{min-width:0}
.b-slot.wide{grid-column:1 / -1}
.b-label{display:flex;align-items:baseline;gap:8px;margin-bottom:10px;font-size:13.5px;font-weight:700;color:#1D1D1F}
.b-label b{font-size:11px;color:#8E8E93;letter-spacing:1.2px;font-weight:700}
.b-label span{font-size:12px;font-weight:500;color:#6E6E73}
.b-shot{border-radius:22px;overflow:hidden;background:#FFFFFF;box-shadow:0 24px 48px -32px rgba(0,0,0,.45),0 0 0 0.5px rgba(60,60,67,.14)}
.b-shot img{display:block;width:100%;height:auto}
.b-foot{display:flex;justify-content:space-between;align-items:center;margin-top:30px;font-size:11.5px;color:#6E6E73}
.b-foot b{color:#1D1D1F;font-weight:650}
@media (max-width:1439px){.board{zoom:.84}}
@media (max-width:1220px){.board{zoom:.70}}
@media (max-width:1020px){.board{zoom:.58}}
"""


def _data_uri(path: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def _palette_cards() -> str:
    palettes_file = config.DATA_DIR / "palettes.json"
    palettes = json.loads(palettes_file.read_text(encoding="utf-8")) if palettes_file.exists() else {}
    pal = palettes.get(PALETTE_SLUG)
    if not pal:
        return ""
    light, dark = pal["light"], pal["dark"]
    cards = [
        ("《無能》封面取色 · 亮色", f'SEED {pal["seed"]["hex"]} · ACCENT {light["accent"]}',
         f'强调文字 {light["accent-text"]}（对填充底 4.7:1）',
         [light["accent"], light["accent-text"], light["accent-fill"], light["surface-highest"], light["surface"]]),
        ("《無能》封面取色 · 暗色（跟随系统）", f'ACCENT {dark["accent"]} · ACCENT-TEXT {dark["accent-text"]}',
         f'强调文字 {dark["accent-text"]}（对填充底 8.2:1）',
         [dark["accent"], dark["accent-text"], dark["accent-fill"], dark["surface-highest"], dark["surface"]]),
    ]
    out = []
    for name, meta, note, colors in cards:
        strip = "".join(f'<i style="background:{c}"></i>' for c in colors)
        out.append(
            f'<div class="pal"><div class="pal-strip">{strip}</div>'
            f'<small>{name}</small><b>{meta}</b><span>{note}</span></div>'
        )
    return "".join(out)


def build_board() -> str:
    preview_dir = config.PREVIEW_DIR
    slots = []
    for idx, (filename, title, sub, wide) in enumerate(SHOTS, start=1):
        path = preview_dir / filename
        if not path.exists():
            continue
        shot = f'<div class="b-shot"><img src="{_data_uri(path)}" alt="{title}"></div>'
        slots.append(
            f'<div class="b-slot{" wide" if wide else ""}">'
            f'<div class="b-label"><b>{idx:02d}</b>{title}<span>{sub}</span></div>{shot}</div>'
        )

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>一 · 本地音乐播放器 — 桌面端视觉预览</title>
<style>
{BOARD_CSS}
</style>
</head>
<body>
<div class="board">
  <header class="b-head">
    <div>
      <div class="b-kicker">DATA SCIENCE × AI · COURSE PROJECT</div>
      <div class="b-brand"><span class="b-mark" aria-hidden="true">一</span><h1 class="b-title">一<em> · 本地音乐播放器</em></h1></div>
      <div class="b-cn">一首歌，一种颜色</div>
      <p class="b-desc">左侧玻璃侧栏 + 悬浮播放坞 · 支持上传任意格式音乐（MP3 / FLAC / WAV / M4A / AAC / OGG / AIFF / APE / WMA …）· 主题强调色由专辑封面实时提取，并保证文字对比度 ≥ 4.5:1 · 点一下歌曲或播放栏里的歌曲就进入全屏动态歌词：按 LRC 时间戳严格同步、前奏不提前出字，每句切成大字粉笔质感逐行入场、镜头缓推，还能调 AI 把当前句译成中 / 英 / 日 / 韩字幕；站内切换页面采用 SPA 导航，正在播的歌不中断 · 外观遵循 Apple HIG 语义色，明暗跟随系统</p>
      <div class="b-badges">
        <span class="b-badge">Python · FastAPI</span>
        <span class="b-badge">SQLite 曲库与播放事件</span>
        <span class="b-badge">Pillow 封面取色 + 对比度保障</span>
        <span class="b-badge">任意格式上传 · 必要时 ffmpeg 转 FLAC</span>
        <span class="b-badge">动态歌词 · LRC 严格同步 + AI 翻译字幕</span>
        <span class="b-badge">AI 歌曲分析 · LLM 结构化输出 + 本地规则兜底</span>
        <span class="b-badge">apple-design skill · Apple HIG</span>
      </div>
    </div>
    <div class="b-pals-wrap">
      <div class="b-pals-label">封面取色 · 种子色 → 强调色（亮 / 暗）</div>
      <div class="b-pals">{_palette_cards()}</div>
    </div>
  </header>
  <section class="b-grid">{''.join(slots)}</section>
  <footer class="b-foot">
    <span><b>一 0.9</b> · 首页 / 播放 / 歌词 / 资料库 / 歌曲分析 / 听歌报告 · 桌面端 1440px 实机截图</span>
    <span>演示曲《無能》版权归原作者所有，仅作课程演示 · 界面截图为真实渲染</span>
  </footer>
</div>
</body>
</html>
"""


def main() -> None:
    out = config.PREVIEW_DIR / "board.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build_board(), encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
