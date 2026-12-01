# -*- coding: utf-8 -*-
"""Advance widths for shape text, measured with the fonts the preview uses.

The engine wraps a caption into lines *before* writing SVG, so the wrap has to be
computed with the same fonts the browser (and the PNG rasteriser) will draw with.
Guessing 0.55em per Latin character was close for Arial-ish text and wrong for
everything else — wide glyphs ran out of the shape, narrow ones wrapped early.

Pillow is optional (only PNG export needs it), so this module degrades to the old
per-character estimate when it — or the font — is unavailable.
"""
from __future__ import annotations

import re
from functools import lru_cache

#: family key -> (regular, bold). Shared with svg_raster so both agree.
FONT_STACK = {
    "segoe ui": (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\segoeuib.ttf"),
    "microsoft yahei": (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msyhbd.ttc"),
    "arial": (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
    "dejavu sans": ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
}
LATIN_STACK = FONT_STACK["segoe ui"] + FONT_STACK["arial"] + FONT_STACK["dejavu sans"]
CJK_STACK = FONT_STACK["microsoft yahei"] + FONT_STACK["dejavu sans"]
CJK = re.compile(r"[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]")

#: Measure at one size and divide: one cached font per weight is enough.
_REFERENCE_SIZE = 64


def _estimate(text: str) -> float:
    """The old fallback: CJK = 1em, Latin ~0.55em, spaces narrower."""
    total = 0.0
    for ch in text:
        code = ord(ch)
        if code >= 0x2E80 or 0xFF00 <= code <= 0xFF60:
            total += 1.0
        elif ch == " ":
            total += 0.28
        else:
            total += 0.55
    return total or 1.0


@lru_cache(maxsize=8)
def _font(bold: bool, cjk: bool):
    try:
        from PIL import ImageFont
    except Exception:
        return None
    stack = CJK_STACK if cjk else LATIN_STACK
    for path in stack:
        try:
            return ImageFont.truetype(path, _REFERENCE_SIZE, index=0)
        except OSError:
            continue
    return None


@lru_cache(maxsize=8192)
def _measure(text: str, bold: bool) -> float:
    font = _font(bold, bool(CJK.search(text)))
    if font is None:
        return -1.0
    try:
        return font.getlength(text) / float(_REFERENCE_SIZE)
    except Exception:
        return -1.0


def text_em(text: str, bold: bool = False) -> float:
    """Advance width of one line, in em (1.0 == one font size)."""
    if not text:
        return 1.0
    width = _measure(text, bold)
    if width < 0:
        return _estimate(text)
    return max(0.1, width)


def has_metrics() -> bool:
    """True when a real font could be loaded (Pillow + a font file)."""
    return _font(False, False) is not None
