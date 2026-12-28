"""封面取色（Cover Palette）。

流程：封面图 → 量化聚类 → 选「种子色」→ 由种子色推导明/暗两套色调（tone）。
输出一组 CSS 变量，前端通过覆盖 `--primary` 等变量实现整站实时换肤。

设计取舍（可在文档中说明）：
- 用 Pillow 的中位切分量化（median cut）做颜色聚类，无需 numpy / sklearn；
- 选色公式综合「饱和度 × 像素占比 × 明度适中性」，避免抽到灰白；
- 近黑 / 近灰的封面判为中性色（如《Dark》），不旋转色相、不拉高饱和，直接沿用黑灰白配色；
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


def _linear(channel: float) -> float:
    channel /= 255.0
    return channel / 12.92 if channel <= 0.03928 else ((channel + 0.055) / 1.055) ** 2.4


def luminance(hex_color: str) -> float:
    """WCAG 相对亮度（0-1）。"""
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _linear(r) + 0.7152 * _linear(g) + 0.0722 * _linear(b)


def contrast_ratio(fg: str, bg: str) -> float:
    """WCAG 2.x 对比度：(L1 + 0.05) / (L2 + 0.05)。"""
    a, b = luminance(fg), luminance(bg)
    if a < b:
        a, b = b, a
    return round((a + 0.05) / (b + 0.05), 2)


# 中性判定阈值：通道极差 < 5%（≈13/255）或明度 < 10%（近黑）时，肉眼看到的是黑/灰，
# HSV 里的色相与饱和度来自量化噪声，不能当作真实色相使用。
_NEUTRAL_CHROMA = 0.05
_NEUTRAL_VALUE = 0.10


def is_neutral_seed(seed: dict) -> bool:
    """种子色是否近似无彩（黑 / 灰）。

    极暗或极灰的颜色在 HSV 里仍会算出不小的饱和度与任意色相（如《Dark》封面的
    #141611：s=0.23、h=84°）；若照常 +38° 并拉高饱和，会凭空造出荧光绿。
    这类封面按中性色处理，界面沿用黑灰白。
    """
    if "neutral" in seed:
        return bool(seed["neutral"])
    rgb = seed.get("rgb")
    if rgb:
        chroma = (max(rgb) - min(rgb)) / 255
        return chroma < _NEUTRAL_CHROMA or seed.get("v", 1.0) < _NEUTRAL_VALUE
    return seed.get("s", 1.0) < _NEUTRAL_CHROMA or seed.get("v", 1.0) < _NEUTRAL_VALUE


def _fit_contrast(h: float, s: float, light_start: float, *, against: str, minimum: float, darker: bool) -> str:
    """从给定明度出发逐步调暗/调亮，直到与底色达到目标对比度（WCAG 2.1 AA 文本 4.5:1）。"""
    level = light_start
    step = -0.005 if darker else 0.005
    for _ in range(200):
        color = hsl_hex(h, s, level)
        if contrast_ratio(color, against) >= minimum:
            return color
        if (darker and level <= 0.04) or (not darker and level >= 0.98):
            return color
        level += step
    return hsl_hex(h, s, level)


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
    chroma = (max(r, g, b) - min(r, g, b)) / 255
    neutral = chroma < _NEUTRAL_CHROMA or v < _NEUTRAL_VALUE
    return {
        "rgb": [r, g, b], "hex": _hex(r, g, b), "h": round(h, 1), "s": round(s, 3), "v": round(v, 3),
        "popularity": round(pop, 3), "chroma": round(chroma, 3), "neutral": neutral,
    }


# accent-text 的最坏情况底色：--fill-2 叠在页面/卡片底上（选中导航项、胶囊标签、MP3 强调标签都用它做底）
_LIGHT_TINT = "#E3E3E9"  # rgba(120, 120, 128, 0.12) over #F2F2F7
_DARK_TINT = "#323234"   # rgba(120, 120, 128, 0.24) over #1C1C1E


def _mono_scheme(seed: dict, dark: bool) -> dict[str, str]:
    """中性（黑 / 灰）封面的配色：只保留极弱的色偏，不拉高饱和度，也不旋转色相。"""
    h = seed["h"]
    mono = lambda l, s=0.04: hsl_hex(h, s, l)  # noqa: E731
    if not dark:
        return {
            "seed": seed["hex"],
            "primary": mono(0.16), "on-primary": "#FFFFFF",
            "primary-container": mono(0.88), "on-primary-container": mono(0.16),
            "secondary": mono(0.34), "secondary-container": mono(0.90), "on-secondary-container": mono(0.18),
            "tertiary": mono(0.28), "tertiary-container": mono(0.91), "on-tertiary-container": mono(0.16),
            "surface": mono(0.975, 0.02), "on-surface": mono(0.12, 0.03), "on-surface-variant": mono(0.40, 0.03),
            "surface-low": mono(0.955, 0.03), "surface-container": mono(0.925, 0.03),
            "surface-high": mono(0.895, 0.03), "surface-highest": mono(0.86, 0.03),
            "outline": mono(0.72, 0.03), "outline-variant": mono(0.86, 0.03),
            "grad-a": mono(0.93), "grad-b": mono(0.87), "grad-c": mono(0.94), "shadow": mono(0.20),
            # 亮色界面用近黑做强调色（墨色按钮 / 选中态），对比度同样按 WCAG AA 拟合
            "accent": mono(0.16, 0.05),
            "accent-text": _fit_contrast(h, 0.05, 0.18, against=_LIGHT_TINT, minimum=4.6, darker=True),
            "accent-fill": _fit_contrast(h, 0.05, 0.20, against="#FFFFFF", minimum=4.6, darker=True),
            "accent-on": "#FFFFFF",
        }
    return {
        "seed": seed["hex"],
        "primary": mono(0.90), "on-primary": mono(0.14),
        "primary-container": mono(0.30), "on-primary-container": mono(0.93),
        "secondary": mono(0.80), "secondary-container": mono(0.28), "on-secondary-container": mono(0.92),
        "tertiary": mono(0.72), "tertiary-container": mono(0.30), "on-tertiary-container": mono(0.92),
        "surface": mono(0.075, 0.02), "on-surface": mono(0.93, 0.02), "on-surface-variant": mono(0.72, 0.03),
        "surface-low": mono(0.11, 0.03), "surface-container": mono(0.15, 0.03),
        "surface-high": mono(0.195, 0.03), "surface-highest": mono(0.25, 0.03),
        "outline": mono(0.52, 0.03), "outline-variant": mono(0.32, 0.03),
        "grad-a": mono(0.20), "grad-b": mono(0.14), "grad-c": mono(0.10), "shadow": "#000000",
        # 暗色界面用柔和的灰白做强调色，像黑胶封面的烫银字
        "accent": mono(0.88, 0.05),
        "accent-text": _fit_contrast(h, 0.05, 0.88, against=_DARK_TINT, minimum=4.6, darker=False),
        "accent-fill": _fit_contrast(h, 0.05, 0.30, against="#FFFFFF", minimum=4.6, darker=True),
        "accent-on": "#FFFFFF",
    }


def build_scheme(seed: dict, dark: bool = False) -> dict[str, str]:
    """由种子色生成一套色调方案（语义变量）。"""
    if is_neutral_seed(seed):
        return _mono_scheme(seed, dark)
    h = seed["h"]
    s = max(seed["s"], 0.38)
    if not dark:
        p_s = min(max(s, 0.50), 0.74)
        a_s = min(max(s, 0.50), 0.70)
        scheme = {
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
            # 界面强调色（Apple HIG 语义）：accent 用于焦点环/图标；
            # accent-text 对最坏情况底色（--fill-2 叠页面底 _LIGHT_TINT）≥ 4.6:1（留取整余量）；
            # accent-fill 承载白字 ≥ 4.6:1（由 _fit_contrast 逐步调暗保证）
            "accent": hsl_hex(h, a_s, 0.45),
            "accent-text": _fit_contrast(h, a_s, 0.42, against=_LIGHT_TINT, minimum=4.6, darker=True),
            "accent-fill": _fit_contrast(h, a_s, 0.40, against="#FFFFFF", minimum=4.6, darker=True),
            "accent-on": "#FFFFFF",
        }
        return scheme
    p_s = min(max(s, 0.45), 0.72)
    a_s = min(max(s, 0.45), 0.68)
    scheme = {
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
        # 暗色：accent-text 对最坏情况底色（--fill-2 叠卡片底 _DARK_TINT）≥ 4.6:1（逐步提亮）；
        # accent-fill 承载白字 ≥ 4.6:1（逐步调暗）
        "accent": hsl_hex(h, a_s, 0.70),
        "accent-text": _fit_contrast(h, a_s, 0.72, against=_DARK_TINT, minimum=4.6, darker=False),
        "accent-fill": _fit_contrast(h, min(a_s, 0.62), 0.46, against="#FFFFFF", minimum=4.6, darker=True),
        "accent-on": "#FFFFFF",
    }
    return scheme


def stage_scheme(seed: dict) -> dict[str, str]:
    """由种子色推导全屏歌词舞台的「莫奈」配色（深色画布 + 撞色水彩 + 粉笔字）。

    - 画布：种子色低饱和压暗（深色舞台，歌词始终保持浅色，不随系统明暗切换）；
    - 水彩色块：种子色相 +38° 的邻近色（《無能》偏橄榄 → 嫩绿，红橙封面 → 暖金）；
    - 涂鸦线条 / 网点：种子色相 -40° / -32° 的互补色（《無能》→ 暖棕，红橙封面 → 玫瑰粉）；
    - 粉笔字：种子色相微染的米白；
    - 中性（黑 / 灰）封面：炭黑底 + 灰白水彩，不生成彩色色块。
    """
    h = seed["h"]
    if is_neutral_seed(seed):
        # 中性封面：舞台用炭黑底 + 灰白水彩，不生成彩色色块
        return {
            "ink": hsl_hex(h, 0.02, 0.95),
            "chalk": hsl_hex(h, 0.02, 0.94),
            "line": hsl_hex(h, 0.03, 0.55),
            "dot": hsl_hex(h, 0.03, 0.70),
            "page-bg": hsl_hex(h, 0.03, 0.13),
            "bg-core": hsl_hex(h, 0.03, 0.20),
            "bg-mid": hsl_hex(h, 0.03, 0.16),
            "bg-deep": hsl_hex(h, 0.03, 0.13),
            "bg-top": hsl_hex(h, 0.03, 0.18),
            "bg-mid2": hsl_hex(h, 0.03, 0.14),
            "bg-bottom": hsl_hex(h, 0.03, 0.11),
            "blob-hi": hsl_hex(h, 0.03, 0.91),
            "blob": hsl_hex(h, 0.04, 0.78),
            "blob-mid": hsl_hex(h, 0.04, 0.72),
            "blob-deep": hsl_hex(h, 0.04, 0.64),
            "blob-shade": hsl_hex(h, 0.04, 0.56),
        }
    blob_h = (h + 38) % 360
    return {
        "ink": hsl_hex(h, 0.38, 0.95),
        "chalk": hsl_hex(h, 0.32, 0.94),
        "line": hsl_hex(h - 40, 0.23, 0.52),
        "dot": hsl_hex(h - 32, 0.46, 0.72),
        "page-bg": hsl_hex(h, 0.08, 0.15),
        "bg-core": hsl_hex(h, 0.10, 0.225),
        "bg-mid": hsl_hex(h, 0.09, 0.18),
        "bg-deep": hsl_hex(h, 0.08, 0.145),
        "bg-top": hsl_hex(h, 0.09, 0.20),
        "bg-mid2": hsl_hex(h, 0.08, 0.155),
        "bg-bottom": hsl_hex(h, 0.08, 0.12),
        "blob-hi": hsl_hex(blob_h, 0.62, 0.89),
        "blob": hsl_hex(blob_h, 0.55, 0.74),
        "blob-mid": hsl_hex(blob_h, 0.50, 0.68),
        "blob-deep": hsl_hex(blob_h, 0.45, 0.61),
        "blob-shade": hsl_hex(blob_h + 2, 0.42, 0.53),
    }


def glass_scheme(seed: dict) -> dict[str, str]:
    """由种子色推导「玻璃质感」界面（选歌台 / 歌词舞台）的发光配色。

    取种子色相 +38° 的邻近色作为玻璃高光色相（与 stage 的水彩色块同源），
    饱和度和明度拉高，用于黑底上的辉光、选中卡片着色与玻璃边缘；另给一组
    低饱和的雾面与墨色，保证白色 / 深色文字都落在深色玻璃上时对比度充足。
    中性（黑 / 灰）封面不生成彩色辉光，改用灰白发光与炭灰雾面。
    """
    h = seed["h"]
    if is_neutral_seed(seed):
        # 中性封面：黑底上用灰白辉光，不产生绿色 / 彩色光晕
        return {
            "glow": hsl_hex(h, 0.04, 0.86),
            "glow-hi": hsl_hex(h, 0.03, 0.94),
            "glow-deep": hsl_hex(h, 0.05, 0.46),
            "glow-soft": hsl_hex(h, 0.04, 0.64),
            "tint": hsl_hex(h, 0.04, 0.14),
            "edge": hsl_hex(h, 0.04, 0.74),
            "ink": hsl_hex(h, 0.02, 0.96),
            "mist": hsl_hex(h, 0.03, 0.60),
        }
    gh = (h + 38) % 360
    return {
        "glow": hsl_hex(gh, 0.76, 0.52),
        "glow-hi": hsl_hex(gh, 0.86, 0.70),
        "glow-deep": hsl_hex(gh, 0.72, 0.30),
        "glow-soft": hsl_hex(gh, 0.50, 0.44),
        "tint": hsl_hex(gh, 0.48, 0.13),
        "edge": hsl_hex(gh, 0.62, 0.62),
        "ink": hsl_hex(gh, 0.30, 0.95),
        "mist": hsl_hex((h - 32) % 360, 0.46, 0.52),
    }


def build_palette(cover_path: str | Path) -> dict:
    """封面 → 完整调色板（明/暗两套 + 展示色板 + 歌词舞台配色 + 玻璃界面发光配色）。"""
    seed = extract_seed(cover_path)
    light = build_scheme(seed, dark=False)
    dark = build_scheme(seed, dark=True)
    return {
        "seed": seed,
        "light": light,
        "dark": dark,
        "swatches": [light["primary"], light["tertiary"], light["secondary"], light["surface-highest"], dark["primary"]],
        "stage": stage_scheme(seed),
        "glass": glass_scheme(seed),
    }


_THEME_KEYS = ("seed", "accent", "accent-text", "accent-fill", "accent-on")


def _theme_block(scheme: dict[str, str], indent: str = "  ") -> str:
    return "\n".join(f"{indent}--{k}: {scheme[k]};" for k in _THEME_KEYS if k in scheme)


def themes_css(palettes: dict[str, dict]) -> str:
    """把全部主题写成 CSS：`.theme-{slug}`（亮色）+ 同选择器的暗色媒体查询。

    只输出界面真正要用的强调色（Apple HIG 语义：accent / accent-text / accent-fill / accent-on），
    中性色由 desktop.css 的语义色板按系统外观提供，二者互不覆盖。
    """
    chunks = ["/* 自动生成：scripts/seed_demo.py → app.services.palette.themes_css（请勿手改） */"]
    for slug, pal in palettes.items():
        light, dark = pal["light"], pal["dark"]
        chunks.append(f".theme-{slug} {{\n{_theme_block(light)}\n}}")
        chunks.append(
            "@media (prefers-color-scheme: dark) {\n"
            f"  .theme-{slug} {{\n{_theme_block(dark, '    ')}\n  }}\n"
            "}"
        )
    return "\n\n".join(chunks) + "\n"


def scheme_style(scheme: dict[str, str]) -> str:
    """内联 style 字符串，供复制粘贴或调试。"""
    return ";".join(f"--{k}:{v}" for k, v in scheme.items())
