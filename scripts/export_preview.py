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

PALETTE_CARDS = [
    ("amber", "琥珀 · 暖橙", "LIGHT SCHEME"),
    ("jade", "青黛 · 冷青", "DARK SCHEME"),
    ("violet", "罗兰 · 紫调", "LIGHT SCHEME"),
]

SHOTS = [
    ("home.png", "首页 · 现在就听", "Home · 琥珀亮色调色板", True),
    ("player.png", "播放页 · 青黛夜航", "Now Playing · 青黛深色调色板", False),
    ("flip-back.png", "封面翻面 · 这首歌的背面", "真实播放记录聚合 · 不新增表", False),
    ("library.png", "资料库 · 无损音乐上传", "FLAC / WAV / AIFF / ALAC / APE / WV", False),
    ("report.png", "听歌报告 · 本周回顾", "Report · 罗兰亮色调色板", False),
    ("ai.png", "AI 电台 · 自然语言选歌", "LLM + Pydantic 校验 + 规则兜底", True),
]

BOARD_CSS = """
*{box-sizing:border-box;margin:0;padding:0}
html{background:#EFEAE2}
body{background:#EFEAE2;color:#1E1C19;font-family:"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;-webkit-font-smoothing:antialiased}
.board{position:relative;width:1440px;margin:0 auto;padding:48px 56px 44px;overflow:hidden;
  background:radial-gradient(760px 440px at 10% 0%,#FBEEE0 0%,transparent 62%),
             radial-gradient(700px 480px at 94% 4%,#E5EBF2 0%,transparent 60%),
             radial-gradient(760px 540px at 82% 102%,#EFE3F0 0%,transparent 58%),#F2EEE7}
.b-head{display:flex;justify-content:space-between;align-items:flex-start;gap:36px}
.b-kicker{font-size:11.5px;font-weight:700;letter-spacing:2.4px;color:#9A8F80}
.b-title{margin-top:12px;font-size:54px;font-weight:800;letter-spacing:-1.8px;line-height:1;color:#1F1B17}
.b-title em{font-style:normal;color:#AF491D}
.b-cn{margin-top:13px;font-size:19px;font-weight:700;letter-spacing:.2px;color:#3B352E}
.b-desc{margin-top:6px;font-size:13px;color:#7D7468;line-height:1.6}
.b-badges{margin-top:14px;display:flex;gap:8px;flex-wrap:wrap}
.b-badge{font-size:11px;font-weight:600;color:#5B5248;padding:5px 10px;border-radius:20px;background:rgba(255,255,255,.68);border:1px solid rgba(60,50,38,.10)}
.b-pals-wrap{flex:none;padding-top:2px}
.b-pals-label{font-size:10.5px;font-weight:700;letter-spacing:1.6px;color:#9A8F80;margin-bottom:8px}
.b-pals{display:flex;gap:10px}
.pal{width:106px;padding:8px;border-radius:18px;background:rgba(255,255,255,.72);box-shadow:0 12px 26px -20px rgba(60,40,20,.5),inset 0 0 0 1px rgba(60,40,20,.06)}
.pal-strip{display:flex;flex-direction:column;border-radius:11px;overflow:hidden;height:62px}
.pal-strip i{flex:1;display:block}
.pal small{margin-top:7px;display:block;font-size:10.5px;font-weight:700;color:#3B352E}
.pal b{display:block;margin-top:2px;font-size:9px;font-weight:650;color:#9A8F80;letter-spacing:.6px}
.b-grid{display:grid;grid-template-columns:1fr 1fr;gap:22px;margin-top:32px}
.b-slot{min-width:0}
.b-slot.wide{grid-column:1 / -1}
.b-label{display:flex;align-items:baseline;gap:8px;margin-bottom:10px;font-size:13.5px;font-weight:700;color:#2E2923}
.b-label b{font-size:11px;color:#B5A794;letter-spacing:1.2px;font-weight:700}
.b-label span{font-size:12px;font-weight:600;color:#9A8F80}
.b-shot{border-radius:18px;overflow:hidden;background:#fff;box-shadow:0 30px 50px -34px rgba(35,25,15,.55),0 0 0 1px rgba(60,50,38,.08)}
.b-shot img{display:block;width:100%;height:auto}
.b-foot{display:flex;justify-content:space-between;align-items:center;margin-top:30px;font-size:11.5px;color:#8B8175}
.b-foot b{color:#4A4238;font-weight:650}
@media (max-width:1439px){.board{zoom:.84}}
@media (max-width:1220px){.board{zoom:.70}}
@media (max-width:1020px){.board{zoom:.58}}
"""


def _data_uri(path: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def _palette_cards() -> str:
    palettes_file = config.DATA_DIR / "palettes.json"
    palettes = json.loads(palettes_file.read_text(encoding="utf-8")) if palettes_file.exists() else {}
    cards = []
    for slug, name, mode in PALETTE_CARDS:
        pal = palettes.get(slug)
        if not pal:
            continue
        strip = "".join(f'<i style="background:{c}"></i>' for c in pal["swatches"])
        cards.append(
            f'<div class="pal"><div class="pal-strip">{strip}</div>'
            f'<small>{name}</small><b>{mode} · {pal["seed"]["hex"]}</b></div>'
        )
    return "".join(cards)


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
<title>Monet Music · 莫奈音乐 — 桌面版视觉预览</title>
<style>
{BOARD_CSS}
</style>
</head>
<body>
<div class="board">
  <header class="b-head">
    <div>
      <div class="b-kicker">DATA SCIENCE × AI · COURSE PROJECT</div>
      <h1 class="b-title">Monet <em>Music</em></h1>
      <div class="b-cn">莫奈音乐 · 电脑端本地音乐播放器</div>
      <p class="b-desc">左侧导航 + 常驻播放条 · 无损音乐上传（FLAC / WAV / AIFF / ALAC / APE / WV）· 主题色由专辑封面实时提取（莫奈取色）</p>
      <div class="b-badges">
        <span class="b-badge">Python · FastAPI</span>
        <span class="b-badge">SQLite 曲库与播放事件</span>
        <span class="b-badge">Pillow 莫奈取色</span>
        <span class="b-badge">无损上传 · ffmpeg 无损转码</span>
        <span class="b-badge">LLM 结构化输出 + 规则兜底</span>
      </div>
    </div>
    <div class="b-pals-wrap">
      <div class="b-pals-label">莫奈取色 · 封面 → 种子色 → 色调</div>
      <div class="b-pals">{_palette_cards()}</div>
    </div>
  </header>
  <section class="b-grid">{''.join(slots)}</section>
  <footer class="b-foot">
    <span><b>Monet Music 0.3</b> · 首页 / 播放 / 资料库 / AI 电台 / 听歌报告 · 桌面端 1440px 实机截图</span>
    <span>示例封面与音频由程序生成 · 无版权素材 · 界面素材为程序绘制</span>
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
