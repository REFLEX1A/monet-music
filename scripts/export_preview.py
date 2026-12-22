"""导出设计预览板：preview/board.html（自包含样式，可直接双击打开）。

用法：python scripts/export_preview.py
"""
from __future__ import annotations

import base64
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import main as web  # noqa: E402
from app.core import config  # noqa: E402

PALETTE_CARDS = [
    ("amber", "琥珀 · 暖橙", "LIGHT SCHEME"),
    ("jade", "青黛 · 冷青", "DARK SCHEME"),
    ("violet", "罗兰 · 紫调", "LIGHT SCHEME"),
]

BOARD_CSS = """
*{box-sizing:border-box;margin:0;padding:0}
html{background:#EFEAE2}
body{background:#EFEAE2;color:#1E1C19;font-family:-apple-system,BlinkMacSystemFont,"SF Pro Display","SF Pro Text","PingFang SC","Segoe UI","Microsoft YaHei",sans-serif;-webkit-font-smoothing:antialiased}
.board{position:relative;width:1400px;margin:0 auto;padding:46px 56px 46px;overflow:hidden;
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
.b-phones{display:flex;justify-content:center;gap:24px;margin-top:32px}
.b-slot{display:flex;flex-direction:column;align-items:center}
.b-label{display:flex;align-items:baseline;gap:8px;margin-bottom:12px;font-size:13.5px;font-weight:700;color:#2E2923}
.b-label b{font-size:11px;color:#B5A794;letter-spacing:1.2px;font-weight:700}
.b-label span{font-size:12px;font-weight:600;color:#9A8F80}
.b-device{padding:10px;border-radius:58px;background:#0C0C0E;box-shadow:0 42px 70px -34px rgba(35,25,15,.58),inset 0 0 0 2px #1F1F22,0 0 0 1px rgba(255,255,255,.06)}
.b-device .screen{display:block}
.b-foot{display:flex;justify-content:space-between;align-items:center;margin-top:32px;font-size:11.5px;color:#8B8175}
.b-foot b{color:#4A4238;font-weight:650}
@media (max-width:1439px){.board{zoom:.84}}
@media (max-width:1220px){.board{zoom:.70}}
@media (max-width:1020px){.board{zoom:.58}}
"""


def _screen(name: str, ctx: dict) -> str:
    html = web.templates.env.get_template(f"screens/{name}.html").render(**ctx)
    return html.replace("/static/", "../static/")


def _inline_assets(html: str) -> str:
    """把 ../static 下的图片内联为 data URI，使导出文件可离线独立打开。"""
    cache: dict[str, str] = {}

    def repl(match: re.Match) -> str:
        rel = match.group(1)
        if rel not in cache:
            path = config.STATIC_DIR / rel
            if not path.exists():
                return match.group(0)
            mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
            cache[rel] = f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")
        return cache[rel]

    return re.sub(r"\.\./static/([A-Za-z0-9_./-]+\.(?:png|jpg|jpeg))", repl, html)


def build_board() -> str:
    ios_css = (config.STATIC_DIR / "css" / "ios.css").read_text(encoding="utf-8")
    themes_css = (config.STATIC_DIR / "css" / "themes.css").read_text(encoding="utf-8")

    home_ctx = web.home_context()
    home_ctx["preview_mode"] = True
    home_html = _screen("_home", home_ctx)

    player_ctx = web.player_context(2)  # 青黛夜航
    player_ctx["preview_mode"] = True
    player_ctx["favorite"] = True
    player_html = _screen("_player", player_ctx)

    report_ctx = web.report_context()
    report_ctx["preview_mode"] = True
    report_html = _screen("_report", report_ctx)

    palettes = web.palettes()
    pal_cards = []
    for slug, name, mode in PALETTE_CARDS:
        pal = palettes[slug]
        sw = pal["swatches"]
        strip = "".join(f'<i style="background:{c}"></i>' for c in sw)
        pal_cards.append(
            f'<div class="pal"><div class="pal-strip">{strip}</div>'
            f'<small>{name}</small><b>{mode} · {pal["seed"]["hex"]}</b></div>'
        )

    slots = [
        ("01", "首页", "Home · 琥珀亮色调色板", home_html),
        ("02", "播放页", "Now Playing · 青黛深色调色板", player_html),
        ("03", "听歌报告", "Report · 罗兰亮色调色板", report_html),
    ]
    slot_html = "".join(
        f'<div class="b-slot"><div class="b-label"><b>{no}</b>{title}<span>{sub}</span></div>'
        f'<div class="b-device">{screen}</div></div>'
        for no, title, sub, screen in slots
    )

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Monet Music · 莫奈音乐 — 视觉预览</title>
<style>
{ios_css}
{themes_css}
{BOARD_CSS}
</style>
</head>
<body>
<div class="board">
  <header class="b-head">
    <div>
      <div class="b-kicker">DATA SCIENCE × AI · COURSE PROJECT</div>
      <h1 class="b-title">Monet <em>Music</em></h1>
      <div class="b-cn">莫奈音乐 · SwiftUI 风格本地音乐播放器</div>
      <p class="b-desc">大标题 / 分组卡片 / 毛玻璃材质 / 底部标签栏 · 主题色由专辑封面实时提取（莫奈取色）</p>
      <div class="b-badges">
        <span class="b-badge">Python · FastAPI</span>
        <span class="b-badge">SQLite 播放事件</span>
        <span class="b-badge">Pillow 莫奈取色</span>
        <span class="b-badge">LLM 结构化输出 + 规则兜底</span>
      </div>
    </div>
    <div class="b-pals-wrap">
      <div class="b-pals-label">莫奈取色 · 封面 → 种子色 → 色调</div>
      <div class="b-pals">{''.join(pal_cards)}</div>
    </div>
  </header>
  <section class="b-phones">{slot_html}</section>
  <footer class="b-foot">
    <span><b>Monet Music 0.2</b> · 首页 / 播放 / 资料库 / AI 电台 / 听歌报告</span>
    <span>示例封面与音频由程序生成 · 无版权素材 · AIGC 界面素材：程序绘制</span>
  </footer>
</div>
</body>
</html>
"""


def main() -> None:
    out = config.PREVIEW_DIR / "board.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(_inline_assets(build_board()), encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
