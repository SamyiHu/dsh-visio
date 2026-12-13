"""Low-level XML, cell, colour, unit and text-metric helpers shared across engine/vsdx_*.py."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

NS_V = "http://schemas.microsoft.com/office/visio/2012/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_PR = "http://schemas.openxmlformats.org/package/2006/relationships"

ET.register_namespace("", NS_V)
ET.register_namespace("r", NS_R)
ET.register_namespace("pr", NS_PR)

V = "{%s}" % NS_V
R = "{%s}" % NS_R


def _v(tag: str) -> str:
    return V + tag


def _cell(el, name: str):
    for c in el.findall(_v("Cell")):
        if c.get("N") == name:
            return c
    return None


def _cellv(el, name: str, default=None):
    c = _cell(el, name)
    return c.get("V") if c is not None else default


def _f(el, name: str, default: float = 0.0) -> float:
    v = _cellv(el, name)
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


#: Characters XML 1.0 cannot carry at all. A lone surrogate or a C0 control
#: character written into a page part makes the whole package unparseable, so the
#: drawing stops opening — every string that reaches the package goes through
#: xml_safe() first.
_XML_BAD = re.compile("[\x00-\x08\x0B\x0C\x0E-\x1F\uD800-\uDFFF\uFFFE\uFFFF]")


def xml_safe(value) -> str:
    """Drop the characters XML cannot represent instead of corrupting the file."""
    return _XML_BAD.sub("", "" if value is None else str(value))


def _shape_text(el) -> str:
    t = el.find(_v("Text"))
    if t is None:
        return ""
    return "".join(t.itertext()).strip()


def _set_shape_text(el, text: str, runs: int = 0):
    """Replace the text; with `runs` > 0 keep per-line <cp IX> colour runs."""
    t = el.find(_v("Text"))
    if t is None:
        t = ET.SubElement(el, _v("Text"))
    for child in list(t):
        t.remove(child)
    t.text = None
    if runs <= 0:
        t.text = xml_safe(text)
        return
    parts = text.split("\n")
    for i, line in enumerate(parts):
        cp = ET.SubElement(t, _v("cp"))
        cp.set("IX", str(min(i, runs - 1)))
        cp.tail = xml_safe(("\n" if i else "") + line)


_HEX6 = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _hex6(value, default=None):
    """Strict '#RRGGBB' guard.  Everything that lands in an SVG attribute goes
    through here: a 7-character cell value used to pass on length alone, so a
    crafted .vsdx could close the attribute and inject markup into the panel."""
    if not isinstance(value, str):
        return default
    text = value.strip()
    return text.upper() if _HEX6.match(text) else default


def _rgb(value, default=None):
    if not value:
        return default
    m = re.match(r"^#([0-9A-Fa-f]{6})$", value.strip())
    if m:
        return "#" + m.group(1).upper()
    return default


class VsdxError(Exception):
    pass



def _u(el, name):
    """Unit attribute of a named cell (None when the cell has no U)."""
    if el is None:
        return None
    for c in el.findall(_v("Cell")):
        if c.get("N") == name:
            return c.get("U")
    return None


def _to_inches(value, unit):
    u = str(unit or "").upper()
    if u in ("MM", "MILLIMETERS"):
        return value / 25.4
    if u in ("CM",):
        return value / 2.54
    if u in ("M",):
        return value / 0.0254
    if u in ("PT",):
        return value / 72.0
    return value


def _fmt(v) -> str:
    s = ("%.10f" % float(v)).rstrip("0").rstrip(".")
    return s or "0"


def _esc(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace('"', "&quot;"))



def _text_em(text: str) -> float:
    """Advance width of a line in em, measured with the fonts the preview uses.

    text_metrics falls back to a per-character estimate when Pillow (or the font)
    is missing, so this never throws on a bare Python install.
    """
    if not text:
        return 1.0
    try:
        import text_metrics
        return text_metrics.text_em(text)
    except Exception:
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

