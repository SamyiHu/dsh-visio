# -*- coding: utf-8 -*-
"""Rasterise the SVG our own renderer emits — the same picture the panel shows.

The panel paints ``Vsdx.to_svg()`` in the browser.  The PNG export, ``snapshot``
and the stencil sheets paint *that same SVG string* here, so a PNG can never be
a second drawing routine that drifts: no second opinion about corners, arrow
heads or text metrics.

Supported subset — everything ``to_svg()`` emits, nothing invented:

    <g transform="rotate|translate|scale|matrix">   group transforms (nested)
    <rect> <circle> <ellipse> <line> <path>         shape primitives
    <text> with text-anchor / dominant-baseline     one line per <text>
    <marker> from <defs>, marker-start / marker-end  arrow heads
    stroke-dasharray, fill-opacity, stroke-linecap

``tests/test_svg_raster.py`` walks a real drawing and fails the moment the
generator starts emitting something this file cannot paint — that is the
contract that keeps the export honest.
"""
from __future__ import annotations

import base64
import io
import math
import re
import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw, ImageFont

SVG_NS = "{http://www.w3.org/2000/svg}"

#: Refuse absurd canvases instead of dying inside PIL.  A 400 dpi export of a
#: letter page is ~15 Mpx; anything past this is a mistake (a 500-inch page, a
#: wrong dpi) and deserves a readable error, not a MemoryError traceback.
MAX_PIXELS = 40_000_000


class RasterError(Exception):
    """The SVG cannot be painted as asked (usually: the canvas would be huge)."""

#: Supersampling factor: PIL has no antialiasing, so everything is painted at
#: 2x and reduced with LANCZOS.  Without it edges look like a 1995 screenshot.
SS = 2

#: Font stacks, in the order the SVG itself asks for them.  Rendering a
#: "Segoe UI" label with Microsoft YaHei made every export slightly wider than
#: the panel.
FONT_FILES = {
    "segoe ui": (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\segoeuib.ttf"),
    "arial": (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
    "microsoft yahei": (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msyhbd.ttc"),
    "dejavu sans": ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
}
DEFAULT_FONTS = (r"C:\Windows\Fonts\arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")

NUM = re.compile(r"-?\d+\.?\d*(?:[eE][-+]?\d+)?")
#: Characters the Latin UI fonts cannot draw.  The browser falls back per glyph
#: (Segoe UI -> Microsoft YaHei); this renderer picks the CJK font up front
#: instead, which is the same face the browser ends up using.
CJK = re.compile(r"[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]")
PATH_TOKEN = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|-?\d+\.?\d*(?:[eE][-+]?\d+)?")


# --------------------------------------------------------------------- colours

def _rgba(value, opacity=1.0):
    """CSS colour -> RGBA tuple; unknown keywords are transparent, not black."""
    if not value:
        return None
    text = value.strip()
    if text in ("none", "transparent"):
        return None
    if text.startswith("#"):
        digits = text[1:]
        if len(digits) == 3:
            digits = "".join(c * 2 for c in digits)
        if len(digits) not in (6, 8):
            return None
        r, g, b = (int(digits[i:i + 2], 16) for i in (0, 2, 4))
        a = int(digits[6:8], 16) if len(digits) == 8 else 255
        return (r, g, b, int(round(a * opacity)))
    found = re.match(r"rgba?\(([^)]+)\)", text)
    if found:
        parts = [p.strip() for p in found.group(1).split(",")]
        if len(parts) >= 3:
            r, g, b = (int(float(p)) for p in parts[:3])
            a = float(parts[3]) if len(parts) > 3 else 1.0
            return (r, g, b, int(round(255 * a * opacity)))
    return None


def _float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _float_list(value):
    return [float(n) for n in NUM.findall(value or "")]


# ------------------------------------------------------------------ transforms

class Matrix:
    """2-D affine transform in SVG order: x' = a*x + c*y + e, y' = b*x + d*y + f."""

    __slots__ = ("a", "b", "c", "d", "e", "f")

    def __init__(self, a=1.0, b=0.0, c=0.0, d=1.0, e=0.0, f=0.0):
        self.a, self.b, self.c, self.d, self.e, self.f = a, b, c, d, e, f

    def __matmul__(self, other):
        return Matrix(
            self.a * other.a + self.c * other.b,
            self.b * other.a + self.d * other.b,
            self.a * other.c + self.c * other.d,
            self.b * other.c + self.d * other.d,
            self.a * other.e + self.c * other.f + self.e,
            self.b * other.e + self.d * other.f + self.f,
        )

    def point(self, x, y):
        return (self.a * x + self.c * y + self.e, self.b * x + self.d * y + self.f)

    def scale_of(self):
        return math.hypot(self.a, self.b)

    def angle(self):
        """Rotation in degrees, positive clockwise on screen (SVG convention)."""
        return math.degrees(math.atan2(self.b, self.a))


def parse_transform(text):
    """Parse a transform list into one matrix (translate/scale/rotate/matrix)."""
    matrix = Matrix()
    if not text:
        return matrix
    for name, args in re.findall(r"(\w+)\s*\(([^)]*)\)", text):
        v = [float(n) for n in NUM.findall(args)]
        if name == "translate" and v:
            step = Matrix(1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0.0)
        elif name == "scale" and v:
            sx = v[0]
            sy = v[1] if len(v) > 1 else sx
            step = Matrix(sx, 0, 0, sy, 0, 0)
        elif name == "rotate" and v:
            angle = math.radians(v[0])
            cos, sin = math.cos(angle), math.sin(angle)
            step = Matrix(cos, sin, -sin, cos, 0, 0)
            if len(v) >= 3:
                cx, cy = v[1], v[2]
                step = Matrix(1, 0, 0, 1, cx, cy) @ step @ Matrix(1, 0, 0, 1, -cx, -cy)
        elif name == "matrix" and len(v) >= 6:
            step = Matrix(*v[:6])
        else:
            continue
        matrix = matrix @ step
    return matrix


# ----------------------------------------------------------------------- paths

def parse_path(d):
    """Flatten an SVG path into [(points, closed), ...].

    Our generator only emits M/L/Z (plus the marker's own M/L/Z), but curves and
    arcs are flattened anyway: a future curved connector must not silently turn
    into a straight chord or disappear.
    """
    tokens = PATH_TOKEN.findall(d or "")
    out, current, start = [], [], None
    command = None
    i = 0

    def flush(closed=False):
        nonlocal current, start
        if len(current) >= 2:
            out.append((list(current), closed))
        current = []
        start = None

    while i < len(tokens):
        token = tokens[i]
        if token.isalpha():
            command = token
            i += 1
            if command in "Zz":
                flush(closed=True)
                continue
        if command is None:
            break
        upper = command.upper()
        relative = command.islower()
        need = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7}.get(upper, 0)
        if need == 0 or i + need > len(tokens):
            break
        args = [float(tokens[i + k]) for k in range(need)]
        i += need
        base_x, base_y = (current[-1] if current else (0.0, 0.0))

        def pair(first, second):
            return (base_x + first, base_y + second) if relative else (first, second)

        if upper == "M":
            x, y = pair(args[0], args[1])
            if current:
                flush()
            current = [(x, y)]
            start = (x, y)
            command = "l" if relative else "L"
        elif upper == "L":
            current.append(pair(args[0], args[1]))
        elif upper == "H":
            current.append((base_x + args[0] if relative else args[0], base_y))
        elif upper == "V":
            current.append((base_x, base_y + args[0] if relative else args[0]))
        elif upper == "C":
            p = [pair(args[0], args[1]), pair(args[2], args[3]), pair(args[4], args[5])]
            for step in range(1, 9):
                t = step / 8.0
                mt = 1 - t
                current.append((
                    mt ** 3 * base_x + 3 * mt ** 2 * t * p[0][0] + 3 * mt * t ** 2 * p[1][0] + t ** 3 * p[2][0],
                    mt ** 3 * base_y + 3 * mt ** 2 * t * p[0][1] + 3 * mt * t ** 2 * p[1][1] + t ** 3 * p[2][1],
                ))
        elif upper == "Q":
            p = [pair(args[0], args[1]), pair(args[2], args[3])]
            for step in range(1, 9):
                t = step / 8.0
                mt = 1 - t
                current.append((
                    mt ** 2 * base_x + 2 * mt * t * p[0][0] + t ** 2 * p[1][0],
                    mt ** 2 * base_y + 2 * mt * t * p[0][1] + t ** 2 * p[1][1],
                ))
        elif upper in ("S", "T"):
            current.append(pair(args[-2], args[-1]))
        elif upper == "A":
            current.append(pair(args[5], args[6]))
    flush()
    return out


# ------------------------------------------------------------------- rendering

class Painter:
    """Walks the SVG tree with a transform stack and paints into a PIL image."""

    def __init__(self, svg, scale, background):
        self.root = ET.fromstring(svg)
        view = self.root.get("viewBox")
        if not view:
            raise ValueError("svg has no viewBox")
        vx, vy, vw, vh = (float(n) for n in NUM.findall(view)[:4])
        self.vx, self.vy = vx, vy
        self.scale = float(scale) * SS
        self.width = max(1, int(round(vw * self.scale)))
        self.height = max(1, int(round(vh * self.scale)))
        if self.width * self.height > MAX_PIXELS:
            raise RasterError(
                "page too large to rasterise: %d x %d px at this dpi (limit %d Mpx); "
                "lower dpi or the page size" % (self.width, self.height, MAX_PIXELS // 1_000_000))
        self.image = Image.new("RGBA", (self.width, self.height), _rgba(background) or (255, 255, 255, 255))
        self.layer = Image.new("RGBA", (self.width, self.height), (0, 0, 0, 0))
        self.draw = ImageDraw.Draw(self.layer)
        self.markers = {}
        self.gradients = {}
        self.patterns = {}
        self.font_cache = {}

    # -- helpers ------------------------------------------------------------
    def device(self, matrix, x, y):
        px, py = matrix.point(x, y)
        return ((px - self.vx) * self.scale, (py - self.vy) * self.scale)

    def font(self, family, size_px, bold, text=""):
        key = (family or "", int(max(4, size_px)), bold, bool(CJK.search(text)))
        cached = self.font_cache.get(key)
        if cached is not None:
            return cached
        names = [part.strip().lower() for part in (family or "").split(",") if part.strip()]
        if CJK.search(text):
            names = ["microsoft yahei"] + names
        stack = ()
        for name in names:
            stack += tuple(FONT_FILES.get(name, ()))
        chosen = None
        for path in stack + DEFAULT_FONTS:
            try:
                chosen = ImageFont.truetype(path, int(max(4, size_px)), index=0)
                break
            except OSError:
                continue
        if chosen is None:
            chosen = ImageFont.load_default()
        self.font_cache[key] = chosen
        return chosen

    # -- entry points -------------------------------------------------------
    def run(self):
        for marker in self.root.iter():
            tag = marker.tag.replace(SVG_NS, "")
            if tag == "marker":
                self.markers[marker.get("id")] = marker
            elif tag == "pattern":
                background = None
                fill = None
                for child in marker:
                    name = child.tag.replace(SVG_NS, "")
                    if name == "rect":
                        background = _rgba(child.get("fill"))
                    elif name == "line":
                        fill = _rgba(child.get("stroke"))
                if background or fill:
                    self.patterns[marker.get("id")] = {"bg": background or (255, 255, 255, 255),
                                                       "fg": fill or (0, 0, 0, 255),
                                                       "angle": marker.get("patternTransform") or ""}
            elif tag == "linearGradient":
                stops = []
                for stop in marker:
                    if stop.tag.replace(SVG_NS, "") != "stop":
                        continue
                    colour = _rgba(stop.get("stop-color"), _float(stop.get("stop-opacity"), 1.0))
                    if colour is not None:
                        stops.append((_float(stop.get("offset"), 0.0), colour))
                if stops:
                    self.gradients[marker.get("id")] = {
                        "x1": _float(marker.get("x1"), 0.0), "y1": _float(marker.get("y1"), 0.0),
                        "x2": _float(marker.get("x2"), 1.0), "y2": _float(marker.get("y2"), 0.0),
                        "stops": stops,
                    }
        self.walk(self.root, Matrix())
        self.image.alpha_composite(self.layer)
        return self.image.convert("RGB").resize(
            (max(1, self.width // SS), max(1, self.height // SS)), Image.LANCZOS)

    def walk(self, element, matrix):
        tag = element.tag.replace(SVG_NS, "")
        if tag in ("defs", "marker", "clipPath", "title", "desc"):
            return
        local = matrix @ parse_transform(element.get("transform", ""))
        if tag in ("g", "svg"):
            for child in element:
                self.walk(child, local)
            return
        handler = {
            "rect": self.paint_rect,
            "circle": self.paint_circle,
            "ellipse": self.paint_ellipse,
            "line": self.paint_line,
            "path": self.paint_path,
            "text": self.paint_text,
            "image": self.paint_image,
        }.get(tag)
        if handler is not None:
            handler(element, local)

    # -- paints -------------------------------------------------------------
    def _stroke(self, element, matrix):
        colour = _rgba(element.get("stroke"), _float(element.get("stroke-opacity"), 1.0))
        if colour is None:
            return None, 0
        width = _float(element.get("stroke-width"), 0.01)
        if "non-scaling-stroke" in (element.get("vector-effect") or ""):
            px = max(1, int(round(width)))
        else:
            px = max(1, int(round(width * self.scale)))
        return colour, px

    def paint_rect(self, element, matrix):
        x, y = _float(element.get("x")), _float(element.get("y"))
        w, h = _float(element.get("width")), _float(element.get("height"))
        points = [matrix.point(x, y), matrix.point(x + w, y),
                  matrix.point(x + w, y + h), matrix.point(x, y + h)]
        device = [self.device(matrix, px, py) for px, py in points]
        raw_fill = element.get("fill") or ""
        fill = raw_fill if raw_fill.startswith("url(#") else _rgba(raw_fill, _float(element.get("fill-opacity"), 1.0))
        if fill is not None:
            if isinstance(fill, str):
                xs = [p[0] for p in device]
                ys = [p[1] for p in device]
                box = (min(xs), min(ys), max(xs), max(ys))
                if not self._gradient(fill, device, box):
                    self._pattern_fill(fill, device, box)
            else:
                self.draw.polygon(device, fill=fill)
        stroke, width = self._stroke(element, matrix)
        if stroke is not None:
            self.draw.line(device + [device[0]], fill=stroke, width=width, joint="curve")

    def paint_circle(self, element, matrix):
        self._paint_ellipse(element, matrix, _float(element.get("r")), _float(element.get("r")))

    def paint_ellipse(self, element, matrix):
        self._paint_ellipse(element, matrix, _float(element.get("rx")), _float(element.get("ry")))

    def _paint_ellipse(self, element, matrix, rx, ry):
        if rx <= 0 or ry <= 0:
            return
        cx, cy = _float(element.get("cx")), _float(element.get("cy"))
        scale = self.scale
        w, h = max(2, int(round(rx * 2 * scale))), max(2, int(round(ry * 2 * scale)))
        tile = Image.new("RGBA", (w + 4, h + 4), (0, 0, 0, 0))
        fill = _rgba(element.get("fill"), _float(element.get("fill-opacity"), 1.0))
        stroke, stroke_w = self._stroke(element, matrix)
        ImageDraw.Draw(tile).ellipse([2, 2, w + 2, h + 2], fill=fill, outline=stroke, width=stroke_w)
        self._place_tile(tile, matrix, cx, cy)

    def paint_line(self, element, matrix):
        stroke, width = self._stroke(element, matrix)
        if stroke is None:
            return
        x1, y1 = _float(element.get("x1")), _float(element.get("y1"))
        x2, y2 = _float(element.get("x2")), _float(element.get("y2"))
        points = [(x1, y1), (x2, y2)]
        device = [self.device(matrix, x, y) for x, y in points]
        dash = _float_list(element.get("stroke-dasharray"))
        if dash:
            on = dash[0] * self.scale
            off = (dash[1] if len(dash) > 1 else dash[0]) * self.scale
            self._dashed(device, stroke, width, on, off)
        else:
            self.draw.line(device, fill=stroke, width=width)
        self._arrow(element, matrix, points, stroke, width)

    def paint_path(self, element, matrix):
        raw_fill = element.get("fill") or ""
        fill = raw_fill if raw_fill.startswith("url(#") else _rgba(raw_fill, _float(element.get("fill-opacity"), 1.0))
        stroke, width = self._stroke(element, matrix)
        if fill is None and stroke is None:
            return
        polylines = parse_path(element.get("d", ""))
        dash = _float_list(element.get("stroke-dasharray"))
        for points, closed in polylines:
            if len(points) < 2:
                continue
            device = [self.device(matrix, x, y) for x, y in points]
            if fill is not None and (closed or len(points) > 2):
                if isinstance(fill, str):
                    xs = [p[0] for p in device]
                    ys = [p[1] for p in device]
                    box = (min(xs), min(ys), max(xs), max(ys))
                    if not self._gradient(fill, device, box):
                        self._pattern_fill(fill, device, box)
                else:
                    self.draw.polygon(device, fill=fill)
            if stroke is not None:
                stroke_pts = device + [device[0]] if (closed and device[0] != device[-1]) else device
                if dash:
                    on = dash[0] * self.scale
                    off = (dash[1] if len(dash) > 1 else dash[0]) * self.scale
                    self._dashed(stroke_pts, stroke, width, on, off)
                else:
                    self.draw.line(stroke_pts, fill=stroke, width=width, joint="curve")
        if stroke is not None and polylines:
            self._arrow(element, matrix, polylines[-1][0] if len(polylines) == 1 else polylines[-1][0], stroke, width)

    def paint_image(self, element, matrix):
        """Embedded pictures arrive as data: URIs (the panel shows them too)."""
        href = element.get("href") or element.get("{http://www.w3.org/1999/xlink}href")
        if not href or not href.startswith("data:") or ";base64," not in href:
            return
        try:
            payload = href.split(";base64,", 1)[1]
            picture = Image.open(io.BytesIO(base64.b64decode(payload))).convert("RGBA")
        except Exception:
            return
        x, y = _float(element.get("x")), _float(element.get("y"))
        w, h = _float(element.get("width")), _float(element.get("height"))
        if w <= 0 or h <= 0:
            return
        tile = picture.resize((max(1, int(round(w * self.scale))), max(1, int(round(h * self.scale)))),
                              Image.LANCZOS)
        px, py = self.device(matrix, x, y)
        angle = matrix.angle()
        if abs(angle) > 0.01:
            tile = tile.rotate(-angle, resample=Image.BICUBIC, expand=True)
        self.layer.alpha_composite(tile, (int(round(px)), int(round(py))))

    def _gradient(self, fill, device_points, box):
        """Paint a linear gradient inside a polygon (SVG objectBoundingBox)."""
        if not isinstance(fill, str) or not fill.startswith("url(#"):
            return False
        key = fill[5:].rstrip(")")
        grad = self.gradients.get(key)
        if not grad:
            return False
        left, top, right, bottom = (int(round(v)) for v in box)
        w, h = right - left, bottom - top
        if w <= 0 or h <= 0:
            return False
        dx = (grad["x2"] - grad["x1"]) * w
        dy = (grad["y2"] - grad["y1"]) * h
        if abs(dx) < 1e-6 and abs(dy) < 1e-6:
            return False
        angle = math.degrees(math.atan2(dy, dx))
        # Image.linear_gradient runs top->bottom; rotate a SQUARE ramp along the
        # gradient vector and crop the middle, so no transparent corner survives.
        side = int(math.ceil(math.hypot(w, h)))
        ramp = Image.linear_gradient("L").resize((side, side), Image.BILINEAR)
        ramp = ramp.rotate(angle - 90, resample=Image.BILINEAR)
        if angle > 90 or angle < -180:
            ramp = Image.eval(ramp, lambda value: 255 - value)
        left_crop = (side - w) // 2
        top_crop = (side - h) // 2
        ramp = ramp.crop((left_crop, top_crop, left_crop + w, top_crop + h))
        stops = grad["stops"]
        base = Image.new("RGBA", (w, h), stops[0][1])
        previous = 0.0
        for offset, colour in stops[1:]:
            low = int(round(previous * 255))
            span = max(1, int(round(offset * 255)) - low)
            layer = Image.new("RGBA", (w, h), colour)
            # the ramp (0..255) becomes the blend factor across this stop's band
            mask = ramp.point(lambda value, low=low, span=span:
                              max(0, min(255, int(round((value - low) * 255.0 / span)))))
            base = Image.composite(layer, base, mask)
            previous = offset
        shape = Image.new("L", (w, h), 0)
        ImageDraw.Draw(shape).polygon([(x - left, y - top) for x, y in device_points], fill=255)
        self.layer.paste(base, (left, top), shape)
        return True

    def _pattern_fill(self, fill, device_points, box):
        """Legacy FillPattern hatch: background colour plus evenly spaced lines."""
        if not isinstance(fill, str) or not fill.startswith("url(#"):
            return False
        spec = self.patterns.get(fill[5:].rstrip(")"))
        if not spec:
            return False
        left, top = int(round(box[0])), int(round(box[1]))
        w, h = int(round(box[2] - box[0])), int(round(box[3] - box[1]))
        if w <= 0 or h <= 0:
            return False
        tile = Image.new("RGBA", (w, h), spec["bg"])
        draw = ImageDraw.Draw(tile)
        step = max(4, int(round(0.08 * self.scale)))
        horizontal = "90" in spec["angle"]
        vertical = "0" in spec["angle"] or not spec["angle"]
        width = max(1, int(round(0.012 * self.scale)))
        if horizontal:
            for y in range(0, h + step, step):
                draw.line([(0, y), (w, y)], fill=spec["fg"], width=width)
        elif vertical:
            for x in range(0, w + step, step):
                draw.line([(x, 0), (x, h)], fill=spec["fg"], width=width)
        else:
            for offset in range(-h, w + h, step):
                draw.line([(offset, 0), (offset - h, h)], fill=spec["fg"], width=width)
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).polygon([(x - left, y - top) for x, y in device_points], fill=255)
        self.layer.paste(tile, (left, top), mask)
        return True

    @staticmethod
    def _shapen(font, text):
        """The part of `text` this font can actually lay out.

        libraqm refuses the whole run when the font has no glyph for one of its
        characters (an emoji on a box without an emoji font), and that used to
        abort the entire PNG export with "raqm_layout() failed". Dropping the
        unrenderable characters loses a glyph; losing the export is worse.
        """
        try:
            font.getbbox(text)
            return text
        except Exception:
            out = []
            for char in text:
                try:
                    font.getbbox(char)
                    out.append(char)
                except Exception:
                    out.append("?")
            return "".join(out)

    def paint_text(self, element, matrix):
        text = "".join(element.itertext())
        if not text.strip():
            return
        size = _float(element.get("font-size"), 0.22)
        colour = _rgba(element.get("fill"), _float(element.get("fill-opacity"), 1.0)) or (0, 0, 0, 255)
        family = element.get("font-family") or (self.root.get("font-family") or "")
        bold = element.get("font-weight") in ("600", "700", "bold", "bolder")
        font = self.font(family, size * self.scale, bold, text)
        text = self._shapen(font, text)
        anchor = element.get("text-anchor", "start")
        baseline = element.get("dominant-baseline", "alphabetic")
        x, y = _float(element.get("x")), _float(element.get("y"))

        ascent, descent = font.getmetrics()
        box = font.getbbox(text)
        text_w = box[2] - box[0]
        pad = max(4, int(round((ascent + descent) * 0.35)))
        tile = Image.new("RGBA", (max(1, int(text_w + pad * 2)), max(1, int(ascent + descent + pad * 2))), (0, 0, 0, 0))
        # The anchor point inside the tile: horizontal by text-anchor, vertical by
        # dominant-baseline (middle = the middle of the ascent/descent box).
        ax = pad + (text_w / 2.0 if anchor == "middle" else (text_w if anchor == "end" else 0.0))
        if baseline in ("middle", "central"):
            ay = pad + (ascent - descent) / 2.0
        elif baseline in ("hanging", "text-top"):
            ay = pad + ascent
        else:
            ay = pad + ascent
        # "ls"/"ms"/"rs" = left/centre/right of the baseline: ax IS the anchor
        anchor_code = {"middle": "ms", "end": "rs"}.get(anchor, "ls")
        try:
            ImageDraw.Draw(tile).text((ax, ay), text, font=font, fill=colour, anchor=anchor_code)
        except Exception:
            # Last resort: an unrenderable run must not take the whole export down.
            return
        px, py = self.device(matrix, x, y)
        angle = matrix.angle()
        anchor_x, anchor_y = ax, ay
        if abs(angle) > 0.01:
            # Rotate with expansion (the run must not be clipped) and track where
            # the anchor lands, so it still sits exactly on (px, py).
            theta = math.radians(-angle)
            cos_t, sin_t = math.cos(theta), math.sin(theta)
            old_cx, old_cy = tile.width / 2.0, tile.height / 2.0
            new_w = int(abs(tile.width * cos_t) + abs(tile.height * sin_t)) + 2
            new_h = int(abs(tile.width * sin_t) + abs(tile.height * cos_t)) + 2
            rel_x, rel_y = anchor_x - old_cx, anchor_y - old_cy
            anchor_x = new_w / 2.0 + (rel_x * cos_t + rel_y * sin_t)
            anchor_y = new_h / 2.0 + (-rel_x * sin_t + rel_y * cos_t)
            tile = tile.rotate(-angle, resample=Image.BICUBIC, expand=True)
        self.layer.alpha_composite(tile, (int(round(px - anchor_x)), int(round(py - anchor_y))))

    # -- placing ------------------------------------------------------------
    def _place_tile(self, tile, matrix, cx, cy):
        px, py = self.device(matrix, cx, cy)
        angle = matrix.angle()
        if abs(angle) > 0.01:
            tile = tile.rotate(-angle, resample=Image.BICUBIC, expand=True)
        self.layer.alpha_composite(tile, (int(round(px - tile.width / 2)),
                                          int(round(py - tile.height / 2))))

    def _dashed(self, points, colour, width, on, off):
        if on <= 0:
            on, off = 4.0, 3.0
        want, cur = True, on
        for index in range(len(points) - 1):
            (x1, y1), (x2, y2) = points[index], points[index + 1]
            seg = math.hypot(x2 - x1, y2 - y1)
            if seg <= 0:
                continue
            ux, uy = (x2 - x1) / seg, (y2 - y1) / seg
            t = 0.0
            while t < seg - 1e-9:
                step = min(cur, seg - t)
                if want:
                    self.draw.line([(x1 + ux * t, y1 + uy * t),
                                    (x1 + ux * (t + step), y1 + uy * (t + step))],
                                   fill=colour, width=width)
                t += step
                cur -= step
                if cur <= 1e-9:
                    want = not want
                    cur = on if want else off

    def _arrow(self, element, matrix, points, colour, stroke_width_px):
        """Paint marker-start / marker-end from <defs> at the right size and angle."""
        for attr, index, neighbour in (("marker-end", -1, -2), ("marker-start", 0, 1)):
            ref = element.get(attr)
            if not ref:
                continue
            marker = self.markers.get(ref.split("#")[-1].rstrip(")"))
            if marker is None or len(points) < 2:
                continue
            view = _float_list(marker.get("viewBox"))
            marker_w = _float(marker.get("markerWidth"), 3.0)
            marker_h = _float(marker.get("markerHeight"), 3.0)
            ref_x = _float(marker.get("refX"))
            ref_y = _float(marker.get("refY"))
            shape = None
            for child in marker:
                if child.tag.replace(SVG_NS, "") == "path":
                    shape = child
                    break
            if shape is None or len(view) < 4 or not marker_w or not view[2]:
                continue
            unit = (stroke_width_px / self.scale) * marker_w / view[2]
            tip, tail = points[index], points[neighbour]
            angle = math.atan2(matrix.point(*tip)[1] - matrix.point(*tail)[1],
                               matrix.point(*tip)[0] - matrix.point(*tail)[0])
            cos, sin = math.cos(angle), math.sin(angle)
            if attr == "marker-start":
                cos, sin = -cos, -sin
            tip_px = self.device(matrix, *tip)
            fill = _rgba(shape.get("fill")) or colour or (0, 0, 0, 255)
            for path_points, _closed in parse_path(shape.get("d", "")):
                device = []
                for (mx, my) in path_points:
                    ux = (mx - ref_x) * unit
                    uy = (my - ref_y) * unit * ((marker_h / marker_w) if marker_w else 1.0)
                    rx = ux * cos - uy * sin
                    ry = ux * sin + uy * cos
                    device.append((tip_px[0] + rx * self.scale, tip_px[1] + ry * self.scale))
                if len(device) >= 2:
                    self.draw.polygon(device, fill=fill)


def rasterize(svg, scale=1.0, background="#FFFFFF"):
    """Paint our SVG at `scale` pixels per user unit (inch)."""
    return Painter(svg, scale, background).run()
