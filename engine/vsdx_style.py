"""Theme, stylesheet/master inheritance, style resolution and geometry extraction for Vsdx."""
from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET

from vsdx_xml import VsdxError, _hex6, _rgb, _v


class VsdxStyleMixin:
    """Style, master geometry, text run and view-box methods mixed into Vsdx."""

    def text_segments(self, shape_id, page: int = 1):
        """Rich-text runs of a shape: [{'text','color','pt','bold'}] with Character styles applied."""
        part = self.page_part(page)
        root = self._xml(part)
        target = str(shape_id)
        node = None
        for sh, _p, _d in self._iter_shapes(root.find(_v("Shapes"))):
            if sh.get("ID") == target:
                node = sh
                break
        if node is None:
            return []
        text_el = node.find(_v("Text"))
        if text_el is None:
            return []
        styles = {}
        for sec in node.findall(_v("Section")):
            if sec.get("N") == "Character":
                for row in sec.findall(_v("Row")):
                    ix = row.get("IX") or "0"
                    styles[ix] = {c.get("N"): c.get("V") for c in row.findall(_v("Cell"))}
        theme = self.theme().get("colors", {})
        variants = self.theme_variants()
        accent = (variants[0].get("varColor1") if variants else None) or theme.get("accent1")

        def parse_pt(v):
            try:
                f = float(v)
                return f * 72.0 if f < 2 else f
            except (TypeError, ValueError):
                return None

        out = []

        def emit(txt, ix):
            if not txt:
                return
            st = styles.get(ix, {})
            color = st.get("Color")
            if color and str(color).lower() == "themed":
                color = theme.get("dk1")
            if not st.get("Size"):
                st = dict(styles.get("0", {}), **st)
            seg = {
                "text": txt,
                "color": (str(color).upper() if color and str(color).startswith("#") else None),
                "pt": parse_pt(st.get("Size")),
                "bold": str(st.get("Style") or "") == "1",
            }
            out.append(seg)

        def walk(el, ix):
            if el.text:
                emit(el.text, ix)
            for child in el:
                cur = ix
                if child.tag == _v("cp"):
                    cur = child.get("IX") or "0"
                else:
                    walk(child, ix)
                if child.tail:
                    emit(child.tail, cur)

        walk(text_el, "0")
        return out

    # ------------------------------------------------------------- theme/palette
    def theme(self):
        """Colours and fonts of visio/theme/theme1.xml (DrawingML colour scheme)."""
        cached = getattr(self, "_theme", None)
        if cached is not None:
            return cached
        colors, fonts = {}, {}
        try:
            root = self._xml("visio/theme/theme1.xml")
            a = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
            scheme = root.find(".//%sclrScheme" % a)
            if scheme is not None:
                for slot in scheme:
                    name = slot.tag.split("}")[-1]
                    clr = list(slot)[0] if len(slot) else None
                    if clr is None:
                        continue
                    val = clr.get("val") or clr.get("lastClr")
                    if val:
                        colors[name] = "#" + val.upper()
            fs_ = root.find(".//%sfontScheme" % a)
            if fs_ is not None:
                for kind in ("majorFont", "minorFont"):
                    node = fs_.find("%s%s" % (a, kind))
                    if node is None:
                        continue
                    latin = node.find("%slatin" % a)
                    if latin is not None and latin.get("typeface"):
                        fonts[kind] = latin.get("typeface")
        except (VsdxError, ET.ParseError):
            pass
        self._theme = {"colors": colors, "fonts": fonts}
        return self._theme

    def palette(self):
        """Document colour palette (visio/document.xml <Colors>)."""
        cached = getattr(self, "_palette", None)
        if cached is not None:
            return cached
        pal = {}
        try:
            root = self._xml("visio/document.xml")
            colors = root.find(_v("Colors"))
            if colors is not None:
                for e in colors.findall(_v("ColorEntry")):
                    ix, rgb = e.get("IX"), e.get("RGB")
                    if ix and rgb and re.match(r"^[0-9A-Fa-f]{6}$", str(rgb).strip()):
                        pal[str(ix)] = "#" + str(rgb).strip().upper()
        except (VsdxError, ET.ParseError):
            pass
        self._palette = pal
        return pal

    def resolve_color(self, value):
        """'#RRGGBB' | palette index | 'Themed' -> '#RRGGBB' or None."""
        if value is None:
            return None
        v = str(value).strip()
        safe = _hex6(v)
        if safe:
            return safe
        if v.isdigit():
            return self.palette().get(v)
        if v.lower() == "themed":
            return None
        return None

    def _master_cells(self, master_part):
        cache = getattr(self, "_mcells", None)
        if cache is None:
            cache = self._mcells = {}
        if master_part in cache:
            return cache[master_part]
        cells = {}
        try:
            root = self._xml(master_part)
            shapes = root.find(_v("Shapes"))
            sh = shapes.find(_v("Shape")) if shapes is not None else None
            if sh is not None:
                for c in sh.findall(_v("Cell")):
                    cells[c.get("N")] = c.get("V")
        except (VsdxError, ET.ParseError):
            pass
        cache[master_part] = cells
        return cells

    def _master_layers(self, master_part, sheets):
        """Master shape cells (with formulas) followed by the master's own style sheets."""
        cache = getattr(self, "_mlayers", None)
        if cache is None:
            cache = self._mlayers = {}
        if master_part in cache:
            return cache[master_part]
        layers = []
        try:
            root = self._xml(master_part)
            shapes = root.find(_v("Shapes"))
            sh = shapes.find(_v("Shape")) if shapes is not None else None
            if sh is not None:
                cells = {}
                for c in sh.findall(_v("Cell")):
                    cells[c.get("N")] = (c.get("V"), c.get("F"))
                layers.append(cells)
                for key in ("LineStyle", "FillStyle", "TextStyle"):
                    sid = str(sh.get(key) or "")
                    if sid and sid in sheets:
                        layers.append(sheets[sid])
        except (VsdxError, ET.ParseError):
            pass
        cache[master_part] = layers
        return layers

    def shape_cells_with_inheritance(self, shape_id, page: int = 1):
        """Local cells over master cells."""
        det = self.shape(shape_id, page)
        cells = dict(det["cells"])
        mid = det.get("master")
        parts = self.masters()
        if mid and mid in parts and parts[mid].get("part"):
            for k, v in self._master_cells(parts[mid]["part"]).items():
                cells.setdefault(k, v)
        return cells

    def stylesheets(self):
        """document.xml <StyleSheets>: id -> {cell: (value, formula)}."""
        cached = getattr(self, "_stylesheets", None)
        if cached is not None:
            return cached
        sheets = {}
        try:
            root = self._xml("visio/document.xml")
            node = root.find(_v("StyleSheets"))
            if node is not None:
                for sheet in node.findall(_v("StyleSheet")):
                    cells = {}
                    for c in sheet.findall(_v("Cell")):
                        cells[c.get("N")] = (c.get("V"), c.get("F"))
                    # A sheet can itself inherit from another one: keep the refs so
                    # style() can apply the whole chain (base first), not one level.
                    based = [str(sheet.get(k)) for k in ("LineStyle", "FillStyle", "TextStyle")
                             if str(sheet.get(k) or "") in ('',) or sheet.get(k)]
                    cells["__based__"] = [b for b in based if b and b != str(sheet.get("ID"))]
                    sheets[str(sheet.get("ID"))] = cells
        except (VsdxError, ET.ParseError):
            pass
        self._stylesheets = sheets
        return sheets

    def theme_variants(self):
        """vt:variationClrSchemeLst -> list of {'varColor1': '#RRGGBB', ...}."""
        cached = getattr(self, "_variants", None)
        if cached is not None:
            return cached
        out = []
        try:
            root = self._xml("visio/theme/theme1.xml")
            vt = "{http://schemas.microsoft.com/office/visio/2012/theme}"
            lst = root.find(".//%svariationClrSchemeLst" % vt)
            if lst is not None:
                for scheme in lst.findall(vt + "variationClrScheme"):
                    d = {}
                    for ch in scheme:
                        name = ch.tag.split("}")[-1]
                        clr = list(ch)[0] if len(ch) else None
                        val = clr.get("val") if clr is not None else None
                        if val and re.match(r"^[0-9A-Fa-f]{6}$", str(val).strip()):
                            d[name] = "#" + str(val).strip().upper()
                    out.append(d)
        except (VsdxError, ET.ParseError):
            pass
        self._variants = out
        return out

    _STALE_PRONE = ("LineColor", "FillForegnd", "FillForeground", "FillBkgnd", "LinePattern", "FillPattern")

    def style(self, shape_id, page: int = 1):
        """Resolved fill / line / text colours, weight and arrows.

        Resolution order per cell: shape (unless its formula is Inh) -> style sheet
        (LineStyle / FillStyle / TextStyle) -> master -> theme.  Themed values use the
        theme's first variation colour scheme, the way Visio's default theme paints.
        """
        try:
            det = self.shape(shape_id, page)
        except VsdxError:
            return {}
        sheets = self.stylesheets()
        layers = [{k: (v, det.get("formulas", {}).get(k)) for k, v in det["cells"].items()}]
        style_ids = []
        for key in ("LineStyle", "FillStyle", "TextStyle"):
            sid = str((det.get("styles") or {}).get(key) or "")
            if sid and sid not in style_ids:
                style_ids.append(sid)
        def chain_of(sid):
            """[base, ..., leaf] following StyleSheet -> StyleSheet references."""
            out, seen = [], set()
            while sid and sid in sheets and sid not in seen:
                seen.add(sid)
                out.append(sid)
                refs = sheets[sid].get("__based__") or []
                sid = refs[0] if refs else None
            return out  # leaf first: raw() takes the first layer that defines a cell

        for sid in style_ids:
            for layer_id in chain_of(sid):
                layers.append({k: v for k, v in sheets[layer_id].items() if k != "__based__"})
        mid = det.get("master")
        mparts = self.masters()
        if mid and mid in mparts and mparts[mid].get("part"):
            layers.extend(self._master_layers(mparts[mid]["part"], sheets))
        style_cells = set()
        for layer in layers[1:]:
            style_cells.update(layer.keys())
        # "No Style" sheet is the last resort, never before the master
        if "0" in sheets:
            layers.append({k: v for k, v in sheets["0"].items() if k != "__based__"})

        def raw(name):
            """Cell value with Visio semantics: THEMEVAL / Themed -> theme, Inh -> next layer."""
            for layer in layers:
                if name not in layer:
                    continue
                val, formula = layer[name]
                if val is None or val == "":
                    continue
                fl = (formula or "").strip().lower()
                if str(val).strip().lower() == "themed" or "themeval" in fl:
                    return ("__themed__", name)
                if fl == "inh" and name in style_cells and name in self._STALE_PRONE:
                    continue          # a style sheet owns this cell, the cached colour is stale
                return val
            return None

        theme = self.theme().get("colors", {})
        variants = self.theme_variants()
        v0 = variants[0] if variants else {}
        accent = v0.get("varColor1") or theme.get("accent1")

        def shade(hex_color, factor):
            safe = _hex6(hex_color)
            if not safe:
                return None
            r, g, b = int(safe[1:3], 16), int(safe[3:5], 16), int(safe[5:7], 16)
            return "#%02X%02X%02X" % (int(r * factor), int(g * factor), int(b * factor))

        def themed(name):
            if name in ("FillForegnd", "FillForeground", "FillBkgnd", "FillColor"):
                return accent
            if name == "LineColor":
                return shade(accent, 0.76)      # Visio paints lines a shade darker than the fill
            if name in ("TextColor", "Color"):
                return theme.get("dk1") or "#000000"
            return None

        def color(name):
            val = raw(name)
            if val is None or val == "":
                return None
            if isinstance(val, tuple):
                return themed(val[1])
            txt = str(val).strip()
            if txt.lower() == "themed":
                return themed(name)
            safe = _hex6(txt)
            if safe:
                return safe
            if txt.isdigit():
                return self.palette().get(txt)
            return None

        def scalar(name, default=None):
            v = raw(name)
            return default if v is None or isinstance(v, tuple) else v

        pattern = str(scalar("FillPattern", "1"))
        fill = color("FillForegnd") or color("FillForeground")
        if fill is None and pattern not in ("0", "1"):
            fill = color("FillBkgnd")
        if pattern == "0":
            fill = None
        line = color("LineColor") or shade(accent, 0.76) or theme.get("dk1")
        if str(scalar("LinePattern", "1")) == "0":
            line = None

        text_color, font_pt = None, None
        units = det.get("units") or {}

        def in_points(name, value):
            """Visio writes points with U="PT"; internal inches have no unit."""
            return value if str(units.get(name) or "").upper() == "PT" else value * 72.0

        for sec in det["sections"].get("Character", []):
            for row in sec["rows"]:
                tc = row["cells"].get("Color")
                if tc and text_color is None:
                    text_color = themed("Color") if str(tc).lower() == "themed" else _rgb(str(tc), None)
                if row["cells"].get("Size") and font_pt is None:
                    try:
                        v = float(row["cells"]["Size"])
                        font_pt = v if str(units.get("Size") or "").upper() == "PT" else v * 72.0
                    except ValueError:
                        pass
        if font_pt is None and raw("Char.Size"):
            try:
                v = float(raw("Char.Size"))
                font_pt = v if str(units.get("Char.Size") or "").upper() == "PT" else v * 72.0
            except (TypeError, ValueError):
                pass

        weight = None
        try:
            if scalar("LineWeight") is not None:
                weight = float(scalar("LineWeight"))
                if str(units.get("LineWeight") or "").upper() == "PT":
                    weight = weight / 72.0
        except (TypeError, ValueError):
            weight = None

        gradient = None
        try:
            grad_type = int(float(str(raw("FillGradType") or 0)))
        except (TypeError, ValueError):
            grad_type = 0
        if grad_type and fill:
            try:
                angle = float(str(raw("FillGradAngle") or 0))
            except (TypeError, ValueError):
                angle = 0.0
            back = _hex6(str(raw("FillBkgnd") or "")) or fill
            gradient = {"type": grad_type, "angle": angle, "from": fill, "to": back}

        shadow = None
        try:
            shdw_type = int(float(str(raw("ShapeShdwType") or 0)))
        except (TypeError, ValueError):
            shdw_type = 0
        if shdw_type:
            try:
                dx = float(str(raw("ShdwOffsetX") or 0.08))
            except (TypeError, ValueError):
                dx = 0.08
            try:
                dy = float(str(raw("ShdwOffsetY") or -0.08))
            except (TypeError, ValueError):
                dy = -0.08
            shadow = {"color": _hex6(str(raw("ShdwForegnd") or "")) or "#9AA3AF", "dx": dx, "dy": dy}

        return {
            "fill": fill,
            "line": line,
            "text": text_color,
            "gradient": gradient,
            "shadow": shadow,
            "font_pt": font_pt,
            "weight_in": weight,
            "pattern": str(scalar("LinePattern", "1")),
            "dash": str(scalar("LinePattern", "1")),
            "end_arrow": str(scalar("EndArrow", "0")),
            "theme": theme,
            "variants": v0,
        }

    def _master_key(self, master_id):
        """Master lookup by numeric id, then by NameU — some generators write
        Master="Process" instead of the numeric id, and both must resolve."""
        masters = self.masters()
        key = str(master_id or "").strip()
        if key in masters:
            return key
        lowered = key.lower()
        for mid, meta in masters.items():
            if str(meta.get("name") or "").strip().lower() == lowered:
                return mid
        return None

    def _master_geometry(self, master_id):
        """Every shape of a master, as 0..1 fractions of the master's own box.

        A master part is a mini page: it can hold one shape (a plain stencil
        symbol) or several (an icon plus its label, a callout with a pointer).
        Instances carry no Geometry at all, so this is the only outline the
        preview can draw.  Coordinates come back normalised to the union box so
        the caller can scale them into the instance's box regardless of where the
        master's shapes sit.
        """
        try:
            key = self._master_key(master_id)
            meta = self.masters().get(key) if key else None
            if not meta or not meta.get("part"):
                return None
            root = self._xml(meta["part"])
        except VsdxError:
            return None
        shapes_el = root.find(_v("Shapes"))
        if shapes_el is None:
            return None

        def cells_of(node):
            return {c.get("N"): c.get("V") for c in node.findall(_v("Cell"))}

        collected = []          # (kind, payload, no_fill, no_line)
        for sh in shapes_el.findall(_v("Shape")):
            cells = cells_of(sh)
            try:
                w = float(cells.get("Width") or 0.0)
                h = float(cells.get("Height") or 0.0)
                ox = float(cells.get("PinX") or 0.0) - float(cells.get("LocPinX") or (w / 2.0))
                oy = float(cells.get("PinY") or 0.0) - float(cells.get("LocPinY") or (h / 2.0))
            except (TypeError, ValueError):
                continue
            if w <= 0 or h <= 0:
                continue
            for sec in sh.findall(_v("Section")):
                if sec.get("N") != "Geometry":
                    continue
                sec_cells = cells_of(sec)
                if str(sec_cells.get("NoShow") or "0") not in ("0", ""):
                    continue
                no_fill = str(sec_cells.get("NoFill") or "0") not in ("0", "")
                no_line = str(sec_cells.get("NoLine") or "0") not in ("0", "")
                current = None
                for row in sec.findall(_v("Row")):
                    kind = str(row.get("T") or "")
                    rc = cells_of(row)

                    def val(name, default=0.0):
                        try:
                            raw = rc.get(name)
                            return float(raw) if raw not in (None, "") else default
                        except (TypeError, ValueError):
                            return default

                    rel = kind.startswith("Rel")
                    base = kind[3:] if rel else kind
                    if base in ("MoveTo", "LineTo", "PolylineTo", "ArcTo", "NURBSTo", "SplineKnot"):
                        x, y = val("X"), val("Y")
                        if rel:
                            x, y = x * w, y * h
                        point = (ox + x, oy + y)
                        if base == "MoveTo" or current is None:
                            current = [point]
                            collected.append(("path", current, no_fill, no_line))
                        else:
                            current.append(point)
                    elif base == "Ellipse":
                        cx, cy, rx, ry = val("X"), val("Y"), val("A"), val("B")
                        if rel:
                            cx, cy, rx, ry = cx * w, cy * h, rx * w, ry * h
                        collected.append(("ellipse", (ox + cx, oy + cy, abs(rx), abs(ry)),
                                          no_fill, no_line))
                        current = None
        if not collected:
            return None

        xs, ys = [], []
        for kind, payload, _nf, _nl in collected:
            if kind == "path":
                xs.extend(p[0] for p in payload)
                ys.extend(p[1] for p in payload)
            else:
                cx, cy, rx, ry = payload
                xs.extend([cx - rx, cx + rx])
                ys.extend([cy - ry, cy + ry])
        minx, maxx = min(xs), max(xs)
        miny, maxy = min(ys), max(ys)
        bw = maxx - minx
        bh = maxy - miny
        if bw <= 1e-9 or bh <= 1e-9:
            return None

        paths = []
        for kind, payload, no_fill, no_line in collected:
            if kind == "path":
                pts = [((x - minx) / bw, (y - miny) / bh) for x, y in payload]
                closed = len(pts) > 2 and abs(pts[0][0] - pts[-1][0]) < 1e-6 and abs(pts[0][1] - pts[-1][1]) < 1e-6
                paths.append({"pts": pts, "closed": closed, "no_fill": no_fill, "no_line": no_line})
            else:
                cx, cy, rx, ry = payload
                paths.append({"ellipse": ((cx - minx) / bw, (cy - miny) / bh, rx / bw, ry / bh),
                              "closed": True, "no_fill": no_fill, "no_line": no_line})
        return paths, 1.0, 1.0

    def geometry_paths(self, shape_id, page: int = 1):
        """Real outline of a shape in page coordinates (inches, y up).

        Honours the Rel* row types (coordinates in 0..1 of Width/Height), the
        PinPoint/LocPin offset and FlipX/FlipY, so previews match what Visio
        draws instead of a bounding box. Returns subpaths:
        {"pts": [(x, y), ...], "closed": bool, "no_fill": bool, "no_line": bool}
        or {"ellipse": (cx, cy, rx, ry), ...} for Ellipse rows.
        """
        try:
            sh = self.shape(shape_id, page)
        except VsdxError:
            return []
        cells = sh["cells"]

        def num(name, default=0.0):
            v = cells.get(name)
            try:
                return float(v) if v not in (None, "") else default
            except (TypeError, ValueError):
                return default

        w, h = num("Width"), num("Height")
        ox = num("PinX") - num("LocPinX")
        oy = num("PinY") - num("LocPinY")
        fx = str(cells.get("FlipX") or "0") not in ("0", "")
        fy = str(cells.get("FlipY") or "0") not in ("0", "")

        # Visio has no Skew cell, but generators that bend a shape (oblique icons,
        # sheared blocks) write SkewX / SkewY in degrees next to Angle. Honouring
        # them keeps those drawings from looking squashed into their bounding box.
        skew_x = math.radians(num("SkewX"))
        skew_y = math.radians(num("SkewY"))
        cx, cy = w / 2.0, h / 2.0

        def to_page(x, y):
            if fx:
                x = w - x
            if fy:
                y = h - y
            if skew_x or skew_y:
                dx, dy = x - cx, y - cy
                x = cx + dx + math.tan(skew_x) * dy
                y = cy + dy + math.tan(skew_y) * dx
            return (ox + x, oy + y)

        paths = []
        for sec in sh["sections"].get("Geometry") or []:
            sec_cells = sec.get("cells") or {}
            if str(sec_cells.get("NoShow") or "0") not in ("0", ""):
                continue
            no_fill = str(sec_cells.get("NoFill") or "0") not in ("0", "")
            no_line = str(sec_cells.get("NoLine") or "0") not in ("0", "")
            cur = None
            for row in sec["rows"]:
                kind = str(row.get("row") or "")
                rc = row["cells"]

                def val(name, default=0.0):
                    v = rc.get(name)
                    try:
                        return float(v) if v not in (None, "") else default
                    except (TypeError, ValueError):
                        return default

                rel = kind.startswith("Rel")
                base = kind[3:] if rel else kind
                if base in ("MoveTo", "LineTo", "PolylineTo", "ArcTo", "NURBSTo", "SplineKnot"):
                    x, y = val("X"), val("Y")
                    if rel:
                        x, y = x * w, y * h
                    pt = to_page(x, y)
                    if base == "MoveTo" or cur is None:
                        cur = [pt]
                        paths.append({"pts": cur, "closed": False, "no_fill": no_fill, "no_line": no_line})
                    else:
                        cur.append(pt)
                elif base == "Ellipse":
                    cx, cy, rx, ry = val("X"), val("Y"), val("A"), val("B")
                    if rel:
                        cx, cy, rx, ry = cx * w, cy * h, rx * w, ry * h
                    px, py = to_page(cx, cy)
                    paths.append({"ellipse": (px, py, abs(rx), abs(ry)), "closed": True,
                                  "no_fill": no_fill, "no_line": no_line})
                    cur = None
        for p in paths:
            pts = p.get("pts")
            if pts and len(pts) > 2:
                (x0, y0), (x1, y1) = pts[0], pts[-1]
                p["closed"] = abs(x0 - x1) < 1e-6 and abs(y0 - y1) < 1e-6
        spread = {(round(pt[0], 3), round(pt[1], 3)) for p in paths for pt in p.get("pts") or []}
        master_id = sh.get("master") or cells.get("Master")
        need_master = len(spread) < 3
        if master_id and not need_master:
            # A master instance can carry its own (thin) geometry: only fall back
            # to the master when the local outline has fewer points than it does.
            found_master = self._master_geometry(master_id)
            if found_master:
                master_points = sum(len(path.get("pts") or []) for path in found_master[0])
                if len(spread) < master_points:
                    need_master = True
        if need_master and master_id:
            # Two cases land here: our own generator can leave a broken local
            # Geometry (X rows only), and a drawing authored in Visio gives the
            # instance no Geometry at all — only a Master id.  Either way the
            # outline lives in the master part, scaled into the instance box.
            found = self._master_geometry(master_id)
            if found:
                subpaths, mw, mh = found
                iw = w or mw
                ih = h or mh
                sx = iw / mw
                sy = ih / mh
                scaled = []
                for path in subpaths:
                    if "ellipse" in path:
                        cx0, cy0, rx, ry = path["ellipse"]
                        scaled.append({
                            "ellipse": (ox + (mw - cx0 if fx else cx0) * sx,
                                        oy + (mh - cy0 if fy else cy0) * sy,
                                        rx * sx, ry * sy),
                            "closed": True,
                            "no_fill": path["no_fill"], "no_line": path["no_line"],
                        })
                        continue
                    pts = [(ox + (mw - px if fx else px) * sx,
                            oy + (mh - py if fy else py) * sy) for px, py in path["pts"]]
                    scaled.append({
                        "pts": pts, "closed": path["closed"],
                        "no_fill": path["no_fill"], "no_line": path["no_line"],
                    })
                return scaled
        return paths

    def geometry_points(self, shape_id, page: int = 1):
        """Absolute polyline of a shape's first Geometry section (inches, y up)."""
        try:
            sh = self.shape(shape_id, page)
        except VsdxError:
            return []
        cells = sh["cells"]
        try:
            ox = float(cells["PinX"]) - float(cells.get("LocPinX") or 0.0)
            oy = float(cells["PinY"]) - float(cells.get("LocPinY") or 0.0)
        except (KeyError, ValueError):
            return []
        secs = sh["sections"].get("Geometry") or []
        if not secs:
            return []
        rows = secs[0]["rows"]
        pts = []
        if rows and str(rows[0].get("row") or "").lower().find("moveto") < 0:
            pts.append((ox, oy))          # connectors start at the origin when no MoveTo row is written
        for row in rows:
            c = row["cells"]
            xv, yv = c.get("X"), c.get("Y")
            if xv is None and yv is None:
                continue
            try:
                px = float(xv) if xv is not None else (pts[-1][0] - ox if pts else 0.0)
                py = float(yv) if yv is not None else (pts[-1][1] - oy if pts else 0.0)
            except ValueError:
                continue
            pts.append((ox + px, oy + py))
        return pts

    def label_point(self, shape_id, page: int = 1):
        try:
            sh = self.shape(shape_id, page)
        except VsdxError:
            return None
        cells = sh["cells"]
        secs = sh["sections"].get("Control") or []
        if not secs or not secs[0]["rows"]:
            return None
        row = secs[0]["rows"][0]["cells"]
        try:
            ox = float(cells["PinX"]) - float(cells.get("LocPinX") or 0.0)
            oy = float(cells["PinY"]) - float(cells.get("LocPinY") or 0.0)
            return (ox + float(row["X"]), oy + float(row["Y"]))
        except (KeyError, ValueError):
            return None

    # ------------------------------------------------------------------ render
    def view_box(self, page: int = 1) -> dict:
        """Page rect plus every drawable shape, so nothing spills out of frame.

        Drawings generated by scripts often run past the page edge (a 17in flow on
        an 11.7in page). Visio keeps the whole drawing visible and marks the page
        area; clipping to the page makes those drawings look squeezed.
        """
        meta = self.pages[page - 1]
        page_w, page_h = meta["width"], meta["height"]
        xs, ys = [0.0], [0.0]
        xe, ye = [page_w], [page_h]
        for s in self.shapes(page):
            # Connectors can stretch far outside the page (they span their endpoints),
            # so letting them into the view box shrinks the whole drawing.
            if s.get("type") == "Guide" or s.get("depth") != 0 or s.get("connector"):
                continue
            bb = s["bbox"]
            if bb["w"] <= 0 or bb["h"] <= 0:
                continue
            xs.append(bb["x"])
            xe.append(bb["x"] + bb["w"])
            ys.append(page_h - bb["y"] - bb["h"])
            ye.append(page_h - bb["y"])
        pad = 0.25
        vx = min(xs) - pad
        vy = min(ys) - pad
        return {
            "x": round(vx, 4),
            "y": round(vy, 4),
            "w": round(max(xe) + pad - vx, 4),
            "h": round(max(ye) + pad - vy, 4),
            "page": {"w": page_w, "h": page_h},
        }

    def text_runs(self, shape_id, page: int = 1):
        """Per-line text with the colour of its first character run.

        Shape text is stored as one string plus <cp IX="n"/> run markers; each run
        points at a Character row that carries its own colour (Visio draws those
        colour changes, a single-colour <text> does not).
        """
        try:
            sh = self.shape(shape_id, page)
        except VsdxError:
            return None
        part, root = self._page_root(page)
        el = None
        for candidate, _part, _depth in self._iter_shapes(root.find(_v("Shapes"))):
            if candidate.get("ID") == str(shape_id):
                el = candidate
                break
        if el is None:
            return None
        text_el = el.find(_v("Text"))
        if text_el is None:
            return None
        chars = []          # (char, run index)
        index = 0
        if text_el.text:
            for ch in text_el.text:
                chars.append((ch, index))
        for child in text_el:
            if child.tag == _v("cp"):
                try:
                    index = int(child.get("IX") or 0)
                except ValueError:
                    index = 0
            if child.tail:
                for ch in child.tail:
                    chars.append((ch, index))
        if not chars:
            return None
        colors = {}
        for sec in sh["sections"].get("Character") or []:
            for row in sec.get("rows") or []:
                cells = row["cells"]
                color = cells.get("Color")
                if color:
                    colors[str(row.get("row"))] = color
        out = []
        for line in "".join(ch for ch, _ in chars).split("\n"):
            out.append(line)
        # walk again to attach the run index of each line's first character
        lines = []
        current = []
        current_index = None
        for ch, idx in chars:
            if ch == "\n":
                lines.append((current_index, "".join(current)))
                current = []
                current_index = None
                continue
            if current_index is None:
                current_index = idx
            current.append(ch)
        lines.append((current_index, "".join(current)))
        return [(txt, colors.get(str(ix))) for ix, txt in lines]
