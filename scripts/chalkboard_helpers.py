"""Reusable 300 DPI hand-drawn chalkboard & annotated code-card helpers for video-to-ppt.

Designed to harmonize with ppt-master's warm-paper `sketch-notes` palette (#FAF9F6 / #1C2B3A /
#9B3B48 / #3E6B65) while delivering vivid, unobstructed classroom lightboard illustrations,
true token-level syntax-highlighted code explanation cards, declarative diagram templates,
exact SVG-slot aspect-ratio sizing, and automated layout overlap detection.

Usage (Python):
    import sys
    sys.path.insert(0, "<path-to-video-to-ppt>/scripts")
    import chalkboard_helpers as ch

Usage (Declarative JSON CLI):
    python chalkboard_helpers.py --spec diagram.json [--out out.png] [--strict-layout]
    python chalkboard_helpers.py --list-templates
    python chalkboard_helpers.py --selftest <output_dir>
"""

import argparse
import json
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

try:
    from pygments import lex as _pyg_lex
    from pygments.lexers import get_lexer_by_name as _pyg_get_lexer, PythonLexer as _PygPythonLexer
    from pygments.token import Token as _PygToken
    _HAS_PYGMENTS = True
except ImportError:
    _HAS_PYGMENTS = False


# =============================================================================
# Fonts & Harmonized Palette
# =============================================================================

plt.rcParams["font.sans-serif"] = [
    "Microsoft YaHei", "PingFang SC", "Hiragino Sans GB",
    "Noto Sans CJK SC", "WenQuanYi Micro Hei", "SimHei", "DejaVu Sans",
]
plt.rcParams["axes.unicode_minus"] = False

HAND_FONT = [
    "KaiTi", "Kaiti SC", "STKaiti", "AR PL UKai CN",
    "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "WenQuanYi Micro Hei", "DejaVu Sans",
]
NUM_FONT = [
    "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC",
    "WenQuanYi Micro Hei", "DejaVu Sans",
]
CODE_FONT = [
    "Consolas", "JetBrains Mono", "Menlo", "Monaco", "DejaVu Sans Mono",
    "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC",
]

# Sketch-notes harmonized palette
BG = "#FFFFFF"
PAPER = "#FAF9F6"
SAND = "#F1EFEA"
NAVY = "#1C2B3A"
BURG = "#9B3B48"
BURG_SOFT = "#F5E4E7"
SAGE = "#3E6B65"
SAGE_SOFT = "#E3ECEA"
BODY = "#26323F"
MUTED = "#5B6673"
DIV = "#C9C3B8"

# Vivid chalkboard palette (harmonized with Primary #1C2B3A — default `sketch-chalk` theme)
BOARD_BG = "#16222E"
BOARD_EDGE = "#2D4154"
BOARD_DASH = "#395268"
BOARD_CARD = "#1D2D3D"
CHALK_W = "#F7F5EE"
CHALK_MINT = "#7CE6CF"
CHALK_CORAL = "#FF96A4"
CHALK_GOLD = "#FFE07D"
CHALK_MUTED = "#A7B7C7"
CODE_COMMENT = "#8FA3B8"

DEFAULT_THEME = "sketch-chalk"

THEMES = {
    "sketch-chalk": {
        "name": "sketch-chalk",
        "description": "暖纸手绘笔记 × 深墨蓝黑板（默认，配合 ppt-master sketch-notes）",
        "canvas_bg": "#FFFFFF",
        "board_bg": "#16222E",
        "board_edge": "#2D4154",
        "board_dash": "#395268",
        "board_card": "#1D2D3D",
        "board_pill_bg": "#233648",
        "board_bar_bg": "#203345",
        "board_delta_bg": "#25384B",
        "ink": "#F7F5EE",
        "accent_1": "#7CE6CF",
        "accent_2": "#FF96A4",
        "accent_3": "#FFE07D",
        "muted": "#A7B7C7",
        "badge_text_on_accent": "#16222E",
        "code_bg": "#16222E",
        "code_edge": "#2D4154",
        "code_dash": "#395268",
        "code_pill_bg": "#233648",
        "code_band_bg": "#223446",
        "code_lineno": "#6E7F91",
        "code_ink": "#F7F5EE",
        "code_keyword": "#FF96A4",
        "code_func": "#7CE6CF",
        "code_literal": "#FFE07D",
        "code_comment": "#8FA3B8",
        "ann_cycles": [
            ("#3E6B65", "#E3ECEA", "#7CE6CF"),
            ("#9B3B48", "#F5E4E7", "#FF96A4"),
            ("#1C2B3A", "#F1EFEA", "#FFE07D"),
        ],
        "ann_title": "#1C2B3A",
        "ann_body": "#26323F",
        "ann_badge_text": "#FAF9F6",
    },
    "whiteboard": {
        "name": "whiteboard",
        "description": "白底浅色手绘白板（适合打印讲义、极简白底论文风与高校浅色模板）",
        "canvas_bg": "#FFFFFF",
        "board_bg": "#FCFBF9",
        "board_edge": "#CBD5E1",
        "board_dash": "#E2E8F0",
        "board_card": "#F4F6F9",
        "board_pill_bg": "#EAF4F2",
        "board_bar_bg": "#FEF7E0",
        "board_delta_bg": "#FEF3C7",
        "ink": "#1E293B",
        "accent_1": "#0F766E",
        "accent_2": "#BE123C",
        "accent_3": "#B45309",
        "muted": "#64748B",
        "badge_text_on_accent": "#FFFFFF",
        "code_bg": "#F8FAFC",
        "code_edge": "#CBD5E1",
        "code_dash": "#E2E8F0",
        "code_pill_bg": "#EAF4F2",
        "code_band_bg": "#EFF6FF",
        "code_lineno": "#94A3B8",
        "code_ink": "#1E293B",
        "code_keyword": "#BE123C",
        "code_func": "#0F766E",
        "code_literal": "#B45309",
        "code_comment": "#64748B",
        "ann_cycles": [
            ("#0F766E", "#F0FDFA", "#0F766E"),
            ("#BE123C", "#FFF1F2", "#BE123C"),
            ("#1D4ED8", "#EFF6FF", "#1D4ED8"),
        ],
        "ann_title": "#0F172A",
        "ann_body": "#334155",
        "ann_badge_text": "#FFFFFF",
    },
    "academic-blue": {
        "name": "academic-blue",
        "description": "高校蓝白学术风（适配常见高校答辩/课题组深蓝模板与 IEEE 风格）",
        "canvas_bg": "#FFFFFF",
        "board_bg": "#F5F8FC",
        "board_edge": "#1E3A5F",
        "board_dash": "#B8CBE0",
        "board_card": "#FFFFFF",
        "board_pill_bg": "#E1ECF7",
        "board_bar_bg": "#E8F0FA",
        "board_delta_bg": "#FEF3C7",
        "ink": "#102A43",
        "accent_1": "#1D4ED8",
        "accent_2": "#C2410C",
        "accent_3": "#B45309",
        "muted": "#486581",
        "badge_text_on_accent": "#FFFFFF",
        "code_bg": "#102A43",
        "code_edge": "#1E3A5F",
        "code_dash": "#334E68",
        "code_pill_bg": "#1B3B5A",
        "code_band_bg": "#1B3B5A",
        "code_lineno": "#829AB1",
        "code_ink": "#F0F4F8",
        "code_keyword": "#FDA4AF",
        "code_func": "#7DD3FC",
        "code_literal": "#FDE047",
        "code_comment": "#9FB3C8",
        "ann_cycles": [
            ("#1D4ED8", "#EFF6FF", "#7DD3FC"),
            ("#C2410C", "#FFF7ED", "#FDA4AF"),
            ("#102A43", "#F0F4F8", "#FDE047"),
        ],
        "ann_title": "#102A43",
        "ann_body": "#243B53",
        "ann_badge_text": "#FFFFFF",
    },
    "dark-tech": {
        "name": "dark-tech",
        "description": "全深色科技风（适配暗黑 Keynote / NeurIPS 暗色幻灯片，无刺眼白底）",
        "canvas_bg": "#0D1117",
        "board_bg": "#161B22",
        "board_edge": "#30363D",
        "board_dash": "#262C36",
        "board_card": "#1C2330",
        "board_pill_bg": "#1F2937",
        "board_bar_bg": "#1E2430",
        "board_delta_bg": "#242B38",
        "ink": "#E6EDF3",
        "accent_1": "#58A6FF",
        "accent_2": "#FF7B72",
        "accent_3": "#F2CC60",
        "muted": "#8B949E",
        "badge_text_on_accent": "#0D1117",
        "code_bg": "#161B22",
        "code_edge": "#30363D",
        "code_dash": "#262C36",
        "code_pill_bg": "#1F2937",
        "code_band_bg": "#21262D",
        "code_lineno": "#6E7681",
        "code_ink": "#E6EDF3",
        "code_keyword": "#FF7B72",
        "code_func": "#58A6FF",
        "code_literal": "#F2CC60",
        "code_comment": "#8B949E",
        "ann_cycles": [
            ("#58A6FF", "#162030", "#58A6FF"),
            ("#FF7B72", "#2A1B20", "#FF7B72"),
            ("#F2CC60", "#262319", "#F2CC60"),
        ],
        "ann_title": "#E6EDF3",
        "ann_body": "#C9D1D9",
        "ann_badge_text": "#0D1117",
    },
}


def _hex_to_rgb(hex_str):
    s = str(hex_str).strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        return (30, 41, 59)
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def _rgb_to_hex(rgb):
    return "#{:02X}{:02X}{:02X}".format(*(max(0, min(255, int(round(c)))) for c in rgb))


def _mix_hex(c1, c2, ratio_c1=0.5):
    r1, g1, b1 = _hex_to_rgb(c1)
    r2, g2, b2 = _hex_to_rgb(c2)
    return _rgb_to_hex((
        r1 * ratio_c1 + r2 * (1.0 - ratio_c1),
        g1 * ratio_c1 + g2 * (1.0 - ratio_c1),
        b1 * ratio_c1 + b2 * (1.0 - ratio_c1),
    ))


def _hex_luminance(hex_str):
    r, g, b = [c / 255.0 for c in _hex_to_rgb(hex_str)]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _ensure_legible(hex_color, on_dark=False):
    """Adjust overly pale colors on light themes or overly dark colors on dark themes."""
    lum = _hex_luminance(hex_color)
    if not on_dark and lum > 0.62:
        return _mix_hex(hex_color, "#1E293B", 0.55)
    if on_dark and lum < 0.30:
        return _mix_hex(hex_color, "#F8FAFC", 0.55)
    return hex_color


def get_theme(theme=None, palette=None):
    """Resolve a theme name or dict plus optional custom palette overrides into a complete theme dict."""
    if isinstance(theme, dict):
        base_name = theme.get("base", DEFAULT_THEME)
        out = dict(THEMES.get(base_name, THEMES[DEFAULT_THEME]))
        out.update(theme)
    else:
        name = str(theme or DEFAULT_THEME).strip().lower()
        if name not in THEMES:
            raise ValueError(f"Unknown theme '{theme}'. Supported: {sorted(THEMES.keys())}")
        out = dict(THEMES[name])
    if palette:
        out.update(palette)
    return out


def theme_from_pptx(pptx_path):
    """Extract OOXML `ppt/theme/theme1.xml` colors from a native .pptx/.potx template into a compatible theme dict."""
    colors = {}
    try:
        with zipfile.ZipFile(pptx_path, "r") as zf:
            theme_files = [n for n in zf.namelist() if n.startswith("ppt/theme/theme") and n.endswith(".xml")]
            if theme_files:
                root = ET.fromstring(zf.read(sorted(theme_files)[0]))
                ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
                clr = root.find(".//a:clrScheme", ns)
                if clr is not None:
                    for tag in ("dk1", "lt1", "dk2", "lt2", "accent1", "accent2", "accent3", "accent4"):
                        el = clr.find(f"a:{tag}", ns)
                        if el is None:
                            continue
                        srgb = el.find("a:srgbClr", ns)
                        sys_c = el.find("a:sysClr", ns)
                        val = None
                        if srgb is not None and srgb.attrib.get("val"):
                            val = srgb.attrib["val"]
                        elif sys_c is not None and sys_c.attrib.get("lastClr"):
                            val = sys_c.attrib["lastClr"]
                        if val and len(val) == 6:
                            colors[tag] = f"#{val.upper()}"
    except Exception:
        return get_theme("whiteboard")

    lt1 = colors.get("lt1", "#FFFFFF")
    on_dark = _hex_luminance(lt1) < 0.35
    base = get_theme("dark-tech" if on_dark else "whiteboard")
    a1 = _ensure_legible(colors.get("accent1", base["accent_1"]), on_dark=on_dark)
    a2 = _ensure_legible(colors.get("accent2", base["accent_2"]), on_dark=on_dark)
    a3 = _ensure_legible(colors.get("accent3", base["accent_3"]), on_dark=on_dark)
    dk = colors.get("dk2", colors.get("dk1", base["ink"]))

    if on_dark:
        base.update({
            "name": f"pptx-dark({os.path.basename(str(pptx_path))})",
            "accent_1": a1,
            "accent_2": a2,
            "accent_3": a3,
            "code_func": a1,
            "code_keyword": a2,
            "code_literal": a3,
            "ann_cycles": [
                (a1, _mix_hex(a1, base["board_bg"], 0.16), a1),
                (a2, _mix_hex(a2, base["board_bg"], 0.16), a2),
                (a3, _mix_hex(a3, base["board_bg"], 0.16), a3),
            ],
        })
    else:
        edge = _ensure_legible(a1, on_dark=False)
        base.update({
            "name": f"pptx-light({os.path.basename(str(pptx_path))})",
            "board_bg": _mix_hex(a1, "#FFFFFF", 0.04),
            "board_edge": edge,
            "board_dash": _mix_hex(a1, "#FFFFFF", 0.25),
            "board_card": "#FFFFFF",
            "board_pill_bg": _mix_hex(a1, "#FFFFFF", 0.12),
            "board_bar_bg": _mix_hex(a3, "#FFFFFF", 0.12),
            "board_delta_bg": _mix_hex(a3, "#FFFFFF", 0.16),
            "ink": _ensure_legible(dk, on_dark=False),
            "accent_1": a1,
            "accent_2": a2,
            "accent_3": a3,
            "code_edge": edge,
            "code_pill_bg": _mix_hex(a1, "#FFFFFF", 0.12),
            "code_func": a1,
            "code_keyword": a2,
            "code_literal": a3,
            "ann_cycles": [
                (a1, _mix_hex(a1, "#FFFFFF", 0.08), a1),
                (a2, _mix_hex(a2, "#FFFFFF", 0.08), a2),
                (edge, _mix_hex(edge, "#FFFFFF", 0.08), edge),
            ],
            "ann_title": _ensure_legible(dk, on_dark=False),
        })
    return base


class LayoutOverlapError(RuntimeError):
    """Raised when strict_layout=True and check_overlaps detects collisions or clipping."""


def resolve_color(color, default=None, theme=None):
    """Resolve semantic color aliases ('white'/'ink', 'mint'/'accent1', 'coral'/'accent2', 'gold'/'accent3', 'muted')
    against the active theme, or pass through explicit hex colors untouched."""
    T = get_theme(theme)
    if not color:
        return default if default is not None else T["ink"]
    key = str(color).strip().lower()
    alias_map = {
        "white": T["ink"],
        "w": T["ink"],
        "ink": T["ink"],
        "primary": T["ink"],
        "mint": T["accent_1"],
        "green": T["accent_1"],
        "accent1": T["accent_1"],
        "accent_1": T["accent_1"],
        "positive": T["accent_1"],
        "coral": T["accent_2"],
        "red": T["accent_2"],
        "pink": T["accent_2"],
        "accent2": T["accent_2"],
        "accent_2": T["accent_2"],
        "warning": T["accent_2"],
        "gold": T["accent_3"],
        "yellow": T["accent_3"],
        "accent3": T["accent_3"],
        "accent_3": T["accent_3"],
        "highlight": T["accent_3"],
        "muted": T["muted"],
        "gray": T["muted"],
        "grey": T["muted"],
        "sage": SAGE,
        "burg": BURG,
        "burgundy": BURG,
        "navy": NAVY,
    }
    return alias_map.get(key, color)


def _has_cjk(text):
    return any("\u4e00" <= ch <= "\u9fff" or "\u3000" <= ch <= "\u303f" or "\uff00" <= ch <= "\uffef" for ch in text)


def _char_display_units(ch):
    if ord(ch) > 127:
        return 1.0
    if ch in "ilI1.,:;'|! ":
        return 0.38
    if ch in "mwMW@":
        return 0.72
    return 0.56


def _wrap_cjk(text, max_units):
    """Wrap mixed Chinese/English text cleanly by visual width units, preserving explicit newlines."""
    if not text or max_units <= 2:
        return text
    out_lines = []
    for para in str(text).split("\n"):
        if not para:
            out_lines.append("")
            continue
        cur = []
        units = 0.0
        i = 0
        n = len(para)
        while i < n:
            ch = para[i]
            # Keep contiguous ASCII word/number tokens intact when possible
            if ch.isascii() and not ch.isspace():
                j = i
                tok_u = 0.0
                while j < n and para[j].isascii() and not para[j].isspace():
                    tok_u += _char_display_units(para[j])
                    j += 1
                tok = para[i:j]
                if cur and units + tok_u > max_units and tok_u <= max_units:
                    out_lines.append("".join(cur).rstrip())
                    cur = [tok]
                    units = tok_u
                else:
                    cur.append(tok)
                    units += tok_u
                i = j
            else:
                u = _char_display_units(ch)
                if cur and units + u > max_units:
                    out_lines.append("".join(cur).rstrip())
                    if ch.isspace():
                        cur = []
                        units = 0.0
                    else:
                        cur = [ch]
                        units = u
                else:
                    cur.append(ch)
                    units += u
                i += 1
        if cur:
            out_lines.append("".join(cur).rstrip())
    return "\n".join(out_lines)


# =============================================================================
# Slot-Exact Canvas Sizing & Layout Collision Detection
# =============================================================================

def figsize_from_slot(slot_w, slot_h, base_width=None, min_width=6.4, max_width=13.5, min_height=2.6):
    """Compute matplotlib (width_in, height_in) matching an SVG <image> slot's exact aspect ratio.

    Passing `slot_size=(slot_w, slot_h)` from an SVG `<image width="W" height="H"/>` ensures
    the exported PNG has pixel ratio == slot_w / slot_h (`crop=no-crop`) with legible 300 DPI fonts.
    """
    if slot_w <= 0 or slot_h <= 0:
        raise ValueError(f"slot_w and slot_h must be positive, got ({slot_w}, {slot_h})")
    aspect = float(slot_w) / float(slot_h)
    if base_width is not None:
        w = float(base_width)
    elif slot_w >= 80:
        # SVG user units (e.g. 1140x480 on a 1280x720 canvas -> 11.4 x 4.8 in)
        w = max(min_width, min(max_width, float(slot_w) / 100.0))
    else:
        w = 10.8
    h = w / aspect
    if base_width is None and h < min_height:
        h = min_height
        w = h * aspect
    return (round(w, 4), round(h, 4))


def create_canvas(
    figsize=None,
    slot_size=None,
    dpi=300,
    facecolor=None,
    canvas_width=14.0,
    theme=None,
    transparent=False,
):
    """Create a 1:1 isotropic-unit figure & axes with exact aspect ratio (no tight-crop distortion).

    Returns (fig, ax, W, H) where W = canvas_width and H = W * (fig_h / fig_w).
    """
    T = get_theme(theme)
    if facecolor is None:
        facecolor = T["canvas_bg"]
    if slot_size is not None:
        figsize = figsize_from_slot(slot_size[0], slot_size[1])
    elif figsize is None:
        figsize = (11.4, 4.8)
    fw, fh = float(figsize[0]), float(figsize[1])
    W = float(canvas_width)
    H = W * (fh / fw)

    fig, ax = plt.subplots(figsize=(fw, fh), dpi=dpi)
    if transparent:
        fig.patch.set_facecolor("none")
        fig.patch.set_alpha(0.0)
        ax.set_facecolor("none")
        ax.patch.set_alpha(0.0)
    else:
        fig.patch.set_facecolor(facecolor)
        ax.set_facecolor(facecolor)
    fig.subplots_adjust(left=0.0, right=1.0, bottom=0.0, top=1.0)
    ax.set_xlim(0.0, W)
    ax.set_ylim(0.0, H)
    ax.axis("off")
    return fig, ax, W, H


def _pts_per_unit(fig, W):
    """Physical typographic points per 1.0 data unit along X (and Y since canvas is isotropic)."""
    return max(12.0, (float(fig.get_figwidth()) / float(W)) * 72.0)


def _scaled_fs(fig, base_pt, min_pt=6.5, max_scale=1.06):
    """Scale base font size moderately on narrow figures while keeping projector legibility."""
    scale = min(max_scale, max(0.76, float(fig.get_figwidth()) / 11.4))
    return max(min_pt, base_pt * scale)


def _measure_text_data(ax, renderer, inv, text, fontfamily, fontsize, fontweight="normal", linespacing=1.32):
    """Measure exact (width, height) of a text block in data coordinates via the active renderer."""
    if not text:
        return 0.0, 0.0
    t = ax.text(
        0.0, 0.0, str(text),
        fontsize=fontsize, fontfamily=fontfamily, fontweight=fontweight, linespacing=linespacing,
    )
    bb = t.get_window_extent(renderer=renderer)
    t.remove()
    p0 = inv.transform((bb.x0, bb.y0))
    p1 = inv.transform((bb.x1, bb.y1))
    return max(0.0, p1[0] - p0[0]), max(0.0, p1[1] - p0[1])


def _fit_text_box(
    ax,
    renderer,
    inv,
    text,
    max_w,
    max_h,
    fontfamily,
    init_fs,
    min_fs=5.5,
    fontweight="normal",
    linespacing=1.32,
    wrap=False,
    ppu=58.6,
):
    """Auto-wrap (optional) and shrink font size using real renderer metrics until text fits (max_w, max_h)."""
    fs = float(init_fs)
    raw = str(text or "")
    if not raw:
        return "", fs
    best_txt = raw
    for _ in range(18):
        if wrap:
            cjk_u_w = max(0.08, (fs * 1.08) / ppu)
            max_units = max(4.0, (max_w * 0.96) / cjk_u_w)
            cand = _wrap_cjk(raw, max_units)
        else:
            cand = raw
        w, h = _measure_text_data(ax, renderer, inv, cand, fontfamily, fs, fontweight=fontweight, linespacing=linespacing)
        best_txt = cand
        if w <= max_w and h <= max_h:
            return cand, fs
        if fs <= min_fs:
            return cand, min_fs
        ratio_w = (max_w / w) if w > max_w else 1.0
        ratio_h = (max_h / h) if h > max_h else 1.0
        step = min(0.92, max(0.75, min(ratio_w, ratio_h) * 0.96))
        fs = max(min_fs, fs * step)
    return best_txt, fs


def _tag_container(artist, x, y, w, h):
    """Attach a data-space container rectangle to a text artist for check_overlaps verification."""
    if artist is not None:
        artist._container_rect = (float(x), float(y), float(w), float(h))
    return artist


def _draw_bottom_bar(ax, renderer, inv, ppu, fig, x, y, w, h, text, color=None, theme=None):
    """Draw an auto-fitted bottom chalkboard takeaway bar guaranteed never to overflow."""
    T = get_theme(theme)
    col = resolve_color(color, T["accent_3"], theme=T)
    rbox(ax, x, y, w, h, T["board_bar_bg"], col, lw=1.1, r=0.10, zorder=3, pad=0.0)
    wrapped, fs = _fit_text_box(
        ax, renderer, inv, text,
        max_w=w - 0.36, max_h=h - 0.08,
        fontfamily=HAND_FONT, init_fs=_scaled_fs(fig, 10.5, min_pt=7.2),
        min_fs=6.0, fontweight="bold", linespacing=1.22, wrap=True, ppu=ppu,
    )
    t = hand_text(ax, x + w * 0.5, y + h * 0.5, wrapped, color=col, fontsize=fs, fontweight="bold", linespacing=1.22, zorder=6)
    _tag_container(t, x, y, w, h)
    return t


def _draw_pill_badge(ax, renderer, inv, ppu, fig, x, cy, text, bg_color, text_color=BOARD_BG, max_w=None, base_fs=8.4, min_h=0.28):
    """Draw a renderer-measured pill badge returning (actual_w, actual_h)."""
    fs = _scaled_fs(fig, base_fs, min_pt=6.4)
    tw, th = _measure_text_data(ax, renderer, inv, text, NUM_FONT, fs, fontweight="bold")
    pad_x = max(0.24, 14.0 / ppu)
    pad_y = max(0.08, 5.5 / ppu)
    bw = tw + pad_x
    if max_w is not None and bw > max_w:
        _, fs = _fit_text_box(ax, renderer, inv, text, max_w - pad_x * 0.7, max(min_h, th + pad_y), NUM_FONT, fs, min_fs=5.5, fontweight="bold")
        tw, th = _measure_text_data(ax, renderer, inv, text, NUM_FONT, fs, fontweight="bold")
        bw = min(max_w, tw + pad_x * 0.8)
    bh = max(min_h, th + pad_y)
    rbox(ax, x, cy - bh * 0.5, bw, bh, bg_color, "none", 0, r=min(0.08, bh * 0.28), zorder=4, pad=0.0)
    t = num_text(ax, x + bw * 0.5, cy, text, color=text_color, fontsize=fs, zorder=5)
    _tag_container(t, x, cy - bh * 0.5, bw, bh)
    return bw, bh


def _segment_intersects_bbox(p1, p2, x0, y0, x1, y1):
    """Exact 2D Liang-Barsky line-segment vs axis-aligned bounding-box intersection test."""
    dx = p2[0] - p1[0]
    dy = p2[1] - p1[1]
    t0, t1 = 0.0, 1.0
    for p, q in (
        (-dx, p1[0] - x0),
        (dx, x1 - p1[0]),
        (-dy, p1[1] - y0),
        (dy, y1 - p1[1]),
    ):
        if abs(p) < 1e-12:
            if q < 0.0:
                return False
        else:
            r = q / p
            if p < 0.0:
                if r > t1:
                    return False
                if r > t0:
                    t0 = r
            else:
                if r < t0:
                    return False
                if r < t1:
                    t1 = r
    return t0 <= t1


def _arrow_display_polylines(arr):
    """Extract display-coordinate polylines for a FancyArrowPatch (shaft curve + arrowhead)."""
    paths = []
    if hasattr(arr, "_get_path_in_displaycoord"):
        try:
            raw_paths, _ = arr._get_path_in_displaycoord()
            paths = list(raw_paths)
        except Exception:
            paths = []
    if not paths:
        try:
            p = arr.get_path()
            if p is not None and len(p.vertices) > 0:
                paths = [arr.get_transform().transform_path(p)]
        except Exception:
            paths = []

    polys = []
    for p in paths:
        try:
            for poly in p.to_polygons(closed_only=False):
                if len(poly) >= 2:
                    polys.append(poly)
        except Exception:
            if len(p.vertices) >= 2:
                polys.append(p.vertices)
    return polys


def check_overlaps(
    fig,
    ax,
    min_overlap_pt=1.5,
    clip_tol_pt=1.5,
    arrow_pad_pt=1.0,
    check_arrows=True,
    check_bounds=True,
    ignore_artists=None,
):
    """Detect text-text overlaps, text-arrow collisions, and canvas clipping in display space.

    Thresholds are specified in typographic points (DPI-independent).
    Returns a dict: {'ok', 'text_overlaps', 'text_clipped', 'arrow_collisions', 'issues'}.
    """
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    pt_px = float(fig.dpi) / 72.0
    min_ov_px = min_overlap_pt * pt_px
    clip_px = clip_tol_pt * pt_px
    arr_pad_px = arrow_pad_pt * pt_px
    ignored = set(ignore_artists or [])

    ax_bb = ax.get_window_extent(renderer=renderer)
    text_items = []
    for txt in ax.texts:
        if not txt.get_visible() or txt in ignored or getattr(txt, "_skip_overlap", False):
            continue
        raw = txt.get_text()
        if not raw or not raw.strip():
            continue
        bb = txt.get_window_extent(renderer=renderer)
        if bb.width <= 0.5 or bb.height <= 0.5:
            continue
        snippet = raw.strip().replace("\n", " / ")
        if len(snippet) > 28:
            snippet = snippet[:26] + "…"
        text_items.append({
            "artist": txt,
            "bbox": bb,
            "snippet": snippet,
            "group": getattr(txt, "_overlap_group", None),
        })

    text_overlaps = []
    text_clipped = []
    arrow_collisions = []
    container_overflows = []
    patch_clipped = []
    issues = []

    # 1. Text vs canvas bounds & text vs own container box
    if check_bounds:
        for item in text_items:
            bb = item["bbox"]
            clipped_edges = []
            if bb.x0 < ax_bb.x0 - clip_px:
                clipped_edges.append("left")
            if bb.x1 > ax_bb.x1 + clip_px:
                clipped_edges.append("right")
            if bb.y0 < ax_bb.y0 - clip_px:
                clipped_edges.append("bottom")
            if bb.y1 > ax_bb.y1 + clip_px:
                clipped_edges.append("top")
            if clipped_edges:
                entry = {"text": item["snippet"], "edges": clipped_edges}
                text_clipped.append(entry)
                issues.append(f"CLIPPED({','.join(clipped_edges)}): '{item['snippet']}'")

            crect = getattr(item["artist"], "_container_rect", None)
            if crect is not None:
                cx, cy, cw, ch = crect
                p0 = ax.transData.transform((cx, cy))
                p1 = ax.transData.transform((cx + cw, cy + ch))
                ov_edges = []
                if bb.x0 < p0[0] - clip_px:
                    ov_edges.append("left")
                if bb.x1 > p1[0] + clip_px:
                    ov_edges.append("right")
                if bb.y0 < p0[1] - clip_px:
                    ov_edges.append("bottom")
                if bb.y1 > p1[1] + clip_px:
                    ov_edges.append("top")
                if ov_edges:
                    entry = {"text": item["snippet"], "edges": ov_edges}
                    container_overflows.append(entry)
                    issues.append(f"CONTAINER_OVERFLOW({','.join(ov_edges)}): '{item['snippet']}'")

        # 1b. Card/box patches vs canvas bounds
        for patch in ax.patches:
            if not isinstance(patch, FancyBboxPatch):
                continue
            if not patch.get_visible() or patch in ignored or getattr(patch, "_skip_overlap", False):
                continue
            try:
                p0 = ax.transData.transform((patch.get_x(), patch.get_y()))
                p1 = ax.transData.transform((patch.get_x() + patch.get_width(), patch.get_y() + patch.get_height()))
            except Exception:
                continue
            p_edges = []
            if p0[0] < ax_bb.x0 - clip_px * 1.5:
                p_edges.append("left")
            if p1[0] > ax_bb.x1 + clip_px * 1.5:
                p_edges.append("right")
            if p0[1] < ax_bb.y0 - clip_px * 1.5:
                p_edges.append("bottom")
            if p1[1] > ax_bb.y1 + clip_px * 1.5:
                p_edges.append("top")
            if p_edges:
                entry = {"edges": p_edges, "rect": (round(patch.get_x(), 2), round(patch.get_y(), 2))}
                patch_clipped.append(entry)
                issues.append(f"PATCH_CLIPPED({','.join(p_edges)}): box at ({entry['rect'][0]}, {entry['rect'][1]})")

    # 2. Text vs text overlaps
    n_txt = len(text_items)
    for i in range(n_txt):
        a = text_items[i]
        ba = a["bbox"]
        for j in range(i + 1, n_txt):
            b = text_items[j]
            if a["group"] is not None and a["group"] == b["group"]:
                continue
            bb = b["bbox"]
            ov_w = min(ba.x1, bb.x1) - max(ba.x0, bb.x0)
            ov_h = min(ba.y1, bb.y1) - max(ba.y0, bb.y0)
            if ov_w > min_ov_px and ov_h > min_ov_px:
                ov_w_pt = round(ov_w / pt_px, 1)
                ov_h_pt = round(ov_h / pt_px, 1)
                entry = {
                    "text_a": a["snippet"],
                    "text_b": b["snippet"],
                    "overlap_pt": (ov_w_pt, ov_h_pt),
                }
                text_overlaps.append(entry)
                issues.append(
                    f"TEXT_OVERLAP({ov_w_pt}x{ov_h_pt}pt): '{a['snippet']}' <-> '{b['snippet']}'"
                )

    # 3. Arrow vs text collisions
    if check_arrows:
        for patch in ax.patches:
            if not isinstance(patch, FancyArrowPatch):
                continue
            if not patch.get_visible() or patch in ignored or getattr(patch, "_skip_overlap", False):
                continue
            polys = _arrow_display_polylines(patch)
            if not polys:
                continue
            for item in text_items:
                bb = item["bbox"]
                # Inset slightly so arrows terminating right near a box border aren't false-flagged
                ix0 = bb.x0 + arr_pad_px
                ix1 = bb.x1 - arr_pad_px
                iy0 = bb.y0 + arr_pad_px
                iy1 = bb.y1 - arr_pad_px
                if ix1 <= ix0 or iy1 <= iy0:
                    ix0, ix1, iy0, iy1 = bb.x0, bb.x1, bb.y0, bb.y1
                hit = False
                for poly in polys:
                    for k in range(len(poly) - 1):
                        if _segment_intersects_bbox(poly[k], poly[k + 1], ix0, iy0, ix1, iy1):
                            hit = True
                            break
                    if hit:
                        break
                if hit:
                    entry = {"text": item["snippet"]}
                    arrow_collisions.append(entry)
                    issues.append(f"ARROW_COLLISION: arrow intersects '{item['snippet']}'")

    return {
        "ok": len(issues) == 0,
        "text_overlaps": text_overlaps,
        "text_clipped": text_clipped,
        "container_overflows": container_overflows,
        "patch_clipped": patch_clipped,
        "arrow_collisions": arrow_collisions,
        "issues": issues,
    }


def _finalize_and_save(
    fig,
    ax,
    out_path,
    dpi=300,
    facecolor=None,
    check_layout=True,
    strict_layout=False,
    theme=None,
    transparent=False,
):
    """Run automated overlap check and export PNG with exact aspect ratio (opaque or transparent)."""
    T = get_theme(theme)
    report = None
    if check_layout or strict_layout:
        report = check_overlaps(fig, ax)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    if transparent:
        fig.savefig(out_path, dpi=dpi, transparent=True)
    else:
        fc = facecolor if facecolor is not None else T["canvas_bg"]
        fig.savefig(out_path, dpi=dpi, facecolor=fc)
    plt.close(fig)
    if report and not report["ok"]:
        msg = f"[LAYOUT WARN] {os.path.basename(out_path)}: {len(report['issues'])} issue(s):\n  - " + "\n  - ".join(report["issues"])
        print(msg, file=sys.stderr)
        if strict_layout:
            raise LayoutOverlapError(msg)
    return report


# =============================================================================
# Core Hand-Drawn Chalkboard Primitives
# =============================================================================

def rbox(ax, x, y, w, h, fc, ec, lw=1.5, r=0.14, ls="-", zorder=2, pad=0.02):
    """Draw a clean rounded rectangle."""
    patch = FancyBboxPatch(
        (x, y), w, h,
        boxstyle=f"round,pad={pad},rounding_size={r}",
        facecolor=fc, edgecolor=ec, linewidth=lw, linestyle=ls, zorder=zorder,
    )
    ax.add_patch(patch)
    return patch


def hand_text(
    ax,
    x,
    y,
    text,
    color=CHALK_W,
    fontsize=11.0,
    ha="center",
    va="center",
    fontweight="normal",
    linespacing=1.34,
    zorder=6,
    **kwargs,
):
    """Draw chalkboard handwritten Chinese/math annotation using HAND_FONT (KaiTi + CJK/math fallback)."""
    return ax.text(
        x, y, text,
        color=resolve_color(color),
        fontsize=fontsize,
        ha=ha,
        va=va,
        fontweight=fontweight,
        fontfamily=HAND_FONT,
        linespacing=linespacing,
        zorder=zorder,
        **kwargs,
    )


def num_text(
    ax,
    x,
    y,
    text,
    color=CHALK_W,
    fontsize=10.5,
    ha="center",
    va="center",
    fontweight="bold",
    linespacing=1.28,
    zorder=6,
    **kwargs,
):
    """Draw crisp numeric/metric/header label using NUM_FONT (Microsoft YaHei + DejaVu Sans)."""
    return ax.text(
        x, y, text,
        color=resolve_color(color),
        fontsize=fontsize,
        ha=ha,
        va=va,
        fontweight=fontweight,
        fontfamily=NUM_FONT,
        linespacing=linespacing,
        zorder=zorder,
        **kwargs,
    )


def hand_wobble_pts(xs, ys, amp=0.012, seed=1):
    """Add subtle deterministic organic hand-drawn wobble to a polyline."""
    rng = np.random.default_rng(seed)
    t = np.linspace(0, 1, len(xs))
    env = np.sin(np.pi * t)
    wx = amp * env * (
        0.6 * np.sin(2.5 * np.pi * t + rng.uniform(0, 6))
        + 0.4 * np.sin(6.0 * np.pi * t + rng.uniform(0, 6))
    )
    wy = amp * env * (
        0.6 * np.cos(2.5 * np.pi * t + rng.uniform(0, 6))
        + 0.4 * np.cos(5.0 * np.pi * t + rng.uniform(0, 6))
    )
    return xs + wx, ys + wy


def hand_line(ax, x1, y1, x2, y2, color=CHALK_W, lw=1.8, amp=0.012, seed=1, ls="-", zorder=4, alpha=0.95):
    """Draw an organic hand-sketched line segment."""
    xs = np.linspace(x1, x2, 28)
    ys = np.linspace(y1, y2, 28)
    wx, wy = hand_wobble_pts(xs, ys, amp=amp, seed=seed)
    ax.plot(wx, wy, color=resolve_color(color), lw=lw, linestyle=ls, solid_capstyle="round", zorder=zorder, alpha=alpha)


def hand_box(ax, x, y, w, h, ec=CHALK_W, fc="none", lw=1.8, amp=0.014, seed=1, ls="-", zorder=3, alpha=0.95):
    """Draw an organic hand-sketched rectangle with optional soft fill."""
    ec = resolve_color(ec)
    if fc != "none":
        rbox(ax, x, y, w, h, fc, "none", 0, r=0.10, zorder=zorder - 0.5, pad=0.0)
    hand_line(ax, x, y + h, x + w, y + h, ec, lw, amp, seed + 1, ls, zorder, alpha)
    hand_line(ax, x + w, y + h, x + w, y, ec, lw, amp, seed + 2, ls, zorder, alpha)
    hand_line(ax, x + w, y, x, y, ec, lw, amp, seed + 3, ls, zorder, alpha)
    hand_line(ax, x, y, x, y + h, ec, lw, amp, seed + 4, ls, zorder, alpha)


def hand_oval(ax, cx, cy, rx, ry, color=CHALK_GOLD, lw=2.1, seed=7, zorder=6):
    """Draw a lively lecturer-style circling oval around a key term or number."""
    theta = np.linspace(-0.18, 2 * np.pi + 0.28, 80)
    rng = np.random.default_rng(seed)
    wobble = 1.0 + 0.045 * np.sin(3 * theta + rng.uniform(0, 6)) + 0.025 * np.cos(5 * theta)
    xs = cx + rx * wobble * np.cos(theta)
    ys = cy + ry * wobble * np.sin(theta)
    ax.plot(xs, ys, color=resolve_color(color), lw=lw, solid_capstyle="round", zorder=zorder, alpha=0.95)


def hand_curved_arrow(ax, p1, p2, color=CHALK_GOLD, rad=0.22, lw=2.0, ms=12, zorder=6):
    """Draw a sleek curved chalk arrow (calibrated head size so text is never occluded)."""
    arr = FancyArrowPatch(
        p1, p2,
        connectionstyle=f"arc3,rad={rad}",
        arrowstyle="->,head_length=5.0,head_width=3.2",
        color=resolve_color(color), lw=lw, mutation_scale=ms / 11.0, zorder=zorder,
    )
    ax.add_patch(arr)
    return arr


def hand_brace_under(ax, x1, x2, y_top, depth=0.24, color=CHALK_GOLD, lw=1.7, seed=11, zorder=5):
    """Draw an organic hand-sketched curly under-brace spanning [x1, x2], returning tip (xm, y_tip)."""
    color = resolve_color(color)
    xm = 0.5 * (x1 + x2)
    half = max(0.20, 0.5 * (x2 - x1))
    x_left = xm - half
    x_right = xm + half
    y_tip = y_top - depth

    # Left half: (x_left, y_top) -> smooth S-curve -> (xm, y_tip)
    t = np.linspace(0, 1, 32)
    lx = x_left + half * t
    ly = y_top - depth * 0.52 * (1.0 - np.exp(-6.0 * t)) - depth * 0.48 * np.exp(-6.0 * (1.0 - t))
    ly[0] = y_top
    ly[-1] = y_tip
    lwx, lwy = hand_wobble_pts(lx, ly, amp=0.005, seed=seed)
    ax.plot(lwx, lwy, color=color, lw=lw, solid_capstyle="round", zorder=zorder, alpha=0.95)

    # Right half: exact mirror from x_right -> xm
    rx = x_right - half * t
    rwx, rwy = hand_wobble_pts(rx, ly, amp=0.005, seed=seed + 3)
    ax.plot(rwx, rwy, color=color, lw=lw, solid_capstyle="round", zorder=zorder, alpha=0.95)
    return (xm, y_tip)


def draw_chalk_board(ax, x, y, w, h, r=0.18, theme=None, code_panel=False):
    """Draw a themed board surface (chalkboard / whiteboard / academic-blue / dark-tech) with dashed inner frame."""
    T = get_theme(theme)
    bg = T["code_bg"] if code_panel else T["board_bg"]
    edge = T["code_edge"] if code_panel else T["board_edge"]
    dash = T["code_dash"] if code_panel else T["board_dash"]
    rbox(ax, x, y, w, h, bg, edge, 2.0, r=r, zorder=1, pad=0.0)
    rbox(
        ax, x + 0.08, y + 0.08, w - 0.16, h - 0.16,
        "none", dash, 0.85, r=max(0.08, r - 0.04), ls="--", zorder=1.2, pad=0.0,
    )


def draw_chalk_tag(ax, x, y, w, h, text, color=None, fc=None, fontsize=8.8, hand=False, theme=None):
    """Draw a top-left themed section pill tag."""
    T = get_theme(theme)
    col = resolve_color(color, T["accent_1"], theme=T)
    fill = fc if fc is not None else T["board_pill_bg"]
    rbox(ax, x, y, w, h, fill, col, 1.05, r=0.08, zorder=3, pad=0.0)
    ff = HAND_FONT if hand else NUM_FONT
    t = ax.text(
        x + w / 2.0, y + h / 2.0, text,
        fontsize=fontsize, fontweight="bold", color=col,
        ha="center", va="center", fontfamily=ff, zorder=4,
    )
    _tag_container(t, x, y, w, h)
    return t


def _draw_board_header(ax, renderer, inv, ppu, fig, x, top_y, max_w, text, color=None, theme=None, code_panel=False):
    """Draw a renderer-measured top-left themed header pill, returning (tag_bottom_y, tag_w, tag_h)."""
    T = get_theme(theme)
    col = resolve_color(color, T["code_func"] if code_panel else T["accent_1"], theme=T)
    fill = T["code_pill_bg"] if code_panel else T["board_pill_bg"]
    init_fs = _scaled_fs(fig, 8.8, min_pt=6.8)
    pad_x = max(0.44, 24.0 / ppu)
    pad_y = max(0.11, 7.5 / ppu)
    tw, th = _measure_text_data(ax, renderer, inv, text, NUM_FONT, init_fs, fontweight="bold")
    fs = init_fs
    if tw + pad_x > max_w:
        _, fs = _fit_text_box(ax, renderer, inv, text, max_w - pad_x * 0.7, max(0.34, th + pad_y), NUM_FONT, init_fs, min_fs=5.5, fontweight="bold")
        tw, th = _measure_text_data(ax, renderer, inv, text, NUM_FONT, fs, fontweight="bold")
    tag_w = min(max_w, max(2.8, tw + pad_x))
    tag_h = max(0.34, th + pad_y)
    draw_chalk_tag(ax, x, top_y - tag_h, tag_w, tag_h, text, color=col, fc=fill, fontsize=fs, theme=T)
    return top_y - tag_h, tag_w, tag_h


def draw_document_sketch(ax, x, y, w, h, lines=4, ec=None, fc=None, seed=31, theme=None):
    """Draw a simple hand-sketched document icon with wavy text lines."""
    T = get_theme(theme)
    ec = resolve_color(ec, T["ink"], theme=T)
    fc = fc if fc is not None else T["board_card"]
    hand_box(ax, x, y, w, h, ec=ec, fc=fc, lw=1.6, seed=seed)
    pad_x = w * 0.12
    ys_levels = np.linspace(y + h * 0.80, y + h * 0.18, lines)
    for idx, yy in enumerate(ys_levels):
        xs = np.linspace(x + pad_x, x + w - pad_x, 18)
        ys = yy + (h * 0.026) * np.sin(np.linspace(0, 4.2 * np.pi, 18) + idx)
        ax.plot(xs, ys, color=ec, lw=1.3, zorder=5)


def draw_matrix(
    ax,
    x0,
    y0,
    w,
    h,
    rows_vals,
    bracket_color=None,
    text_color=None,
    fontsize=None,
    seed=10,
    circle_row=None,
    circle_rows=None,
    col_highlights=None,
    cell_highlights=None,
    label_top=None,
    label_bottom=None,
    label_color=None,
    theme=None,
):
    """Draw a hand-bracketed generalized N×M numeric/symbolic matrix on a themed board.

    Supports row circles, column circles, single-cell highlights, and optional top/bottom labels.
    """
    T = get_theme(theme)
    bracket_color = resolve_color(bracket_color, T["ink"], theme=T)
    text_color = resolve_color(text_color, T["ink"], theme=T)
    label_color = resolve_color(label_color, T["muted"], theme=T)

    n_rows = max(len(rows_vals), 1)
    n_cols = max((len(r) for r in rows_vals), default=1)

    bx_l = x0 + min(0.08, w * 0.06)
    bx_r = x0 + w - min(0.08, w * 0.06)
    by_b = y0 + min(0.06, h * 0.05)
    by_t = y0 + h - min(0.06, h * 0.05)
    tick = min(0.11, (bx_r - bx_l) * 0.14)

    hand_line(ax, bx_l + tick, by_t, bx_l, by_t, bracket_color, 2.0, 0.008, seed + 1, zorder=4)
    hand_line(ax, bx_l, by_t, bx_l, by_b, bracket_color, 2.0, 0.010, seed + 2, zorder=4)
    hand_line(ax, bx_l, by_b, bx_l + tick, by_b, bracket_color, 2.0, 0.008, seed + 3, zorder=4)
    hand_line(ax, bx_r - tick, by_t, bx_r, by_t, bracket_color, 2.0, 0.008, seed + 4, zorder=4)
    hand_line(ax, bx_r, by_t, bx_r, by_b, bracket_color, 2.0, 0.010, seed + 5, zorder=4)
    hand_line(ax, bx_r, by_b, bx_r - tick, by_b, bracket_color, 2.0, 0.008, seed + 6, zorder=4)

    inner_pad_x = min(0.12, (bx_r - bx_l) * 0.08)
    inner_pad_y = min(0.08, (by_t - by_b) * 0.06)
    cw = (bx_r - bx_l - 2 * inner_pad_x) / float(n_cols)
    ch = (by_t - by_b - 2 * inner_pad_y) / float(n_rows)

    if fontsize is None:
        max_len = max((len(str(v)) for r in rows_vals for v in r), default=1)
        fontsize = min(11.0, max(7.2, min(ch * 18.0, (cw * 18.0) / max(1.0, max_len * 0.65))))

    # Normalize row highlights
    row_hi_map = {}
    if circle_row is not None:
        row_hi_map[int(circle_row)] = T["accent_3"]
    if circle_rows:
        for item in circle_rows:
            if isinstance(item, (list, tuple)) and len(item) == 2:
                row_hi_map[int(item[0])] = resolve_color(item[1], T["accent_3"], theme=T)
            else:
                row_hi_map[int(item)] = T["accent_3"]

    for ri, rcol in row_hi_map.items():
        if 0 <= ri < n_rows:
            cy = by_t - inner_pad_y - (ri + 0.5) * ch
            hand_oval(
                ax, (bx_l + bx_r) / 2.0, cy,
                (bx_r - bx_l) * 0.44, ch * 0.43,
                color=rcol, lw=2.0, seed=seed + 20 + ri, zorder=5,
            )

    col_hi_map = {}
    if col_highlights:
        for ci, cec in col_highlights:
            ci = int(ci)
            cec = resolve_color(cec, T["accent_1"], theme=T)
            col_hi_map[ci] = cec
            if 0 <= ci < n_cols:
                cx = bx_l + inner_pad_x + (ci + 0.5) * cw
                hand_oval(
                    ax, cx, (by_b + by_t) / 2.0,
                    cw * 0.42, (by_t - by_b) * 0.45,
                    color=cec, lw=1.9, seed=seed + 30 + ci, zorder=5,
                )

    cell_hi_map = {}
    if cell_highlights:
        for ri, ci, cec in cell_highlights:
            ri, ci = int(ri), int(ci)
            cec = resolve_color(cec, T["accent_2"], theme=T)
            cell_hi_map[(ri, ci)] = cec
            if 0 <= ri < n_rows and 0 <= ci < n_cols:
                cx = bx_l + inner_pad_x + (ci + 0.5) * cw
                cy = by_t - inner_pad_y - (ri + 0.5) * ch
                hand_oval(
                    ax, cx, cy, cw * 0.42, ch * 0.42,
                    color=cec, lw=1.9, seed=seed + 50 + ri * 7 + ci, zorder=5,
                )

    for ri, row in enumerate(rows_vals):
        cy = by_t - inner_pad_y - (ri + 0.5) * ch
        for ci, val in enumerate(row):
            cx = bx_l + inner_pad_x + (ci + 0.5) * cw
            tc = text_color
            bold = False
            if ri in row_hi_map:
                tc = row_hi_map[ri]
                bold = True
            if ci in col_hi_map:
                tc = col_hi_map[ci]
                bold = True
            if (ri, ci) in cell_hi_map:
                tc = cell_hi_map[(ri, ci)]
                bold = True
            ax.text(
                cx, cy, str(val),
                fontsize=fontsize, fontweight="bold" if bold else "normal",
                color=tc, ha="center", va="center", zorder=6, fontfamily=NUM_FONT,
            )

    if label_top:
        hand_text(
            ax, (bx_l + bx_r) / 2.0, by_t + 0.24, label_top,
            color=label_color, fontsize=max(8.8, fontsize * 0.96), va="bottom", zorder=6,
        )
    if label_bottom:
        num_text(
            ax, (bx_l + bx_r) / 2.0, by_b - 0.22, label_bottom,
            color=label_color, fontsize=max(8.2, fontsize * 0.88), fontweight="normal", va="top", zorder=6,
        )


def draw_chalk_3x3(ax, x0, y0, w, h, rows_vals, bracket_color=CHALK_W, text_color=CHALK_W,
                   fontsize=9.4, seed=10, circle_row=None, col_highlights=None):
    """Backward-compatible 3x3 chalkboard matrix helper (delegates to generalized draw_matrix)."""
    draw_matrix(
        ax, x0, y0, w, h, rows_vals,
        bracket_color=bracket_color,
        text_color=text_color,
        fontsize=fontsize,
        seed=seed,
        circle_row=circle_row,
        col_highlights=col_highlights,
    )


# =============================================================================
# Token-Level Syntax Highlighting & Annotated Code Card
# =============================================================================

_PY_KEYWORDS = {
    "import", "from", "class", "def", "return", "for", "in", "if", "else", "elif",
    "True", "False", "None", "with", "as", "not", "and", "or", "is", "lambda",
    "try", "except", "finally", "raise", "yield", "async", "await", "pass", "break", "continue",
}

_PY_BUILTINS = {
    "super", "len", "range", "print", "enumerate", "zip", "int", "float", "str",
    "list", "dict", "set", "tuple", "bool", "isinstance", "getattr", "setattr",
}

_FALLBACK_TOKEN_RE = re.compile(
    r"""(?P<comment>#[^\n]*)|(?P<string>(?:[rRbBfFuU]{0,2})(?:'''[\s\S]*?'''|\"\"\"[\s\S]*?\"\"\"|'[^'\n]*'|\"[^\"\n]*\"))|(?P<number>\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b)|(?P<ident>\b[A-Za-z_][A-Za-z0-9_]*\b)|(?P<other>[^\sA-Za-z0-9_#]+|\s+)"""
)


def _pygments_token_color(tok_type, theme=None):
    """Map Pygments token types to the active theme's code syntax palette."""
    T = get_theme(theme)
    if tok_type in _PygToken.Comment:
        return T["code_comment"]
    if tok_type in _PygToken.Keyword or tok_type in _PygToken.Operator.Word:
        return T["code_keyword"]
    if (
        tok_type in _PygToken.Name.Class
        or tok_type in _PygToken.Name.Function
        or tok_type in _PygToken.Name.Decorator
        or tok_type in _PygToken.Name.Builtin
    ):
        if tok_type in _PygToken.Name.Builtin.Pseudo:
            return T["code_ink"]
        return T["code_func"]
    if tok_type in _PygToken.Literal.String or tok_type in _PygToken.Literal.Number:
        return T["code_literal"]
    return T["code_ink"]


def tokenize_code_lines(code_lines, language="python", theme=None):
    """Tokenize code lines into per-line lists of (text, color, is_comment) via Pygments or fallback."""
    T = get_theme(theme)
    n_lines = len(code_lines)
    if n_lines == 0:
        return []
    full_code = "\n".join(code_lines)
    per_line = [[] for _ in range(n_lines)]

    if _HAS_PYGMENTS:
        try:
            lexer = _pyg_get_lexer(language, stripnl=False, ensurenl=False)
        except Exception:
            lexer = _PygPythonLexer(stripnl=False, ensurenl=False)
        line_idx = 0
        for tok_type, val in _pyg_lex(full_code, lexer):
            color = _pygments_token_color(tok_type, theme=T)
            is_comment = tok_type in _PygToken.Comment
            parts = val.split("\n")
            for p_idx, part in enumerate(parts):
                if p_idx > 0:
                    line_idx += 1
                if line_idx < n_lines and part:
                    per_line[line_idx].append((part, color, is_comment))
    else:
        for line_idx, line in enumerate(code_lines):
            prev_kw = None
            for m in _FALLBACK_TOKEN_RE.finditer(line):
                kind = m.lastgroup
                val = m.group()
                if kind == "comment":
                    per_line[line_idx].append((val, T["code_comment"], True))
                elif kind in ("string", "number"):
                    per_line[line_idx].append((val, T["code_literal"], False))
                    prev_kw = None
                elif kind == "ident":
                    if val in _PY_KEYWORDS:
                        per_line[line_idx].append((val, T["code_keyword"], False))
                        prev_kw = val if val in ("def", "class") else None
                    elif prev_kw in ("def", "class") or val in _PY_BUILTINS:
                        per_line[line_idx].append((val, T["code_func"], False))
                        prev_kw = None
                    else:
                        per_line[line_idx].append((val, T["code_ink"], False))
                        prev_kw = None
                else:
                    per_line[line_idx].append((val, T["code_ink"], False))
                    if val.strip():
                        prev_kw = None

    # Merge adjacent tokens on each line sharing the same (color, font-choice)
    merged = []
    for tokens in per_line:
        line_out = []
        for text, color, is_comment in tokens:
            use_cjk_font = is_comment and _has_cjk(text)
            if line_out and line_out[-1][1] == color and line_out[-1][2] == use_cjk_font:
                line_out[-1] = (line_out[-1][0] + text, color, use_cjk_font)
            else:
                line_out.append((text, color, use_cjk_font))
        merged.append(line_out)
    return merged


def _resolve_vertical_card_centers(target_centers, card_heights, y_min, y_max, gap):
    """Keep annotation cards aligned near their target code bands without overlapping or clipping."""
    n = len(target_centers)
    if n == 0:
        return []
    # Initial desired centers clamped inside [y_min + h/2, y_max - h/2]
    cy = [
        max(y_min + card_heights[i] * 0.5, min(y_max - card_heights[i] * 0.5, target_centers[i]))
        for i in range(n)
    ]
    # Cards are ordered top-to-bottom (decreasing y). Enforce spacing top-down then bottom-up.
    for _ in range(4):
        # Top-down pass
        if cy[0] + card_heights[0] * 0.5 > y_max:
            cy[0] = y_max - card_heights[0] * 0.5
        for i in range(1, n):
            max_allowed = cy[i - 1] - card_heights[i - 1] * 0.5 - gap - card_heights[i] * 0.5
            if cy[i] > max_allowed:
                cy[i] = max_allowed
        # Bottom-up pass
        if cy[-1] - card_heights[-1] * 0.5 < y_min:
            cy[-1] = y_min + card_heights[-1] * 0.5
        for i in range(n - 2, -1, -1):
            min_allowed = cy[i + 1] + card_heights[i + 1] * 0.5 + gap + card_heights[i] * 0.5
            if cy[i] < min_allowed:
                cy[i] = min_allowed
    return cy


def draw_annotated_code_card(
    code_lines,
    annotations,
    out_path,
    title="核心代码实现与概念对应",
    figsize=(11.4, 4.8),
    dpi=300,
    code_ratio=0.60,
    language="python",
    slot_size=None,
    check_layout=True,
    strict_layout=False,
    theme=DEFAULT_THEME,
    palette=None,
    transparent=False,
):
    """Render a crisp 300 DPI token-highlighted code panel paired with aligned callout cards.

    Args:
        code_lines: list[str] — lines of source code (1-indexed line numbers displayed).
        annotations: list[dict] — each item has:
            - lines: tuple(start_1idx, end_1idx) to highlight & point from
            - title: short bold callout heading
            - body: 1-2 line plain-Chinese explanation tying code to formula/concept
            - accent: optional hex/alias color (defaults cycle across theme ann_cycles)
        out_path: destination PNG file path.
        title: banner title at top of code panel.
        figsize: matplotlib figure size in inches (overridden if slot_size is passed).
        dpi: export DPI (default 300).
        code_ratio: fraction of canvas width allocated to code panel (default 0.60).
        language: Pygments lexer name (default 'python').
        slot_size: optional (slot_w, slot_h) from SVG <image> for exact aspect ratio.
        check_layout: run check_overlaps after drawing (prints warning on collision).
        strict_layout: raise LayoutOverlapError if check_overlaps detects issues.
        theme: built-in theme name ('sketch-chalk', 'whiteboard', 'academic-blue', 'dark-tech') or dict.
        palette: optional dict overriding specific theme color keys.
        transparent: if True, export outer canvas with transparent alpha for seamless template embedding.
    """
    T = get_theme(theme, palette)
    code_lines = [str(ln).expandtabs(4) for ln in (code_lines or [])]
    fig, ax, W, H = create_canvas(figsize=figsize, slot_size=slot_size, dpi=dpi, theme=T, transparent=transparent)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    inv = ax.transData.inverted()
    ppu = _pts_per_unit(fig, W)

    code_x = 0.14
    code_w = W * code_ratio - 0.36
    draw_chalk_board(ax, code_x, 0.14, code_w, H - 0.28, r=0.16, theme=T, code_panel=True)
    tag_bot_y, _, _ = _draw_board_header(
        ax, renderer, inv, ppu, fig, code_x + 0.22, H - 0.26, code_w - 0.44, title, theme=T, code_panel=True
    )

    n_lines = max(len(code_lines), 1)
    avail_top = tag_bot_y - 0.26
    avail_bot = 0.36
    avail_h = max(0.8, avail_top - avail_bot)

    max_step = 0.40
    step_y = min(max_step, avail_h / float(n_lines))
    used_h = step_y * (n_lines - 1)
    extra_h = max(0.0, avail_h - used_h - step_y * 0.4)
    top_y = avail_top - extra_h * 0.28

    code_fs = min(_scaled_fs(fig, 9.4, min_pt=6.4), max(5.8, step_y * ppu * 0.44))

    code_start_x = code_x + 0.58
    max_code_span = code_w - 0.74
    if code_lines:
        longest_w = max(
            _measure_text_data(ax, renderer, inv, ln, CODE_FONT, code_fs)[0]
            for ln in code_lines
        )
        if longest_w > max_code_span and longest_w > 0:
            code_fs = max(5.4, code_fs * (max_code_span / longest_w) * 0.95)

    accent_cycle = T["ann_cycles"]

    # Validate & clamp annotation line ranges, then sort top-to-bottom so connectors never cross
    clean_anns = []
    for orig_idx, raw_ann in enumerate(annotations or []):
        ann = dict(raw_ann)
        l1, l2 = int(ann["lines"][0]), int(ann["lines"][1])
        if l1 > l2:
            l1, l2 = l2, l1
        if l1 < 1 or l2 > n_lines:
            print(
                f"[WARN] Annotation '{ann.get('title', '')}' lines ({l1}, {l2}) clamped to [1, {n_lines}].",
                file=sys.stderr,
            )
            l1 = max(1, min(n_lines, l1))
            l2 = max(l1, min(n_lines, l2))
        ann["lines"] = (l1, l2)
        clean_anns.append((orig_idx, ann))
    indexed_anns = sorted(clean_anns, key=lambda kv: (kv[1]["lines"][0], kv[1]["lines"][1]))

    # 1. Highlight line bands with clean inter-band gap (pad=0.0 prevents touching borders!)
    band_half = step_y * 0.37
    for order_idx, (_, ann) in enumerate(indexed_anns):
        l1, l2 = ann["lines"]
        _, _, chalk_c = accent_cycle[order_idx % len(accent_cycle)]
        y_hi_top = top_y - (l1 - 1) * step_y + band_half
        y_hi_bot = top_y - (l2 - 1) * step_y - band_half
        rbox(
            ax, code_x + 0.14, y_hi_bot, code_w - 0.28, max(0.16, y_hi_top - y_hi_bot),
            T["code_band_bg"], chalk_c, lw=1.05, r=0.06, ls="--", zorder=2.2, pad=0.0,
        )

    # 2. Render line numbers + token-highlighted code lines
    tokenized = tokenize_code_lines(code_lines, language=language, theme=T)
    for line_no, tokens in enumerate(tokenized, 1):
        yy = top_y - (line_no - 1) * step_y
        ln_txt = ax.text(
            code_x + 0.46, yy, f"{line_no:2d}",
            fontsize=code_fs * 0.88, color=T["code_lineno"],
            ha="right", va="center", fontfamily=CODE_FONT, zorder=4,
        )
        ln_txt._overlap_group = f"code_line_{line_no}"
        _tag_container(ln_txt, code_x + 0.08, 0.14, code_w - 0.16, H - 0.28)

        cur_x = code_start_x
        for tok_text, tok_color, use_cjk_font in tokens:
            ff = NUM_FONT if use_cjk_font else CODE_FONT
            tfs = code_fs * 0.93 if use_cjk_font else code_fs
            t_artist = ax.text(
                cur_x, yy, tok_text,
                fontsize=tfs, color=tok_color,
                ha="left", va="center", fontfamily=ff, zorder=4,
            )
            t_artist._overlap_group = f"code_line_{line_no}"
            _tag_container(t_artist, code_x + 0.08, 0.14, code_w - 0.16, H - 0.28)
            bb = t_artist.get_window_extent(renderer=renderer)
            p0 = inv.transform((bb.x0, bb.y0))
            p1 = inv.transform((bb.x1, bb.y0))
            cur_x += max(0.0, p1[0] - p0[0])

    # 3. Render right-side annotation cards aligned closely with highlighted code bands
    ann_x = code_x + code_w + 0.62
    ann_w = W - ann_x - 0.14
    n_ann = len(indexed_anns)
    if n_ann > 0:
        y_min = 0.16
        y_max = H - 0.16
        total_avail_h = y_max - y_min
        card_gap = min(0.22, max(0.09, (total_avail_h * 0.13) / max(n_ann - 1, 1)))
        body_init_fs = _scaled_fs(fig, 8.9, min_pt=6.8)
        cjk_u_w = max(0.10, (body_init_fs * 1.08) / ppu)
        max_body_units = max(10.0, (ann_w - 0.36) / cjk_u_w)

        prepared = []
        raw_heights = []
        targets = []
        for order_idx, (_, ann) in enumerate(indexed_anns):
            l1, l2 = ann["lines"]
            wrapped_body = _wrap_cjk(ann["body"], max_body_units)
            n_body_lines = max(1, wrapped_body.count("\n") + 1)
            nat_h = min(1.85, max(1.04, 0.62 + n_body_lines * 0.34))
            src_y = top_y - (((l1 + l2) / 2.0) - 1) * step_y
            prepared.append((ann, src_y))
            raw_heights.append(nat_h)
            targets.append(src_y)

        avail_cards_h = total_avail_h - (n_ann - 1) * card_gap
        need_h = sum(raw_heights)
        if need_h > avail_cards_h and need_h > 0:
            scale = avail_cards_h / need_h
            card_heights = [h * scale for h in raw_heights]
        else:
            card_heights = raw_heights

        card_centers = _resolve_vertical_card_centers(targets, card_heights, y_min, y_max, card_gap)

        for order_idx, ((ann, src_y), ch_h, cy_mid) in enumerate(
            zip(prepared, card_heights, card_centers)
        ):
            ec, fc, _ = accent_cycle[order_idx % len(accent_cycle)]
            if "accent" in ann and ann["accent"]:
                ec = resolve_color(ann["accent"], ec, theme=T)
            cy_top = cy_mid + ch_h * 0.5
            cy_bot = cy_mid - ch_h * 0.5
            rbox(ax, ann_x, cy_bot, ann_w, ch_h, fc, ec, lw=1.5, r=min(0.14, ch_h * 0.20), zorder=3, pad=0.0)

            header_h = min(0.48, max(0.28, ch_h * 0.40))
            header_y = cy_top - header_h * 0.52
            div_y = cy_top - header_h

            l1, l2 = ann["lines"]
            badge_txt = f"L{l1}" if l1 == l2 else f"L{l1}–{l2}"
            badge_fs = min(_scaled_fs(fig, 8.4, min_pt=6.2), max(5.6, (header_h * 0.58) * ppu * 0.72))
            btw, bth = _measure_text_data(ax, renderer, inv, badge_txt, NUM_FONT, badge_fs, fontweight="bold")
            badge_w = max(0.68, btw + max(0.20, 11.0 / ppu))
            badge_h = min(header_h * 0.76, max(0.20, bth + max(0.06, 4.0 / ppu)))
            rbox(ax, ann_x + 0.14, header_y - badge_h * 0.5, badge_w, badge_h, ec, "none", 0, r=min(0.07, badge_h * 0.28), zorder=4, pad=0.0)
            bt = num_text(ax, ann_x + 0.14 + badge_w * 0.5, header_y, badge_txt, color=T["ann_badge_text"], fontsize=badge_fs, zorder=5)
            _tag_container(bt, ann_x + 0.14, header_y - badge_h * 0.5, badge_w, badge_h)

            title_x = ann_x + 0.24 + badge_w
            title_max_w = max(0.6, ann_x + ann_w - 0.14 - title_x)
            title_txt, title_fs = _fit_text_box(
                ax, renderer, inv, ann["title"],
                max_w=title_max_w, max_h=header_h * 0.84,
                fontfamily=NUM_FONT, init_fs=_scaled_fs(fig, 10.0, min_pt=7.0),
                min_fs=5.5, fontweight="bold", wrap=False, ppu=ppu,
            )
            tt = num_text(
                ax, title_x, header_y, title_txt,
                color=T["ann_title"], fontsize=title_fs, ha="left", va="center", zorder=5,
            )
            _tag_container(tt, title_x - 0.02, div_y, title_max_w + 0.04, header_h)

            ax.plot([ann_x + 0.14, ann_x + ann_w - 0.14], [div_y, div_y], color=ec, lw=0.65, alpha=0.35, zorder=4)

            body_zone_h = max(0.18, div_y - cy_bot - 0.06)
            body_center_y = cy_bot + 0.03 + body_zone_h * 0.5
            body_wrapped, body_fs = _fit_text_box(
                ax, renderer, inv, ann["body"],
                max_w=ann_w - 0.32, max_h=body_zone_h * 0.92,
                fontfamily=NUM_FONT, init_fs=body_init_fs,
                min_fs=5.2, linespacing=1.28, wrap=True, ppu=ppu,
            )
            body_t = ax.text(
                ann_x + 0.16, body_center_y, body_wrapped,
                fontsize=body_fs, color=T["ann_body"], ha="left", va="center",
                fontfamily=NUM_FONT, linespacing=1.28, zorder=5,
            )
            _tag_container(body_t, ann_x + 0.06, cy_bot, ann_w - 0.12, div_y - cy_bot)

            dy = src_y - cy_mid
            rad = 0.06 if dy > 0.15 else (-0.06 if dy < -0.15 else 0.0)
            hand_curved_arrow(
                ax, (code_x + code_w + 0.03, src_y), (ann_x - 0.05, cy_mid),
                color=ec, rad=rad, lw=1.8, ms=11, zorder=6,
            )

    _finalize_and_save(
        fig, ax, out_path, dpi=dpi, check_layout=check_layout, strict_layout=strict_layout,
        theme=T, transparent=transparent,
    )
    return out_path


# =============================================================================
# High-Level Declarative Chalkboard Templates
# =============================================================================

def draw_equation_breakdown(
    title,
    terms,
    out_path,
    summary=None,
    slot_size=None,
    figsize=(11.4, 4.8),
    dpi=300,
    check_layout=True,
    strict_layout=False,
    theme=DEFAULT_THEME,
    palette=None,
    transparent=False,
):
    """Draw a themed formula breakdown with hand-sketched under-braces & KaiTi explanations."""
    T = get_theme(theme, palette)
    fig, ax, W, H = create_canvas(figsize=figsize, slot_size=slot_size, dpi=dpi, theme=T, transparent=transparent)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    inv = ax.transData.inverted()
    ppu = _pts_per_unit(fig, W)

    draw_chalk_board(ax, 0.12, 0.12, W - 0.24, H - 0.24, r=0.18, theme=T)
    tag_bot_y, _, _ = _draw_board_header(ax, renderer, inv, ppu, fig, 0.34, H - 0.26, W - 0.68, title, theme=T)

    def _measure_piece(expr, fs, bold=True):
        w_p, h_p = _measure_text_data(ax, renderer, inv, expr, NUM_FONT, fs, fontweight="bold" if bold else "normal")
        return max(0.20, w_p), max(0.20, h_p)

    eq_fs = _scaled_fs(fig, 18.0, min_pt=12.0)
    gap_eq = 0.30
    max_eq_w = W - 1.5
    while eq_fs > 9.5:
        widths = [
            _measure_piece(item.get("expr", item.get("op", "")), eq_fs)[0] + (0.36 if item.get("circle") else 0.0)
            for item in terms
        ]
        total_eq_w = sum(widths) + gap_eq * max(len(terms) - 1, 0)
        if total_eq_w <= max_eq_w:
            break
        eq_fs -= 0.8

    raw_widths = []
    slot_widths = []
    heights = []
    for item in terms:
        txt = item.get("expr", item.get("op", ""))
        w_p, h_p = _measure_piece(txt, eq_fs)
        raw_widths.append(w_p)
        slot_widths.append(w_p + (0.36 if item.get("circle") else 0.0))
        heights.append(h_p)
    total_eq_w = sum(slot_widths) + gap_eq * max(len(terms) - 1, 0)

    has_summary = bool(summary)
    bar_h = max(0.42, 24.0 / ppu)
    bot_zone = (0.24 + bar_h + 0.16) if has_summary else 0.36
    avail_v = max(1.6, tag_bot_y - bot_zone - 0.18)
    eq_y = bot_zone + avail_v * (0.78 if avail_v < 3.2 else 0.72)
    cur_x = (W - total_eq_w) * 0.5

    explained = []
    for idx, (item, w_raw, w_slot, h_p) in enumerate(zip(terms, raw_widths, slot_widths, heights)):
        cx = cur_x + w_slot * 0.5
        if "op" in item and "expr" not in item:
            op_col = resolve_color(item.get("color"), T["muted"], theme=T)
            num_text(ax, cx, eq_y, item["op"], color=op_col, fontsize=eq_fs, fontweight="bold", zorder=6)
        else:
            col = resolve_color(item.get("color"), T["ink"], theme=T)
            num_text(ax, cx, eq_y, item["expr"], color=col, fontsize=eq_fs, fontweight="bold", zorder=6)
            oval_extra = 0.0
            if item.get("circle"):
                ry = h_p * 0.72 + 0.08
                hand_oval(
                    ax, cx, eq_y, w_raw * 0.56 + 0.14, ry,
                    color=resolve_color(item.get("circle_color"), T["accent_3"], theme=T), lw=2.0, seed=10 + idx, zorder=5,
                )
                oval_extra = 0.10
            if item.get("note"):
                explained.append({
                    "x0": cx - w_raw * 0.5 - 0.04,
                    "x1": cx + w_raw * 0.5 + 0.04,
                    "cx": cx,
                    "color": col,
                    "note": item["note"],
                    "h_p": h_p,
                    "oval_extra": oval_extra,
                    "idx": idx,
                })
        cur_x += w_slot + gap_eq

    n_exp = len(explained)
    if n_exp > 0:
        margin_x = 0.42
        box_gap = 0.28
        usable_w = W - 2 * margin_x - box_gap * (n_exp - 1)
        box_w = min(4.2, usable_w / float(n_exp))
        row_total_w = n_exp * box_w + (n_exp - 1) * box_gap
        start_bx = (W - row_total_w) * 0.5

        brace_depth = min(0.24, max(0.14, avail_v * 0.065))
        arrow_drop = min(0.68, max(0.28, avail_v * 0.16))
        max_h_p = max(heights, default=0.42)
        max_oval = max((e["oval_extra"] for e in explained), default=0.0)
        brace_base = eq_y - max_h_p * 0.5 - 0.12 - max_oval
        box_bot = bot_zone
        box_top = max(box_bot + 0.62, brace_base - brace_depth - arrow_drop)
        box_h = box_top - box_bot

        init_note_fs = _scaled_fs(fig, 12.6, min_pt=8.2)
        for k, exp in enumerate(explained):
            bx = start_bx + k * (box_w + box_gap)
            bcx = bx + box_w * 0.5
            brace_y = eq_y - exp["h_p"] * 0.5 - 0.12 - exp["oval_extra"]
            tip_x, tip_y = hand_brace_under(
                ax, exp["x0"], exp["x1"], brace_y, depth=brace_depth, color=exp["color"], lw=1.7, seed=20 + k,
            )

            dx = bcx - tip_x
            rad = -0.14 if dx > 0.25 else (0.14 if dx < -0.25 else 0.0)
            hand_curved_arrow(
                ax, (tip_x, tip_y - 0.02), (bcx, box_top + 0.05),
                color=exp["color"], rad=rad, lw=1.7, ms=11, zorder=5,
            )

            rbox(ax, bx, box_bot, box_w, box_h, T["board_card"], exp["color"], lw=1.25, r=0.12, ls="--", zorder=3, pad=0.0)
            wrapped, note_fs = _fit_text_box(
                ax, renderer, inv, exp["note"],
                max_w=box_w - 0.30, max_h=box_h - 0.22,
                fontfamily=HAND_FONT, init_fs=init_note_fs, min_fs=6.5, linespacing=1.36, wrap=True, ppu=ppu,
            )
            nt = hand_text(
                ax, bcx, box_bot + box_h * 0.5, wrapped,
                color=exp["color"], fontsize=note_fs, ha="center", va="center", linespacing=1.36, zorder=6,
            )
            _tag_container(nt, bx, box_bot, box_w, box_h)

    if has_summary:
        _draw_bottom_bar(ax, renderer, inv, ppu, fig, 0.42, 0.26, W - 0.84, bar_h, summary, theme=T)

    _finalize_and_save(
        fig, ax, out_path, dpi=dpi, check_layout=check_layout, strict_layout=strict_layout,
        theme=T, transparent=transparent,
    )
    return out_path


def draw_analogy_pair(
    title,
    left_card,
    right_card,
    out_path,
    bridge_label="类比对应",
    bottom_note=None,
    slot_size=None,
    figsize=(11.4, 5.0),
    dpi=300,
    check_layout=True,
    strict_layout=False,
    theme=DEFAULT_THEME,
    palette=None,
    transparent=False,
):
    """Draw a themed side-by-side 'everyday analogy <-> technical concept' diagram."""
    T = get_theme(theme, palette)
    fig, ax, W, H = create_canvas(figsize=figsize, slot_size=slot_size, dpi=dpi, theme=T, transparent=transparent)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    inv = ax.transData.inverted()
    ppu = _pts_per_unit(fig, W)

    draw_chalk_board(ax, 0.12, 0.12, W - 0.24, H - 0.24, r=0.18, theme=T)
    tag_bot_y, _, _ = _draw_board_header(ax, renderer, inv, ppu, fig, 0.34, H - 0.26, W - 0.68, title, theme=T)

    has_bottom = bool(bottom_note)
    bar_h = max(0.46, 26.0 / ppu)
    card_top = tag_bot_y - 0.20
    card_bot = (0.24 + bar_h + 0.16) if has_bottom else 0.34
    card_h = max(1.8, card_top - card_bot)

    bridge_w = max(1.65, 86.0 / ppu)
    margin_x = 0.36
    card_w = (W - 2 * margin_x - bridge_w) * 0.5
    lx = margin_x
    rx = lx + card_w + bridge_w

    left_acc = resolve_color(left_card.get("accent"), T["accent_3"], theme=T)
    right_acc = resolve_color(right_card.get("accent"), T["accent_1"], theme=T)
    header_band_h = max(0.62, 34.0 / ppu)
    bullet_gap = max(0.18, 12.0 / ppu)

    def _draw_side(x0, card, acc, seed):
        hand_box(ax, x0, card_bot, card_w, card_h, ec=acc, fc=T["board_card"], lw=1.7, seed=seed, zorder=3)
        badge = card.get("badge", "")
        heading = card.get("heading", "")
        header_y = card_top - header_band_h * 0.52
        if badge:
            bw, _ = _draw_pill_badge(
                ax, renderer, inv, ppu, fig, x0 + 0.18, header_y, badge,
                bg_color=acc, text_color=T["badge_text_on_accent"], max_w=card_w * 0.42, base_fs=8.4, min_h=max(0.28, 15.0 / ppu),
            )
            hx = x0 + 0.28 + bw
            avail_hw = max(0.8, card_w - (hx - x0) - 0.16)
        else:
            hx = x0 + 0.20
            avail_hw = card_w - 0.40
        h_txt, h_fs = _fit_text_box(
            ax, renderer, inv, heading,
            max_w=avail_hw, max_h=header_band_h * 0.78,
            fontfamily=NUM_FONT, init_fs=_scaled_fs(fig, 10.8, min_pt=7.2),
            min_fs=5.6, fontweight="bold", wrap=False, ppu=ppu,
        )
        ht = num_text(ax, hx, header_y, h_txt, color=T["ink"], fontsize=h_fs, ha="left", va="center", zorder=5)
        _tag_container(ht, hx - 0.04, card_top - header_band_h, avail_hw + 0.08, header_band_h)

        div_y = card_top - header_band_h
        hand_line(ax, x0 + 0.16, div_y, x0 + card_w - 0.16, div_y, acc, lw=1.0, amp=0.005, seed=seed + 9, ls="--", zorder=4, alpha=0.6)

        items = card.get("items", [])
        n_it = max(len(items), 1)
        row_zone_h = max(0.8, div_y - card_bot - 0.16)
        row_step = row_zone_h / float(n_it)
        bx_dot = x0 + 0.24
        tx_start = bx_dot + bullet_gap
        item_max_w = max(0.8, x0 + card_w - 0.16 - tx_start)
        init_item_fs = _scaled_fs(fig, 11.0, min_pt=7.6)
        item_ys = []
        for i, raw_it in enumerate(items):
            ry = div_y - 0.08 - (i + 0.5) * row_step
            item_ys.append(ry)
            wrapped, ifs = _fit_text_box(
                ax, renderer, inv, raw_it,
                max_w=item_max_w, max_h=row_step * 0.86,
                fontfamily=HAND_FONT, init_fs=init_item_fs,
                min_fs=6.0, linespacing=1.28, wrap=True, ppu=ppu,
            )
            ax.plot(bx_dot, ry, marker="o", markersize=4.2, color=acc, zorder=5)
            it_t = hand_text(
                ax, tx_start, ry, wrapped,
                color=T["ink"], fontsize=ifs, ha="left", va="center", linespacing=1.28, zorder=6,
            )
            _tag_container(it_t, tx_start - 0.04, ry - row_step * 0.48, item_max_w + 0.08, row_step * 0.96)
        return item_ys

    left_ys = _draw_side(lx, left_card, left_acc, seed=11)
    right_ys = _draw_side(rx, right_card, right_acc, seed=41)

    mid_x = W * 0.5
    if bridge_label:
        b_fs = _scaled_fs(fig, 8.3, min_pt=6.2)
        btw, bth = _measure_text_data(ax, renderer, inv, bridge_label, NUM_FONT, b_fs, fontweight="bold")
        bw = min(bridge_w - 0.16, max(1.10, btw + max(0.24, 12.0 / ppu)))
        bh = max(0.28, bth + max(0.08, 5.5 / ppu))
        _, b_fs = _fit_text_box(ax, renderer, inv, bridge_label, bw - 0.12, bh - 0.04, NUM_FONT, b_fs, min_fs=5.4, fontweight="bold")
        by_c = card_top - header_band_h * 0.52
        rbox(ax, mid_x - bw * 0.5, by_c - bh * 0.5, bw, bh, T["board_pill_bg"], T["accent_3"], lw=1.1, r=0.08, zorder=4, pad=0.0)
        bt = num_text(ax, mid_x, by_c, bridge_label, color=T["accent_3"], fontsize=b_fs, zorder=5)
        _tag_container(bt, mid_x - bw * 0.5, by_c - bh * 0.5, bw, bh)

    n_pairs = min(len(left_ys), len(right_ys))
    for i in range(n_pairs):
        hand_curved_arrow(
            ax, (lx + card_w + 0.10, left_ys[i]), (rx - 0.10, right_ys[i]),
            color=T["accent_3"], rad=0.0, lw=1.8, ms=11, zorder=6,
        )

    if has_bottom:
        _draw_bottom_bar(ax, renderer, inv, ppu, fig, margin_x, 0.24, W - 2 * margin_x, bar_h, bottom_note, theme=T)

    _finalize_and_save(
        fig, ax, out_path, dpi=dpi, check_layout=check_layout, strict_layout=strict_layout,
        theme=T, transparent=transparent,
    )
    return out_path


def draw_step_flow(
    title,
    steps,
    out_path,
    direction="horizontal",
    bottom_note=None,
    slot_size=None,
    figsize=(11.4, 4.5),
    dpi=300,
    check_layout=True,
    strict_layout=False,
    theme=DEFAULT_THEME,
    palette=None,
    transparent=False,
):
    """Draw a themed multi-step derivation/pipeline diagram with hand-sketched boxes & arrows."""
    T = get_theme(theme, palette)
    fig, ax, W, H = create_canvas(figsize=figsize, slot_size=slot_size, dpi=dpi, theme=T, transparent=transparent)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    inv = ax.transData.inverted()
    ppu = _pts_per_unit(fig, W)

    draw_chalk_board(ax, 0.12, 0.12, W - 0.24, H - 0.24, r=0.18, theme=T)
    tag_bot_y, _, _ = _draw_board_header(ax, renderer, inv, ppu, fig, 0.34, H - 0.26, W - 0.68, title, theme=T)

    n = max(len(steps), 1)
    default_accents = [T["ink"], T["accent_1"], T["accent_2"], T["accent_3"], T["accent_1"]]
    has_bottom = bool(bottom_note)
    bar_h = max(0.46, 26.0 / ppu)
    zone_top = tag_bot_y - 0.20
    zone_bot = (0.24 + bar_h + 0.16) if has_bottom else 0.34
    margin_x = 0.36

    if direction == "vertical":
        gap_y = 0.42
        box_h = max(0.75, (zone_top - zone_bot - gap_y * (n - 1)) / float(n))
        box_w = W - 2 * margin_x
        for i, st in enumerate(steps):
            acc = resolve_color(st.get("accent"), default_accents[i % len(default_accents)], theme=T)
            by_top = zone_top - i * (box_h + gap_y)
            by_bot = by_top - box_h
            hand_box(ax, margin_x, by_bot, box_w, box_h, ec=acc, fc=T["board_card"], lw=1.7, seed=10 + i * 7)
            badge = st.get("badge", f"Step {i + 1}")
            bw, _ = _draw_pill_badge(
                ax, renderer, inv, ppu, fig, margin_x + 0.18, by_bot + box_h * 0.5, badge,
                bg_color=acc, text_color=T["badge_text_on_accent"], max_w=box_w * 0.25, base_fs=8.3, min_h=max(0.28, 15.0 / ppu),
            )
            tx = margin_x + 0.32 + bw
            avail_tw = max(1.0, box_w - (tx - margin_x) - 0.22)
            t_str, t_fs = _fit_text_box(
                ax, renderer, inv, st.get("title", ""),
                max_w=avail_tw, max_h=box_h * 0.42,
                fontfamily=NUM_FONT, init_fs=_scaled_fs(fig, 10.2, min_pt=7.0), min_fs=5.5, fontweight="bold", ppu=ppu,
            )
            tt = num_text(ax, tx, by_top - box_h * 0.30, t_str, color=acc, fontsize=t_fs, ha="left", zorder=5)
            _tag_container(tt, tx - 0.04, by_bot, avail_tw + 0.08, box_h)
            b_str, b_fs = _fit_text_box(
                ax, renderer, inv, st.get("body", ""),
                max_w=avail_tw, max_h=box_h * 0.46,
                fontfamily=HAND_FONT, init_fs=_scaled_fs(fig, 10.0, min_pt=7.0), min_fs=5.5, wrap=True, ppu=ppu,
            )
            bt = hand_text(ax, tx, by_bot + box_h * 0.30, b_str, color=T["ink"], fontsize=b_fs, ha="left", zorder=6)
            _tag_container(bt, tx - 0.04, by_bot, avail_tw + 0.08, box_h)

            if i < n - 1:
                next_top = by_bot - gap_y
                hand_curved_arrow(ax, (W * 0.5, by_bot - 0.04), (W * 0.5, next_top + 0.04),
                                  color=T["accent_3"], rad=0.0, lw=1.8, ms=11, zorder=6)
                if st.get("arrow_label"):
                    hand_text(ax, W * 0.5 + 0.22, 0.5 * (by_bot + next_top), st["arrow_label"],
                              color=T["accent_3"], fontsize=_scaled_fs(fig, 9.0, min_pt=6.8), ha="left", zorder=6)
    else:
        lbl_fs = _scaled_fs(fig, 9.2, min_pt=6.8)
        max_lbl_w = max(
            (_measure_text_data(ax, renderer, inv, str(s.get("arrow_label", "")), HAND_FONT, lbl_fs)[0] for s in steps[:-1]),
            default=0.0,
        )
        gap_x = max(1.05, max_lbl_w + 0.26) if max_lbl_w > 0 else 0.56
        box_w = (W - 2 * margin_x - gap_x * (n - 1)) / float(n)
        box_h = max(1.6, zone_top - zone_bot)
        for i, st in enumerate(steps):
            acc = resolve_color(st.get("accent"), default_accents[i % len(default_accents)], theme=T)
            bx = margin_x + i * (box_w + gap_x)
            bcx = bx + box_w * 0.5
            hand_box(ax, bx, zone_bot, box_w, box_h, ec=acc, fc=T["board_card"], lw=1.7, seed=10 + i * 7)

            badge = st.get("badge", f"Step {i + 1}")
            badge_fs = _scaled_fs(fig, 8.5, min_pt=6.4)
            btw, bth = _measure_text_data(ax, renderer, inv, badge, NUM_FONT, badge_fs, fontweight="bold")
            bw = min(box_w - 0.30, max(1.05, btw + max(0.28, 14.0 / ppu)))
            bh = max(0.28, bth + max(0.08, 5.5 / ppu))
            badge_y = zone_top - 0.16 - bh * 0.5
            rbox(ax, bcx - bw * 0.5, badge_y - bh * 0.5, bw, bh, acc, "none", 0, r=0.07, zorder=4, pad=0.0)
            bgt = num_text(ax, bcx, badge_y, badge, color=T["badge_text_on_accent"], fontsize=badge_fs, zorder=5)
            _tag_container(bgt, bcx - bw * 0.5, badge_y - bh * 0.5, bw, bh)

            title_top = badge_y - bh * 0.5 - 0.12
            title_band_h = max(0.36, 22.0 / ppu)
            t_str, t_fs = _fit_text_box(
                ax, renderer, inv, st.get("title", ""),
                max_w=box_w - 0.28, max_h=title_band_h,
                fontfamily=NUM_FONT, init_fs=_scaled_fs(fig, 10.6, min_pt=7.2),
                min_fs=5.6, fontweight="bold", wrap=True, ppu=ppu,
            )
            title_y = title_top - title_band_h * 0.5
            tt = num_text(ax, bcx, title_y, t_str, color=acc, fontsize=t_fs, zorder=5)
            _tag_container(tt, bx + 0.08, title_top - title_band_h, box_w - 0.16, title_band_h)

            div_y = title_top - title_band_h - 0.08
            hand_line(ax, bx + 0.16, div_y, bx + box_w - 0.16, div_y, acc, lw=0.9, amp=0.004, seed=50 + i, ls="--", zorder=4, alpha=0.55)

            body_h = max(0.5, div_y - zone_bot - 0.16)
            body_wrapped, bfs = _fit_text_box(
                ax, renderer, inv, st.get("body", ""),
                max_w=box_w - 0.30, max_h=body_h * 0.88,
                fontfamily=HAND_FONT, init_fs=_scaled_fs(fig, 11.8, min_pt=7.6),
                min_fs=6.0, linespacing=1.35, wrap=True, ppu=ppu,
            )
            bdy_t = hand_text(
                ax, bcx, zone_bot + 0.08 + body_h * 0.5, body_wrapped,
                color=T["ink"], fontsize=bfs, ha="center", va="center", linespacing=1.35, zorder=6,
            )
            _tag_container(bdy_t, bx + 0.06, zone_bot + 0.04, box_w - 0.12, div_y - zone_bot - 0.08)

            if i < n - 1:
                ay = zone_bot + box_h * 0.50
                ax1 = bx + box_w + 0.08
                ax2 = bx + box_w + gap_x - 0.08
                hand_curved_arrow(ax, (ax1, ay), (ax2, ay), color=T["accent_3"], rad=0.0, lw=2.0, ms=12, zorder=6)
                if st.get("arrow_label"):
                    hand_text(ax, 0.5 * (ax1 + ax2), ay + max(0.20, 12.0 / ppu), st["arrow_label"],
                              color=T["accent_3"], fontsize=lbl_fs, ha="center", va="bottom", zorder=6)

    if has_bottom:
        _draw_bottom_bar(ax, renderer, inv, ppu, fig, margin_x, 0.24, W - 2 * margin_x, bar_h, bottom_note, theme=T)

    _finalize_and_save(
        fig, ax, out_path, dpi=dpi, check_layout=check_layout, strict_layout=strict_layout,
        theme=T, transparent=transparent,
    )
    return out_path


def draw_before_after(
    title,
    before,
    after,
    out_path,
    delta_badge=None,
    bottom_note=None,
    slot_size=None,
    figsize=(11.4, 4.8),
    dpi=300,
    check_layout=True,
    strict_layout=False,
    theme=DEFAULT_THEME,
    palette=None,
    transparent=False,
):
    """Draw a themed 'Before (naive/old) vs After (proposed/improved)' comparison diagram."""
    T = get_theme(theme, palette)
    fig, ax, W, H = create_canvas(figsize=figsize, slot_size=slot_size, dpi=dpi, theme=T, transparent=transparent)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    inv = ax.transData.inverted()
    ppu = _pts_per_unit(fig, W)

    draw_chalk_board(ax, 0.12, 0.12, W - 0.24, H - 0.24, r=0.18, theme=T)
    tag_bot_y, _, _ = _draw_board_header(ax, renderer, inv, ppu, fig, 0.34, H - 0.26, W - 0.68, title, theme=T)

    has_bottom = bool(bottom_note)
    bar_h = max(0.46, 26.0 / ppu)
    card_top = tag_bot_y - 0.20
    card_bot = (0.24 + bar_h + 0.16) if has_bottom else 0.34
    card_h = max(1.8, card_top - card_bot)

    center_w = max(2.05, 108.0 / ppu) if delta_badge else 1.25
    margin_x = 0.36
    card_w = (W - 2 * margin_x - center_w) * 0.5
    lx = margin_x
    rx = lx + card_w + center_w

    b_acc = resolve_color(before.get("accent"), T["accent_2"], theme=T)
    a_acc = resolve_color(after.get("accent"), T["accent_1"], theme=T)
    header_band_h = max(0.60, 32.0 / ppu)
    marker_gap = max(0.22, 13.0 / ppu)

    def _draw_panel(x0, cfg, acc, marker_sym, seed):
        hand_box(ax, x0, card_bot, card_w, card_h, ec=acc, fc=T["board_card"], lw=1.8, seed=seed, zorder=3)
        badge = cfg.get("badge", "")
        heading = cfg.get("heading", "")
        hy = card_top - header_band_h * 0.52
        if badge:
            bw, _ = _draw_pill_badge(
                ax, renderer, inv, ppu, fig, x0 + 0.18, hy, badge,
                bg_color=acc, text_color=T["badge_text_on_accent"], max_w=card_w * 0.44, base_fs=8.3, min_h=max(0.28, 15.0 / ppu),
            )
            hx = x0 + 0.28 + bw
            avail_hw = max(0.8, card_w - (hx - x0) - 0.16)
        else:
            hx = x0 + 0.20
            avail_hw = card_w - 0.40
        h_txt, h_fs = _fit_text_box(
            ax, renderer, inv, heading,
            max_w=avail_hw, max_h=header_band_h * 0.78,
            fontfamily=NUM_FONT, init_fs=_scaled_fs(fig, 10.6, min_pt=7.2),
            min_fs=5.5, fontweight="bold", wrap=False, ppu=ppu,
        )
        ht = num_text(ax, hx, hy, h_txt, color=T["ink"], fontsize=h_fs, ha="left", zorder=5)
        _tag_container(ht, hx - 0.04, card_top - header_band_h, avail_hw + 0.08, header_band_h)

        cur_y = card_top - header_band_h
        if cfg.get("metric"):
            m_h = max(0.44, 24.0 / ppu)
            rbox(ax, x0 + 0.18, cur_y - m_h, card_w - 0.36, m_h, T["board_pill_bg"], acc, lw=1.0, r=0.09, zorder=4, pad=0.0)
            m_txt, m_fs = _fit_text_box(
                ax, renderer, inv, cfg["metric"],
                max_w=card_w - 0.56, max_h=m_h - 0.08,
                fontfamily=NUM_FONT, init_fs=_scaled_fs(fig, 10.2, min_pt=7.0),
                min_fs=5.6, fontweight="bold", wrap=False, ppu=ppu,
            )
            mt = num_text(ax, x0 + card_w * 0.5, cur_y - m_h * 0.5, m_txt, color=acc, fontsize=m_fs, zorder=5)
            _tag_container(mt, x0 + 0.18, cur_y - m_h, card_w - 0.36, m_h)
            cur_y -= (m_h + 0.16)

        pts = cfg.get("points", [])
        n_pt = max(len(pts), 1)
        zone_h = max(0.6, cur_y - card_bot - 0.12)
        step = zone_h / float(n_pt)
        mx = x0 + 0.24
        tx = mx + marker_gap
        pt_max_w = max(0.8, x0 + card_w - 0.16 - tx)
        init_pt_fs = _scaled_fs(fig, 10.8, min_pt=7.4)
        for i, pt in enumerate(pts):
            py = cur_y - (i + 0.5) * step
            wrapped, pfs = _fit_text_box(
                ax, renderer, inv, pt,
                max_w=pt_max_w, max_h=step * 0.86,
                fontfamily=HAND_FONT, init_fs=init_pt_fs,
                min_fs=5.8, linespacing=1.28, wrap=True, ppu=ppu,
            )
            num_text(ax, mx, py, marker_sym, color=acc, fontsize=_scaled_fs(fig, 10.5, min_pt=7.4), zorder=5)
            pt_t = hand_text(ax, tx, py, wrapped, color=T["ink"], fontsize=pfs, ha="left", linespacing=1.28, zorder=6)
            _tag_container(pt_t, tx - 0.04, py - step * 0.48, pt_max_w + 0.08, step * 0.96)

    _draw_panel(lx, before, b_acc, "×", seed=17)
    _draw_panel(rx, after, a_acc, "✓", seed=47)

    mid_x = W * 0.5
    mid_y = card_bot + card_h * 0.50
    if delta_badge:
        db_w = center_w - 0.22
        db_h = max(0.68, min(card_h * 0.38, 0.38 + (str(delta_badge).count("\n") + 1) * max(0.28, 16.0 / ppu)))
        rbox(ax, mid_x - db_w * 0.5, mid_y + 0.14, db_w, db_h, T["board_delta_bg"], T["accent_3"], lw=1.3, r=0.11, zorder=4, pad=0.0)
        db_txt, db_fs = _fit_text_box(
            ax, renderer, inv, delta_badge,
            max_w=db_w - 0.16, max_h=db_h - 0.12,
            fontfamily=NUM_FONT, init_fs=_scaled_fs(fig, 9.2, min_pt=6.6),
            min_fs=5.4, fontweight="bold", wrap=False, ppu=ppu,
        )
        dbt = num_text(ax, mid_x, mid_y + 0.14 + db_h * 0.5, db_txt, color=T["accent_3"], fontsize=db_fs, zorder=5)
        _tag_container(dbt, mid_x - db_w * 0.5, mid_y + 0.14, db_w, db_h)
        arrow_y = mid_y - 0.22
    else:
        arrow_y = mid_y

    hand_curved_arrow(ax, (lx + card_w + 0.12, arrow_y), (rx - 0.12, arrow_y),
                      color=T["accent_3"], rad=0.0, lw=2.2, ms=13, zorder=6)

    if has_bottom:
        _draw_bottom_bar(ax, renderer, inv, ppu, fig, margin_x, 0.24, W - 2 * margin_x, bar_h, bottom_note, theme=T)

    _finalize_and_save(
        fig, ax, out_path, dpi=dpi, check_layout=check_layout, strict_layout=strict_layout,
        theme=T, transparent=transparent,
    )
    return out_path


def draw_matrix_demo(
    title,
    items,
    out_path,
    bottom_note=None,
    slot_size=None,
    figsize=(11.4, 4.4),
    dpi=300,
    check_layout=True,
    strict_layout=False,
    theme=DEFAULT_THEME,
    palette=None,
    transparent=False,
):
    """Draw a themed declarative horizontal sequence of matrices, operators, doc sketches, and callouts."""
    T = get_theme(theme, palette)
    fig, ax, W, H = create_canvas(figsize=figsize, slot_size=slot_size, dpi=dpi, theme=T, transparent=transparent)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    inv = ax.transData.inverted()
    ppu = _pts_per_unit(fig, W)

    draw_chalk_board(ax, 0.12, 0.12, W - 0.24, H - 0.24, r=0.18, theme=T)
    tag_bot_y, _, _ = _draw_board_header(ax, renderer, inv, ppu, fig, 0.34, H - 0.26, W - 0.68, title, theme=T)

    has_bottom = bool(bottom_note)
    bar_h = max(0.46, 26.0 / ppu)
    zone_top = tag_bot_y - 0.46
    zone_bot = (0.24 + bar_h + 0.38) if has_bottom else 0.65
    zone_h = max(1.4, zone_top - zone_bot)
    mid_y = 0.5 * (zone_top + zone_bot)

    weights = []
    for it in items:
        t = it.get("type", "op")
        if "weight" in it:
            weights.append(float(it["weight"]))
        elif t == "matrix":
            cols = max((len(r) for r in it.get("rows", [[]])), default=1)
            weights.append(0.88 if cols == 1 else max(1.35, cols * 0.86))
        elif t == "op":
            weights.append(0.55)
        elif t == "doc":
            weights.append(1.4)
        elif t == "callout":
            weights.append(max(1.8, len(str(it.get("text", ""))) * 0.24))
        else:
            weights.append(1.0)

    margin_x = 0.42
    gap_x = 0.22
    avail_w = W - 2 * margin_x - gap_x * max(len(items) - 1, 0)
    total_wt = max(sum(weights), 0.1)

    cur_x = margin_x
    for idx, (it, wt) in enumerate(zip(items, weights)):
        iw = avail_w * (wt / total_wt)
        icx = cur_x + iw * 0.5
        t = it.get("type", "op")

        if t == "matrix":
            rows = it["rows"]
            n_r = max(len(rows), 1)
            mh = min(zone_h, max(0.85, zone_h * (0.45 if n_r == 1 else 0.92)))
            my0 = mid_y - mh * 0.5
            draw_matrix(
                ax, cur_x, my0, iw, mh, rows,
                bracket_color=resolve_color(it.get("bracket_color", it.get("color")), T["ink"], theme=T),
                text_color=resolve_color(it.get("text_color", it.get("color")), T["ink"], theme=T),
                seed=10 + idx * 13,
                circle_row=it.get("circle_row"),
                circle_rows=it.get("circle_rows"),
                col_highlights=it.get("col_highlights"),
                cell_highlights=it.get("cell_highlights"),
                label_top=it.get("label_top"),
                label_bottom=it.get("label_bottom"),
                label_color=resolve_color(it.get("label_color"), T["muted"], theme=T),
                theme=T,
            )
        elif t == "op":
            op_txt = it.get("text", "=")
            op_col = resolve_color(it.get("color"), T["accent_3"], theme=T)
            if op_txt in ("->", "→"):
                hand_curved_arrow(ax, (cur_x + 0.04, mid_y), (cur_x + iw - 0.04, mid_y),
                                  color=op_col, rad=-0.10, lw=2.0, ms=12, zorder=6)
            else:
                num_text(ax, icx, mid_y, op_txt, color=op_col, fontsize=16.5, fontweight="bold", zorder=6)
        elif t == "doc":
            dh = min(zone_h * 0.85, iw * 1.15)
            dw = min(iw * 0.85, dh * 0.85)
            draw_document_sketch(ax, icx - dw * 0.5, mid_y - dh * 0.5, dw, dh,
                                 ec=resolve_color(it.get("color"), T["ink"], theme=T), seed=31 + idx, theme=T)
            if it.get("label_bottom"):
                hand_text(ax, icx, mid_y - dh * 0.5 - 0.22, it["label_bottom"],
                          color=resolve_color(it.get("label_color"), T["muted"], theme=T), fontsize=9.5, va="top", zorder=6)
        elif t == "callout":
            col = resolve_color(it.get("color"), T["accent_1"], theme=T)
            txt = it.get("text", "")
            c_txt, c_fs = _fit_text_box(
                ax, renderer, inv, txt,
                max_w=iw * 0.84, max_h=min(zone_h * 0.52, 1.0),
                fontfamily=HAND_FONT, init_fs=_scaled_fs(fig, 11.5, min_pt=7.6),
                min_fs=6.0, fontweight="bold", wrap=False, ppu=ppu,
            )
            if it.get("oval", True):
                hand_oval(ax, icx, mid_y, min(iw * 0.46, 1.45), min(zone_h * 0.30, 0.52),
                          color=col, lw=2.0, seed=70 + idx, zorder=5)
            ct = hand_text(ax, icx, mid_y, c_txt, color=col, fontsize=c_fs, fontweight="bold", zorder=6)
            _tag_container(ct, cur_x, zone_bot, iw, zone_h)

        cur_x += iw + gap_x

    if has_bottom:
        _draw_bottom_bar(ax, renderer, inv, ppu, fig, margin_x, 0.24, W - 2 * margin_x, bar_h, bottom_note, theme=T)

    _finalize_and_save(
        fig, ax, out_path, dpi=dpi, check_layout=check_layout, strict_layout=strict_layout,
        theme=T, transparent=transparent,
    )
    return out_path


# =============================================================================
# Declarative JSON Spec Renderer
# =============================================================================

TEMPLATE_SCHEMAS = {
    "annotated_code": "Required: code_lines (list[str]), annotations ([{lines:[l1,l2], title, body, accent?}]); Optional: title, language, code_ratio, slot_size, figsize, dpi",
    "equation_breakdown": "Required: title, terms ([{expr, note?, color?, circle?} | {op}]); Optional: summary, slot_size, figsize, dpi",
    "analogy_pair": "Required: title, left_card ({badge?, heading, items, accent?}), right_card ({...}); Optional: bridge_label, bottom_note, slot_size, figsize, dpi",
    "step_flow": "Required: title, steps ([{badge?, title, body, accent?, arrow_label?}]); Optional: direction ('horizontal'|'vertical'), bottom_note, slot_size, figsize, dpi",
    "before_after": "Required: title, before ({badge?, heading, metric?, points, accent?}), after ({...}); Optional: delta_badge, bottom_note, slot_size, figsize, dpi",
    "matrix_demo": "Required: title, items ([{type:'matrix'|'op'|'callout'|'doc', ...}]); Optional: bottom_note, slot_size, figsize, dpi",
}


def render_from_spec(
    spec_or_path,
    out_path=None,
    strict_layout=None,
    theme=None,
    palette=None,
    transparent=None,
):
    """Render any supported diagram template from a JSON file path or Python dict."""
    if isinstance(spec_or_path, (str, os.PathLike)):
        with open(spec_or_path, "r", encoding="utf-8") as f:
            spec = json.load(f)
    else:
        spec = dict(spec_or_path)

    tpl = spec.get("template")
    if tpl not in TEMPLATE_SCHEMAS:
        raise ValueError(f"Unknown template '{tpl}'. Supported: {sorted(TEMPLATE_SCHEMAS.keys())}")

    dest = out_path or spec.get("out_path")
    if not dest:
        raise ValueError("Output path must be specified via `out_path` argument or spec['out_path'].")

    resolved_theme = theme if theme is not None else spec.get("theme", DEFAULT_THEME)
    if spec.get("from_pptx_theme") and theme is None:
        resolved_theme = theme_from_pptx(spec["from_pptx_theme"])
    resolved_palette = dict(spec.get("palette") or {})
    if palette:
        resolved_palette.update(palette)

    common = {
        "dpi": int(spec.get("dpi", 300)),
        "check_layout": bool(spec.get("check_layout", True)),
        "strict_layout": bool(spec.get("strict_layout", False)) if strict_layout is None else bool(strict_layout),
        "theme": resolved_theme,
        "palette": resolved_palette or None,
        "transparent": bool(spec.get("transparent", False)) if transparent is None else bool(transparent),
    }
    if "slot_size" in spec and spec["slot_size"] is not None:
        common["slot_size"] = tuple(spec["slot_size"])
    if "figsize" in spec and spec["figsize"] is not None:
        common["figsize"] = tuple(spec["figsize"])

    if tpl == "annotated_code":
        anns = []
        for a in spec.get("annotations", []):
            a_copy = dict(a)
            a_copy["lines"] = tuple(a_copy["lines"])
            anns.append(a_copy)
        return draw_annotated_code_card(
            code_lines=spec["code_lines"],
            annotations=anns,
            out_path=dest,
            title=spec.get("title", "核心代码实现与概念对应"),
            code_ratio=float(spec.get("code_ratio", 0.60)),
            language=spec.get("language", "python"),
            **common,
        )
    if tpl == "equation_breakdown":
        return draw_equation_breakdown(
            title=spec["title"],
            terms=spec["terms"],
            out_path=dest,
            summary=spec.get("summary"),
            **common,
        )
    if tpl == "analogy_pair":
        return draw_analogy_pair(
            title=spec["title"],
            left_card=spec["left_card"],
            right_card=spec["right_card"],
            out_path=dest,
            bridge_label=spec.get("bridge_label", "类比对应"),
            bottom_note=spec.get("bottom_note"),
            **common,
        )
    if tpl == "step_flow":
        return draw_step_flow(
            title=spec["title"],
            steps=spec["steps"],
            out_path=dest,
            direction=spec.get("direction", "horizontal"),
            bottom_note=spec.get("bottom_note"),
            **common,
        )
    if tpl == "before_after":
        return draw_before_after(
            title=spec["title"],
            before=spec["before"],
            after=spec["after"],
            out_path=dest,
            delta_badge=spec.get("delta_badge"),
            bottom_note=spec.get("bottom_note"),
            **common,
        )
    if tpl == "matrix_demo":
        return draw_matrix_demo(
            title=spec["title"],
            items=spec["items"],
            out_path=dest,
            bottom_note=spec.get("bottom_note"),
            **common,
        )
    raise AssertionError("Unreachable")


# =============================================================================
# Self-Test Suite (All Templates + Layout Collision Gate + Exact Aspect Ratio)
# =============================================================================

def _run_selftest(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    generated = []

    # 1. Generalized matrix demo (via declarative spec + exact slot_size)
    p1 = os.path.join(out_dir, "selftest_matrix_demo.png")
    render_from_spec(
        {
            "template": "matrix_demo",
            "title": "低秩分解直觉 · 3×3 拆成列×行",
            "slot_size": [1140, 420],
            "dpi": 200,
            "items": [
                {
                    "type": "matrix",
                    "rows": [["1", "2", "3"], ["2", "4", "6"], ["3", "6", "9"]],
                    "circle_row": 0,
                    "label_top": "原矩阵 ΔW",
                    "label_bottom": "3×3 = 9 个数",
                },
                {"type": "op", "text": "="},
                {
                    "type": "matrix",
                    "rows": [["1"], ["2"], ["3"]],
                    "color": "coral",
                    "label_top": "列向量 B",
                    "label_bottom": "3×1",
                },
                {"type": "op", "text": "×"},
                {
                    "type": "matrix",
                    "rows": [["1", "2", "3"]],
                    "color": "mint",
                    "label_top": "行向量 A",
                    "label_bottom": "1×3",
                },
                {"type": "op", "text": "→"},
                {"type": "callout", "text": "仅存 6 个数\n秩 r = 1", "color": "mint", "oval": True},
            ],
            "bottom_note": "高维矩阵若行与行强相关，用两个窄矩阵相乘即可无损重建",
        },
        out_path=p1,
        strict_layout=True,
    )
    generated.append(p1)

    # 2. Token-highlighted annotated code card (with inline string '#' edge case & CJK comment)
    p2 = os.path.join(out_dir, "selftest_codecard.png")
    sample_code = [
        "class LoRALayer(nn.Module):",
        "    def __init__(self, orig, rank=8, alpha=16):",
        "        super().__init__()",
        "        self.orig = orig",
        "        self.lora_A = nn.Parameter(torch.randn(k, rank) * 0.02)  # 高斯初始化",
        "        self.lora_B = nn.Parameter(torch.zeros(rank, d))",
        "        self.scaling = alpha / rank",
        "        for p in orig.parameters(): p.requires_grad = False",
        "    def forward(self, x):",
        '        tag = "#lora"  # 字符串里的井号不被误切',
        "        return self.orig(x) + (x @ self.lora_A @ self.lora_B) * self.scaling",
    ]
    sample_anns = [
        {"lines": (5, 7), "title": "低秩矩阵与缩放", "body": "A 高斯降维，B 全零升维\n保证训练起点 ΔW = 0"},
        {"lines": (8, 8), "title": "冻结原权重 W0", "body": "关闭梯度计算与 Adam 状态\n显存门槛大幅下降"},
        {"lines": (9, 11), "title": "并联前向传播", "body": "原路径 + 低秩旁路相加\n上线可离线合并零延迟"},
    ]
    draw_annotated_code_card(
        sample_code, sample_anns, p2,
        title="LoRALayer 核心实现", slot_size=(1140, 480), dpi=200, strict_layout=True,
    )
    generated.append(p2)

    # 3. Equation breakdown template
    p3 = os.path.join(out_dir, "selftest_equation.png")
    draw_equation_breakdown(
        title="核心公式逐项拆解 · LoRA 前向传播",
        terms=[
            {"expr": "h", "note": "该层最终输出\n维度不变", "color": "white"},
            {"op": "="},
            {"expr": "W₀ x", "note": "冻结原权重路径\n保留通用预训练知识", "color": "muted"},
            {"op": "+"},
            {"expr": "(α / r) · B A x", "note": "可训练低秩增量\n仅更新 0.01% 参数", "color": "mint", "circle": True},
        ],
        summary="推理前直接合并 W = W₀ + (α / r) BA，线上推理零额外延迟",
        out_path=p3,
        slot_size=(1140, 480),
        dpi=200,
        strict_layout=True,
    )
    generated.append(p3)

    # 4. Analogy pair template
    p4 = os.path.join(out_dir, "selftest_analogy.png")
    draw_analogy_pair(
        title="生活类比 ↔ 技术原理 · 冻结主干加便签",
        left_card={
            "badge": "生活类比",
            "heading": "千页典藏菜谱 + 便利贴",
            "items": [
                "原书 1000 页封存不涂改",
                "只贴 3 张便利贴记川菜口诀",
                "切湘菜只需换掉这 3 张贴纸",
            ],
        },
        right_card={
            "badge": "技术映射",
            "heading": "冻结 W₀ + 低秩旁路 BA",
            "items": [
                "175B 预训练权重全程冻结",
                "仅训练 r=4 的窄矩阵 A、B",
                "多任务秒切几 MB 增量权重",
            ],
        },
        bridge_label="一一对应",
        bottom_note="用极小的增量改写适配新任务，而不重印整本大词典",
        out_path=p4,
        slot_size=(1140, 500),
        dpi=200,
        strict_layout=True,
    )
    generated.append(p4)

    # 5. Step flow template
    p5 = os.path.join(out_dir, "selftest_stepflow.png")
    draw_step_flow(
        title="三步推演 · 从训练到零延迟部署",
        steps=[
            {"badge": "Step 1", "title": "冻结原模型", "body": "锁定 W₀ 不算梯度\n省去 2/3 显存占用", "accent": "white", "arrow_label": "旁路接入"},
            {"badge": "Step 2", "title": "低秩训练", "body": "A 高斯初始化、B 置零\n仅更新极少参数", "accent": "coral", "arrow_label": "权重合并"},
            {"badge": "Step 3", "title": "离线融合", "body": "W ← W₀ + (α/r)BA\n线上推理零延迟", "accent": "mint"},
        ],
        bottom_note="训练省显存、切换省磁盘、推理零开销",
        out_path=p5,
        slot_size=(1140, 440),
        dpi=200,
        strict_layout=True,
    )
    generated.append(p5)

    # 6. Before vs After comparison template
    p6 = os.path.join(out_dir, "selftest_before_after.png")
    draw_before_after(
        title="方案对比 · 全量微调 vs LoRA 低秩适配",
        before={
            "badge": "全量微调",
            "heading": "所有参数一起改",
            "metric": "175B 参数 · 1.2 TB 显存",
            "points": [
                "每个下游任务存一份 350 GB 副本",
                "优化器状态占满多机多卡显存",
                "切换业务需重新加载完整权重",
            ],
        },
        after={
            "badge": "LoRA 适配",
            "heading": "主干冻结 + 窄旁路",
            "metric": "4.7M 参数 · 350 GB 显存",
            "points": [
                "单任务增量权重仅 ~35 MB",
                "训练显存门槛降至三分之一",
                "合并后推理速度与原模型持平",
            ],
        },
        delta_badge="参数 ↓ 10,000×\n显存 ↓ 3×",
        bottom_note="在不牺牲精度的前提下，大幅压缩训练显存与多任务存储成本",
        out_path=p6,
        slot_size=(1140, 480),
        dpi=200,
        strict_layout=True,
    )
    generated.append(p6)

    # 7. Multi-theme showcase (whiteboard, academic-blue, dark-tech + transparent check)
    for tname in ("whiteboard", "academic-blue", "dark-tech"):
        pt = os.path.join(out_dir, f"selftest_theme_{tname}_eq.png")
        draw_equation_breakdown(
            title=f"主题样例 [{tname}] · LoRA 核心公式拆解",
            terms=[
                {"expr": "h", "note": "最终输出\n维度不变", "color": "white"},
                {"op": "="},
                {"expr": "W₀ x", "note": "冻结原权重\n保留通用知识", "color": "muted"},
                {"op": "+"},
                {"expr": "(α / r) · B A x", "note": "可训练低秩旁路\n仅占 0.01% 参数", "color": "mint", "circle": True},
            ],
            summary="同一份声明式配置一键切换多套视觉主题，无缝适配不同 PPT 模板",
            out_path=pt,
            slot_size=(1140, 480),
            dpi=200,
            strict_layout=True,
            theme=tname,
        )
        generated.append(pt)

        pc = os.path.join(out_dir, f"selftest_theme_{tname}_code.png")
        draw_annotated_code_card(
            sample_code, sample_anns, pc,
            title=f"代码批注卡 [{tname}]", slot_size=(1140, 480), dpi=200, strict_layout=True,
            theme=tname, transparent=(tname == "whiteboard"),
        )
        generated.append(pc)

    print(f"[OK] selftest passed (strict_layout=True, pygments={_HAS_PYGMENTS}, themes={len(THEMES)}):")
    for p in generated:
        print(f"  - {p}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Themed diagram & annotated code card helpers for video-to-ppt")
    parser.add_argument("--selftest", metavar="OUT_DIR", help="Render & layout-check all template & theme PNGs into OUT_DIR")
    parser.add_argument("--spec", metavar="JSON_FILE", help="Render a diagram from a declarative JSON spec file")
    parser.add_argument("--out", metavar="PNG_FILE", help="Override output PNG path when using --spec")
    parser.add_argument("--theme", choices=sorted(THEMES.keys()), help="Visual theme override for --spec")
    parser.add_argument("--from-pptx-theme", metavar="PPTX_FILE", help="Auto-extract color theme from a native .pptx/.potx template")
    parser.add_argument("--transparent", action="store_true", help="Export outer canvas with transparent background")
    parser.add_argument("--strict-layout", action="store_true", help="Fail non-zero if check_overlaps detects issues")
    parser.add_argument("--list-templates", action="store_true", help="Print supported declarative templates and keys")
    parser.add_argument("--list-themes", action="store_true", help="Print built-in visual themes")
    args = parser.parse_args()

    if args.list_templates:
        print("Supported declarative templates:")
        for name, desc in TEMPLATE_SCHEMAS.items():
            print(f"  - {name}: {desc}")
    elif args.list_themes:
        print("Built-in visual themes:")
        for name, cfg in THEMES.items():
            print(f"  - {name}: {cfg['description']}")
    elif args.spec:
        resolved_theme = theme_from_pptx(args.from_pptx_theme) if args.from_pptx_theme else args.theme
        out = render_from_spec(
            args.spec,
            out_path=args.out,
            strict_layout=args.strict_layout,
            theme=resolved_theme,
            transparent=True if args.transparent else None,
        )
        print(f"[OK] Rendered {out}")
    elif args.selftest:
        _run_selftest(args.selftest)
    else:
        print(
            f"chalkboard_helpers.py loaded cleanly (pygments={_HAS_PYGMENTS}, themes={sorted(THEMES.keys())}). "
            "Pass --selftest <dir>, --spec <file.json>, --list-templates, or --list-themes."
        )
