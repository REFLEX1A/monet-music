"""莫奈取色（Monet Palette）。

流程：封面图 → 量化聚类 → 选「种子色」→ 由种子色推导明/暗两套色调（tone）。
输出一组 CSS 变量，前端通过覆盖 `--primary` 等变量实现整站实时换肤。

设计取舍（可在文档中说明）：
- 用 Pillow 的中位切分量化（median cut）做颜色聚类，无需 numpy / sklearn；
- 选色公式综合「饱和度 × 像素占比 × 明度适中性」，避免抽到黑/白/灰；
- 色调生成用 HSL 近似 Material You 的 tonal palette，语义变量命名保持一致。
"""
from __future__ import annotations

import colorsys
from pathlib import Path

from PIL import Image


def _hex(r: int, g: int, b: int) -> str:
    return "#{:02X}{:02X}{:02X}".format(r, g, b)


def hsl_hex(h: float, s: float, l: float) -> str:
    """HSL(0-360, 0-1, 0-1) -> #RRGGBB。"""
    r, g, b = colorsys.hls_to_rgb((h % 360) / 360.0, max(0.0, min(1.0, l)), max(0.0, min(1.0, s)))
    return _hex(round(r * 255), round(g * 255), round(b * 255))


def extract_seed(cover_path: str | Path) -> dict:
    """从封面图提取种子色（主色）。"""
    img = Image.open(cover_path).convert("RGB").resize((96, 96))
    quant = img.quantize(colors=12, method=Image.Quantize.MEDIANCUT)
    raw_palette = quant.getpalette()
    total = 96 * 96
    scored: list[tuple[float, float, float, float, tuple[int, int, int], float]] = []
    for count, idx in quant.getcolors():
        r, g, b = raw_palette[idx * 3 : idx * 3 + 3]
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        pop = count / total
        score = 0.55 * min(s, 0.9) + 0.25 * pop + 0.20 * max(0.0, 1 - abs(v - 0.55) * 0.9)
        if s < 0.14:  # 近灰色降权
            score *= 0.35
        if v < 0.07 or v > 0.97:  # 近纯黑 / 近纯白降权
            score *= 0.45
        scored.append((score, h * 360, s, v, (r, g, b), pop))
    scored.sort(key=lambda item: item[0], reverse=True)
    _, h, s, v, (r, g, b), pop = scored[0]
    return {"rgb": [r, g, b], "hex": _hex(r, g, b), "h": round(h, 1), "s": round(s, 3), "v": round(v, 3), "popularity": round(pop, 3)}


def build_scheme(seed: dict, dark: bool = False) -> dict[str, str]:
    """由种子色生成一套色调方案（语义变量）。"""
    h = seed["h"]
    s = max(seed["s"], 0.38)
    if not dark:
        p_s = min(max(s, 0.50), 0.74)
        return {
            "seed": seed["hex"],
            "primary": hsl_hex(h, p_s, 0.40),
            "on-primary": "#FFFFFF",
            "primary-container": hsl_hex(h, min(s, 0.80) * 0.78, 0.88),
            "on-primary-container": hsl_hex(h, min(s, 0.80), 0.20),
            "secondary": hsl_hex(h - 18, s * 0.42, 0.44),
            "secondary-container": hsl_hex(h - 12, s * 0.45, 0.90),
            "on-secondary-container": hsl_hex(h - 12, s * 0.60, 0.20),
            "tertiary": hsl_hex(h - 42, min(max(s * 0.85, 0.45), 0.72), 0.45),
            "tertiary-container": hsl_hex(h - 42, s * 0.55, 0.90),
            "on-tertiary-container": hsl_hex(h - 42, s * 0.70, 0.20),
            "surface": hsl_hex(h, min(s, 0.30) * 0.55, 0.975),
            "on-surface": hsl_hex(h, 0.18, 0.12),
            "on-surface-variant": hsl_hex(h, 0.14, 0.40),
            "surface-low": hsl_hex(h, min(s, 0.32) * 0.60, 0.955),
            "surface-container": hsl_hex(h, min(s, 0.34) * 0.65, 0.925),
            "surface-high": hsl_hex(h, min(s, 0.36) * 0.70, 0.895),
            "surface-highest": hsl_hex(h, min(s, 0.38) * 0.75, 0.86),
            "outline": hsl_hex(h, 0.10, 0.72),
            "outline-variant": hsl_hex(h, 0.12, 0.86),
            "grad-a": hsl_hex(h, min(s, 0.45), 0.93),
            "grad-b": hsl_hex(h + 34, min(s, 0.40), 0.87),
            "grad-c": hsl_hex(h - 28, min(s, 0.38), 0.94),
            "shadow": hsl_hex(h, min(s, 0.5), 0.30),
        }
    p_s = min(max(s, 0.45), 0.72)
    return {
        "seed": seed["hex"],
        "primary": hsl_hex(h, min(p_s, 0.66), 0.72),
        "on-primary": hsl_hex(h, p_s, 0.16),
        "primary-container": hsl_hex(h, min(p_s, 0.70), 0.34),
        "on-primary-container": hsl_hex(h, min(s, 0.50), 0.93),
        "secondary": hsl_hex(h - 14, s * 0.45, 0.72),
        "secondary-container": hsl_hex(h - 10, s * 0.42, 0.32),
        "on-secondary-container": hsl_hex(h, s * 0.40, 0.93),
        "tertiary": hsl_hex(h - 42, min(max(s * 0.80, 0.40), 0.70), 0.74),
        "tertiary-container": hsl_hex(h - 42, s * 0.50, 0.34),
        "on-tertiary-container": hsl_hex(h - 42, s * 0.40, 0.93),
        "surface": hsl_hex(h, min(s, 0.35) * 0.60, 0.075),
        "on-surface": hsl_hex(h, 0.15, 0.93),
        "on-surface-variant": hsl_hex(h, 0.14, 0.72),
        "surface-low": hsl_hex(h, min(s, 0.35) * 0.70, 0.11),
        "surface-container": hsl_hex(h, min(s, 0.35) * 0.75, 0.15),
        "surface-high": hsl_hex(h, min(s, 0.35) * 0.80, 0.195),
        "surface-highest": hsl_hex(h, min(s, 0.35) * 0.85, 0.25),
        "outline": hsl_hex(h, 0.14, 0.52),
        "outline-variant": hsl_hex(h, 0.16, 0.32),
        "grad-a": hsl_hex(h, min(s, 0.50), 0.22),
        "grad-b": hsl_hex(h + 40, min(s, 0.45), 0.14),
        "grad-c": hsl_hex(h - 25, min(s, 0.40), 0.10),
        "shadow": "#000000",
    }


def build_palette(cover_path: str | Path) -> dict:
    """封面 → 完整调色板（含明/暗两套与展示用色板）。"""
    seed = extract_seed(cover_path)
    light = build_scheme(seed, dark=False)
    dark = build_scheme(seed, dark=True)
    return {
        "seed": seed,
        "light": light,
        "dark": dark,
        "swatches": [light["primary"], light["tertiary"], light["secondary"], light["surface-highest"], dark["primary"]],
    }


def _vars_block(scheme: dict[str, str], indent: str = "  ") -> str:
    return "\n".join(f"{indent}--{k}: {v};" for k, v in scheme.items())


def themes_css(palettes: dict[str, dict]) -> str:
    """把全部主题写成 CSS：`.theme-{slug}`（亮色）与 `.theme-{slug}.scheme-dark`（暗色）。"""
    chunks = ["/* 自动生成：scripts/seed_demo.py → app.services.palette.themes_css（请勿手改） */"]
    for slug, pal in palettes.items():
        chunks.append(f".theme-{slug} {{\n{_vars_block(pal['light'])}\n}}")
        chunks.append(f".theme-{slug}.scheme-dark {{\n  color-scheme: dark;\n{_vars_block(pal['dark'])}\n}}")
    return "\n\n".join(chunks) + "\n"


def scheme_style(scheme: dict[str, str]) -> str:
    """内联 style 字符串，供复制粘贴或调试。"""
    return ";".join(f"--{k}:{v}" for k, v in scheme.items())
