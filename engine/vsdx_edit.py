"""Shape creation, mutation, text, cell, line and deletion methods for Vsdx."""
from __future__ import annotations

import xml.etree.ElementTree as ET

try:
    import kinds
except ImportError:  # pragma: no cover
    kinds = None

from vsdx_xml import VsdxError, _cell, _cellv, _set_shape_text, _v


class VsdxEditMixin:
    """Editing operations mixed into Vsdx."""

    def set_text(self, shape_id, text: str, page: int = 1):
        part, root = self._page_root(page)
        for sh, _p, _d in self._iter_shapes(root.find(_v("Shapes"))):
            if sh.get("ID") == str(shape_id):
                run_count = 0
                for sec in sh.findall(_v("Section")):
                    if sec.get("N") == "Character":
                        run_count = len(sec.findall(_v("Row")))
                _set_shape_text(sh, text, run_count)
                self._write_page(part, root)
                return True
        raise VsdxError("shape %s not found on page %d" % (shape_id, page))

    def set_cell(self, shape_id, cell: str, value, page: int = 1):
        return self.set_cells(shape_id, {cell: value}, page)

    def add_port(self, shape_id, x: float = 0.5, y: float = 0.5, page: int = 1) -> dict:
        """Add a connection point to a shape — the junction you glue extra lines to.

        x/y are fractions of the shape box (0.5, 0.5 = the middle of a line), which
        is friendlier than Visio's absolute local inches.
        """
        part, root = self._page_root(page)
        target = None
        for sh, _parent, _depth in self._iter_shapes(root.find(_v("Shapes"))):
            if str(sh.get("ID")) == str(shape_id):
                target = sh
                break
        if target is None:
            raise VsdxError("shape %s not found on page %d" % (shape_id, page))
        try:
            w = float(_cellv(target, "Width") or 0)
            h = float(_cellv(target, "Height") or 0)
        except ValueError:
            w = h = 0.0
        section = None
        for sec in target.findall(_v("Section")):
            if sec.get("N") == "Connection":
                section = sec
                break
        if section is None:
            section = ET.SubElement(target, _v("Section"), {"N": "Connection"})
        row = ET.SubElement(section, _v("Row"), {"T": str(len(section.findall(_v("Row")))), "IX": "0"})
        for name, value in (("X", round(float(x) * w, 6)), ("Y", round(float(y) * h, 6)),
                            ("DirX", 0), ("DirY", 0), ("Type", 0)):
            cell = ET.SubElement(row, _v("Cell"), {"N": name, "V": str(value)})
        self._write_page(part, root)
        return {"x": round(float(x) * w, 4), "y": round(float(y) * h, 4)}

    def set_bullet(self, shape_id, on: bool = True, char: str = "\u2022", page: int = 1) -> bool:
        """Turn the first paragraph's bullet on/off (Paragraph section, row 0)."""
        part, root = self._page_root(page)
        target = None
        for sh, _parent, _depth in self._iter_shapes(root.find(_v("Shapes"))):
            if str(sh.get("ID")) == str(shape_id):
                target = sh
                break
        if target is None:
            raise VsdxError("shape %s not found on page %d" % (shape_id, page))
        section = None
        for sec in target.findall(_v("Section")):
            if sec.get("N") == "Paragraph":
                section = sec
                break
        if section is None:
            section = ET.SubElement(target, _v("Section"), {"N": "Paragraph", "IX": "0"})
        row = None
        for candidate in section.findall(_v("Row")):
            if str(candidate.get("T")) == "0":
                row = candidate
                break
        if row is None:
            row = ET.SubElement(section, _v("Row"), {"T": "0", "IX": "0"})

        def put(row, name, value):
            for cell in row.findall(_v("Cell")):
                if cell.get("N") == name:
                    cell.set("V", value)
                    cell.attrib.pop("F", None)
                    return
            ET.SubElement(row, _v("Cell"), {"N": name, "V": value})

        put(row, "Bullet", "1" if on else "0")
        if on:
            put(row, "BulletStr", char)
        self._write_page(part, root)
        return True

    def set_cells(self, shape_id, cells, page: int = 1, formulas=None,
                  replace_formula: bool = False):
        """Set ShapeSheet cells, and never drop a formula by accident.

        A literal written over a formula used to erase the F attribute, which
        quietly breaks theme inheritance and geometry constraints. A cell that
        carries a formula is now refused unless the caller passes
        replace_formula=True; a formula can be written or kept through formulas.
        """
        formulas = formulas or {}
        part, root = self._page_root(page)
        for sh, _p, _d in self._iter_shapes(root.find(_v("Shapes"))):
            if sh.get("ID") != str(shape_id):
                continue
            for name, value in cells.items():
                c = _cell(sh, name)
                if c is not None and c.get("F") is not None and name not in formulas:
                    if not replace_formula:
                        raise VsdxError(
                            "cell %s already has a formula (%s); pass force=true to replace it, "
                            "or set the formula itself with formula={%s: =...}"
                            % (name, c.get("F"), name))
                if c is None:
                    c = ET.SubElement(sh, _v("Cell"))
                    c.set("N", name)
                c.set("V", str(value))
                c.attrib.pop("F", None)
            for name, formula in formulas.items():
                c = _cell(sh, name)
                if c is None:
                    c = ET.SubElement(sh, _v("Cell"))
                    c.set("N", name)
                c.set("F", str(formula))
                c.attrib.pop("V", None)
            self._write_page(part, root)
            return True
        raise VsdxError("shape %s not found on page %d" % (shape_id, page))

    def move_shape(self, shape_id, x=None, y=None, w=None, h=None, angle=None,
                   page: int = 1):
        """Move / resize / rotate by bounding box (inches, origin bottom-left).

        `angle` is in degrees, counter-clockwise like Visio.
        """
        det = self.shape(shape_id, page)
        cells = det["cells"]
        meta = next((sh for sh in self.shapes(page) if sh["id"] == str(shape_id)), None)
        if meta and (meta.get("connector") or meta.get("line")):
            # A 1-D shape has no meaningful Width/Height: translating it rewrites the
            # drawn polyline and endpoints instead, which is what Visio does when you
            # drag a connector as a whole.
            bbox = meta["bbox"]
            dx = (float(x) - bbox["x"]) if x is not None else 0.0
            dy = (float(y) - bbox["y"]) if y is not None else 0.0
            drawn = list(self.drawn_points(shape_id, page))
            is_straight = str(cells.get("ShapeRouteStyle") or "") == "16"
            if len(drawn) >= 2:
                shifted = [(px + dx, py + dy) for px, py in drawn]
                begin_x, begin_y = shifted[0]
                end_x, end_y = shifted[-1]
            else:
                shifted = []
                try:
                    begin_x = float(cells["BeginX"]) + dx
                    begin_y = float(cells["BeginY"]) + dy
                    end_x = float(cells["EndX"]) + dx
                    end_y = float(cells["EndY"]) + dy
                except (KeyError, TypeError, ValueError):
                    raise VsdxError("connector %s has no endpoints" % shape_id)
            # Dragging the line itself means "put it here": keeping the glue would
            # make the router snap it back and the line would jump across the page.
            part, root = self._page_root(page)
            conns = root.find(_v("Connects"))
            dropped = False
            if conns is not None:
                for row in list(conns.findall(_v("Connect"))):
                    if str(row.get("FromSheet")) == str(shape_id):
                        conns.remove(row)
                        dropped = True
            if dropped:
                self._write_page(part, root)
            w = abs(end_x - begin_x)
            h = abs(end_y - begin_y)
            res = self.set_cells(shape_id, {
                "BeginX": round(begin_x, 6), "BeginY": round(begin_y, 6),
                "EndX": round(end_x, 6), "EndY": round(end_y, 6),
                "PinX": round((begin_x + end_x) / 2.0, 6),
                "PinY": round((begin_y + end_y) / 2.0, 6),
                "Width": round(w, 6), "Height": round(h, 6),
                "LocPinX": round(w / 2.0, 6), "LocPinY": round(h / 2.0, 6),
            }, page, replace_formula=True)
            if not is_straight and len(shifted) >= 2 and (
                    abs(shifted[0][0] - shifted[-1][0]) >= 1e-4
                    or abs(shifted[0][1] - shifted[-1][1]) >= 1e-4):
                self.set_route(shape_id, shifted, page)
            return res
        try:
            cur_w = float(cells.get("Width") or 0.0)
            cur_h = float(cells.get("Height") or 0.0)
            cur_x = float(cells.get("PinX") or 0.0) - float(cells.get("LocPinX") or cur_w / 2.0)
            cur_y = float(cells.get("PinY") or 0.0) - float(cells.get("LocPinY") or cur_h / 2.0)
        except (TypeError, ValueError):
            raise VsdxError("shape %s has no numeric geometry" % shape_id)
        nw = float(w) if w is not None else cur_w
        nh = float(h) if h is not None else cur_h
        nx = float(x) if x is not None else cur_x
        ny = float(y) if y is not None else cur_y
        if nw <= 0 or nh <= 0:
            raise VsdxError("width and height must be positive")
        update = {
            "Width": round(nw, 6),
            "Height": round(nh, 6),
            "LocPinX": round(nw / 2.0, 6),
            "LocPinY": round(nh / 2.0, 6),
            "PinX": round(nx + nw / 2.0, 6),
            "PinY": round(ny + nh / 2.0, 6),
        }
        if angle is not None:
            update["Angle"] = round(float(angle) % 360.0, 6)
        return self.set_cells(shape_id, update, page)

    def move_label(self, shape_id, dx=0.0, dy=0.0, page: int = 1):
        """Move a text block without moving the shape or its endpoints."""
        det = self.shape(shape_id, page)
        c = det["cells"]
        try:
            cur_x = float(c["TxtPinX"]) if c.get("TxtPinX") is not None else float(c.get("LocPinX") or 0)
            cur_y = float(c["TxtPinY"]) if c.get("TxtPinY") is not None else float(c.get("LocPinY") or 0)
        except (TypeError, ValueError):
            raise VsdxError("shape %s has no text block" % shape_id)
        # Dragging the label IS the explicit intent: TxtPin* usually inherit (Inh)
        # from the master, and the formula guard must not refuse the drag.
        return self.set_cells(shape_id, {
            "TxtPinX": round(cur_x + float(dx), 6),
            "TxtPinY": round(cur_y + float(dy), 6),
        }, page, replace_formula=True)

    def set_prop(self, shape_id, name: str, value, page: int = 1):
        part, root = self._page_root(page)
        for sh, _p, _d in self._iter_shapes(root.find(_v("Shapes"))):
            if sh.get("ID") == str(shape_id):
                sec = None
                for s in sh.findall(_v("Section")):
                    if s.get("N") == "Property":
                        sec = s
                        break
                if sec is None:
                    sec = ET.SubElement(sh, _v("Section"))
                    sec.set("N", "Property")
                row = None
                for r in sec.findall(_v("Row")):
                    if r.get("N") == name or r.get("N") == "Prop." + name:
                        row = r
                        break
                if row is None:
                    row = ET.SubElement(sec, _v("Row"))
                    row.set("N", "Prop." + name if not name.startswith("Prop.") else name)
                c = _cell(row, "Value")
                if c is None:
                    c = ET.SubElement(row, _v("Cell"))
                    c.set("N", "Value")
                c.set("V", str(value))
                self._write_page(part, root)
                return True
        raise VsdxError("shape %s not found on page %d" % (shape_id, page))

    def _new_id(self, root) -> str:
        top = 0
        for sh, _p, _d in self._iter_shapes(root.find(_v("Shapes"))):
            try:
                top = max(top, int(sh.get("ID")))
            except (TypeError, ValueError):
                pass
        return str(top + 1)

    @staticmethod
    def _freeform_rows(geometry, w, h):
        """Normalise a model-supplied vertex list into Geometry row dicts.

        Accepts [(x, y), ...] (fractions 0..1 of w/h) or
        [(row_type, x, y), ...].  Absolute values >1 are treated as inches.
        """
        out = []
        for i, item in enumerate(geometry or []):
            if isinstance(item, dict):
                rt, x, y = item.get('T') or item.get('type') or ('RelMoveTo' if i == 0 else 'RelLineTo'), item.get('X', item.get('x', 0)), item.get('Y', item.get('y', 0))
            elif len(item) == 3:
                rt, x, y = item
            else:
                rt, x, y = ('RelMoveTo' if i == 0 else 'RelLineTo'), item[0], item[1]
            x, y = float(x), float(y)
            if abs(x) > 1.5 or abs(y) > 1.5:   # absolute inches
                x, y = x / max(w, 1e-6), y / max(h, 1e-6)
            out.append((rt, {"X": x, "Y": y}))
        return out

    @staticmethod
    def _write_character(sh, text, color=None, size=None, bold=None):
        """Give a shape explicit text colour/size/weight (Character section).

        Mirrors real .vsdx files: one row per line with <cp IX> markers, so a
        two-line label can be white-bold on the first line and light grey on the
        second - the pattern used by professional swimlane drawings.
        """
        lines = str(text or "").split("\n")
        for sec in sh.findall(_v("Section")):
            if sec.get("N") == "Character":
                sh.remove(sec)
        t = sh.find(_v("Text"))
        if t is not None:
            for child in list(t):
                t.remove(child)
            t.text = None
            for i, ln in enumerate(lines):
                cp = ET.SubElement(t, _v("cp"))
                cp.set("IX", str(i))
                cp.tail = ("\n" if i else "") + ln
        sec = ET.SubElement(sh, _v("Section"))
        sec.set("N", "Character"); sec.set("IX", "0")
        for i in range(len(lines)):
            row = ET.SubElement(sec, _v("Row")); row.set("IX", str(i))
            clr = color or "#1A1A1A"
            if i > 0 and color and color.upper() in ("#FFFFFF", "#FEFFFF"):
                clr = "#E6EDF7"
            sz = (float(size) if size else 11.0) / 72.0
            if i > 0:
                sz *= 0.82
            for nm, val in (("Color", clr), ("Size", round(sz, 6)),
                            ("Style", 1 if (bold is not False and i == 0) else 0),
                            ("Font", "Microsoft YaHei"), ("AsianFont", "Microsoft YaHei"),
                            ("LangID", "zh-CN")):
                c = ET.SubElement(row, _v("Cell"))
                c.set("N", nm); c.set("V", str(val))
    def add_shape(self, page: int = 1, x: float = 1.0, y: float = 1.0,
                  w: float = 1.5, h: float = 0.75, text: str = "",
                  kind: str = "rect", fill: str = None, line: str = None,
                  geometry=None, font_color: str = None, font_size: float = None,
                  bold: bool = None, line_pattern: int = None,
                  line_width: float = None, angle: float = None, text_bg=None):
        """Add a shape, optionally with an explicit freeform silhouette.

        `geometry` is the escape hatch: [(row_type, x, y), ...] in 0..1 fractions
        of w/h.  It overrides the built-in kind, so a model can compose any
        outline (arrow heads, decision gates, lane decorations) with line stacks,
        exactly the way the early drawings were produced.
        """
        part, root = self._page_root(page)
        shapes_el = root.find(_v("Shapes"))
        if shapes_el is None:
            shapes_el = ET.SubElement(root, _v("Shapes"))
        sid = self._new_id(root)
        sh = ET.SubElement(shapes_el, _v("Shape"))
        sh.set("ID", sid)
        sh.set("NameU", "Sheet.%s" % sid)
        sh.set("Type", "Shape")
        sh.set("LineStyle", "0")
        sh.set("FillStyle", "0")
        sh.set("TextStyle", "0")
        cells = {
            "PinX": x + w / 2.0,
            "PinY": y + h / 2.0,
            "Width": w,
            "Height": h,
            "LocPinX": w / 2.0,
            "LocPinY": h / 2.0,
            "Angle": 0,
            "FlipX": 0,
            "FlipY": 0,
            "LineWeight": 0.01041666666666667,
            "LineColor": line or "#404040",
            "FillForegnd": fill or "#FFFFFF",
            "FillBkgnd": fill or "#FFFFFF",
            "FillPattern": 0 if kind == "text" else 1,
            "LinePattern": 0 if kind == "text" else 1,
            "Rounding": 0,
            "ShdwPattern": 0,
        }
        if line_width is not None:
            cells["LineWeight"] = float(line_width)
        if line_pattern is not None:
            cells["LinePattern"] = int(line_pattern)
        if angle is not None:
            cells["Angle"] = float(angle)
        if text_bg is not None:
            cells["TextBkgnd"] = 1 if text_bg else 0
        for k, v in cells.items():
            c = ET.SubElement(sh, _v("Cell"))
            c.set("N", k)
            c.set("V", str(v))
        if kind == "text":
            sec = None
            rows = []
        else:
            rows = self._freeform_rows(geometry, w, h) if geometry else (kinds.rows_for(kind, w, h) if kinds else [
                ("RelMoveTo", {"X": 0, "Y": 0}), ("RelLineTo", {"X": 1, "Y": 0}),
                ("RelLineTo", {"X": 1, "Y": 1}), ("RelLineTo", {"X": 0, "Y": 1}),
                ("RelLineTo", {"X": 0, "Y": 0}),
            ])
            sec = ET.SubElement(sh, _v("Section"))
            sec.set("N", "Geometry")
            sec.set("IX", "0")
            if kinds and kind in kinds.ROUNDING:
                for c in sh.findall(_v("Cell")):
                    if c.get("N") == "Rounding":
                        c.set("V", str(min(w, h) * kinds.ROUNDING[kind]))
        for i, (t, cs) in enumerate(rows, start=1):
            if sec is None:
                break
            row = ET.SubElement(sec, _v("Row"))
            row.set("T", t)
            row.set("IX", str(i))
            for k, v in cs.items():
                c = ET.SubElement(row, _v("Cell"))
                c.set("N", k)
                c.set("V", str(v))
        if text:
            _set_shape_text(sh, text)
        if font_color or font_size or bold is not None:
            self._write_character(sh, text or "", font_color, font_size, bold)
        self._write_page(part, root)
        return sid

    def add_line(self, page: int = 1, x1: float = 1.0, y1: float = 1.0,
                 x2: float = 3.0, y2: float = 1.0, arrow: bool = False,
                 color: str = "#404040"):
        """Draw a plain 1-D line.

        A line is not a shape: it has two end points and no box to fill, so it is
        stored the way Visio stores a 1-D shape (Begin/End cells driving the
        geometry) instead of a rectangle with a diagonal drawn inside it.  Placing
        one used to produce a 2x1.2 box that could be filled, resized and aligned
        like any other shape.
        """
        part, root = self._page_root(page)
        shapes_el = root.find(_v("Shapes"))
        if shapes_el is None:
            shapes_el = ET.SubElement(root, _v("Shapes"))
        sid = self._new_id(root)
        sh = ET.SubElement(shapes_el, _v("Shape"))
        sh.set("ID", sid)
        # The Line. prefix is what tells shapes() this is a 1-D line, not a
        # connector: both carry Begin/End cells.
        sh.set("NameU", "Line.%s" % sid)
        sh.set("Type", "Shape")
        sh.set("LineStyle", "0")
        sh.set("FillStyle", "0")
        sh.set("TextStyle", "0")
        w = abs(x2 - x1)
        h = abs(y2 - y1)
        cells = {
            "PinX": (x1 + x2) / 2.0,
            "PinY": (y1 + y2) / 2.0,
            # Visio requires a non-zero box; the line itself ignores it
            "Width": w if w > 1e-4 else 1e-4,
            "Height": h if h > 1e-4 else 1e-4,
            "LocPinX": (w if w > 1e-4 else 1e-4) / 2.0,
            "LocPinY": (h if h > 1e-4 else 1e-4) / 2.0,
            "Angle": 0,
            "BeginX": x1, "BeginY": y1, "EndX": x2, "EndY": y2,
            "LineWeight": 0.01041666666666667,
            "LineColor": color,
            "LinePattern": 1,
            "FillPattern": 0,
            "EndArrow": 4 if arrow else 0,
            "BeginArrow": 0,
        }
        for k, v in cells.items():
            c = ET.SubElement(sh, _v("Cell"))
            c.set("N", k)
            c.set("V", str(v))
        self._write_page(part, root)
        return sid

    def set_line(self, shape_id, x1: float, y1: float, x2: float, y2: float,
                 page: int = 1):
        """Move one end (or both) of a 1-D line."""
        det = self.shape(shape_id, page)
        cells = det["cells"]
        tip = "Line." in str(det.get("name") or "")
        if not tip and not any(k in cells for k in ("BeginX", "EndX")):
            raise VsdxError("shape %s is not a line" % shape_id)
        w = max(abs(x2 - x1), 1e-4)
        h = max(abs(y2 - y1), 1e-4)
        try:
            old_begin = (float(cells.get("BeginX") or 0), float(cells.get("BeginY") or 0))
            old_end = (float(cells.get("EndX") or 0), float(cells.get("EndY") or 0))
        except (TypeError, ValueError):
            old_begin = old_end = (None, None)
        moved_begin = old_begin[0] is None or abs(old_begin[0] - x1) > 1e-6 or abs(old_begin[1] - y1) > 1e-6
        moved_end = old_end[0] is None or abs(old_end[0] - x2) > 1e-6 or abs(old_end[1] - y2) > 1e-6

        part, root = self._page_root(page)
        target = None
        for sh, _parent, _depth in self._iter_shapes(root.find(_v("Shapes"))):
            if str(sh.get("ID")) == str(shape_id):
                target = sh
                break
        if target is None:
            raise VsdxError("shape %s not found on page %d" % (shape_id, page))

        # 1) A hand-moved end is no longer glued: dropping the end somewhere else
        #    while its old Connect row survives is what made the line snap back and
        #    "deform" into a stretched zig-zag.
        for section in list(root.findall(_v("Connects"))):
            for row in list(section.findall(_v("Connect"))):
                if str(row.get("FromSheet")) != str(shape_id):
                    continue
                cell = str(row.get("FromCell") or "")
                if (cell.startswith("Begin") and moved_begin) or (cell.startswith("End") and moved_end):
                    section.remove(row)

        # 2) A routed connector keeps a multi-row polyline; stretched into the new
        #    box it looks broken.  Dropping it makes the renderer draw Begin -> End.
        for section in list(target.findall(_v("Section"))):
            if section.get("N") == "Geometry" and len(section.findall(_v("Row"))) > 2:
                target.remove(section)
        self._write_page(part, root)

        self.set_cells(shape_id, {
            "BeginX": round(float(x1), 6), "BeginY": round(float(y1), 6),
            "EndX": round(float(x2), 6), "EndY": round(float(y2), 6),
            "PinX": round((x1 + x2) / 2.0, 6), "PinY": round((y1 + y2) / 2.0, 6),
            "Width": round(w, 6), "Height": round(h, 6),
            "LocPinX": round(w / 2.0, 6), "LocPinY": round(h / 2.0, 6),
        }, page)
        return {"ok": True, "shape_id": str(shape_id)}

    def add_master_shape(self, master_id, page: int = 1, x: float = None, y: float = None,
                         w: float = 1.5, h: float = 0.75, text: str = "", rows=None):
        """Place an instance of a master (stencil shape); geometry comes from the master."""
        part, root = self._page_root(page)
        shapes_el = root.find(_v("Shapes"))
        if shapes_el is None:
            shapes_el = ET.SubElement(root, _v("Shapes"))
        sid = self._new_id(root)
        if x is None:
            x = 1.0
        if y is None:
            y = 1.0
        sh = ET.SubElement(shapes_el, _v("Shape"))
        sh.set("ID", sid)
        sh.set("NameU", "Sheet.%s" % sid)
        sh.set("Type", "Shape")
        sh.set("Master", str(master_id))
        cells = {
            "PinX": x + w / 2.0, "PinY": y + h / 2.0,
            "Width": w, "Height": h,
            "LocPinX": w / 2.0, "LocPinY": h / 2.0,
            "Angle": 0, "FlipX": 0, "FlipY": 0,
        }
        for k, v in cells.items():
            c = ET.SubElement(sh, _v("Cell"))
            c.set("N", k)
            c.set("V", str(v))
        if rows:
            sec = ET.SubElement(sh, _v("Section"))
            sec.set("N", "Geometry")
            sec.set("IX", "0")
            for i, (kind_row, pts) in enumerate(rows, start=1):
                row = ET.SubElement(sec, _v("Row"))
                row.set("T", kind_row)
                row.set("IX", str(i))
                for axis, value in pts:
                    c = ET.SubElement(row, _v("Cell"))
                    c.set("N", axis)
                    c.set("V", str(value))
        if text:
            _set_shape_text(sh, text)
        self._write_page(part, root)
        return sid

    def send_to_back(self, shape_id, page: int = 1):
        """Move a shape to the bottom of the z-order (first child of Shapes).

        A lane band has to be created after the nodes it contains, so it lands on
        top of them; this puts it behind without re-creating anything.
        """
        part, root = self._page_root(page)
        target = str(shape_id)
        for container in root.iter(_v("Shapes")):
            for sh in list(container.findall(_v("Shape"))):
                if sh.get("ID") == target:
                    container.remove(sh)
                    container.insert(0, sh)
                    self._write_page(part, root)
                    return True
        raise VsdxError("shape %s not found on page %d" % (shape_id, page))


    def delete_shape(self, shape_id, page: int = 1):
        """Delete a shape and every connector that dangles off it.

        Visio keeps a connector alive when one of its endpoints disappears; here the
        connector is removed with the shape so the drawing never shows orphan lines.
        """
        part, root = self._page_root(page)
        target = str(shape_id)
        present = set()
        for container in root.iter(_v("Shapes")):
            for sh in container.findall(_v("Shape")):
                present.add(sh.get("ID"))
        if target not in present:
            raise VsdxError("shape %s not found on page %d" % (shape_id, page))
        doomed = {target}
        conns = root.find(_v("Connects"))
        if conns is not None:
            grew = True
            while grew:
                grew = False
                for c in conns.findall(_v("Connect")):
                    sheet = c.get("FromSheet")
                    if c.get("ToSheet") in doomed and sheet and sheet not in doomed:
                        doomed.add(sheet)
                        grew = True
            for c in list(conns.findall(_v("Connect"))):
                if c.get("FromSheet") in doomed or c.get("ToSheet") in doomed:
                    conns.remove(c)
        for container in root.iter(_v("Shapes")):
            for sh in list(container.findall(_v("Shape"))):
                if sh.get("ID") in doomed:
                    container.remove(sh)
        self._write_page(part, root)
        return True
