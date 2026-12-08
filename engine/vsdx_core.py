"""vsdx_core - dependency-free reader / editor / preview renderer for Visio .vsdx.

Only the Python standard library is used. A .vsdx is an OPC (zip) package; this module
keeps every part in memory, edits only the parts it needs to, and writes a new package.
"""
from __future__ import annotations

import copy
import os
import base64
import math
import time
import re
import shutil
import zipfile
import xml.etree.ElementTree as ET

try:
    import kinds
except ImportError:  # pragma: no cover
    kinds = None
from datetime import datetime, timezone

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


def _prune_backups_for(path: str, keep: int = 20) -> None:
    """Keep only the newest `keep` <path>.bak-<stamp> files beside `path`."""
    try:
        folder = os.path.dirname(path)
        base = os.path.basename(path) + ".bak-"
        names = sorted((n for n in os.listdir(folder) if n.startswith(base)), reverse=True)
        for name in names[max(1, int(keep)):]:
            os.remove(os.path.join(folder, name))
    except OSError:
        pass


def backup_file(path: str, keep: int = 20) -> str:
    """Copy `path` to `<path>.bak-<stamp>` (pruning old copies) and return the copy.

    Shared by save() and by create-overwrite, so replacing a drawing always
    leaves a way back.
    """
    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y%m%d-%H%M%S") + "-%03d" % (now.microsecond // 1000)
    target = "%s.bak-%s" % (path, stamp)
    shutil.copy2(path, target)
    try:
        # copy2 honours the source mode: a read-only drawing would otherwise leave
        # backups that pruning (and the user) can never delete.
        os.chmod(target, os.stat(target).st_mode | 0o200)
    except OSError:
        pass
    _prune_backups_for(path, keep)
    return target


#: Every part is loaded into memory so edits are cheap, which means a crafted or
#: enormous .vsdx could otherwise eat the Host's memory before we notice.
MAX_PART_BYTES = 64 * 1024 * 1024
MAX_TOTAL_BYTES = 256 * 1024 * 1024
MAX_PARTS = 5000


class Vsdx:
    """Open, inspect, edit and render a .vsdx file."""

    def __init__(self, path: str):
        self.path = os.path.abspath(path)
        if not os.path.exists(self.path):
            raise VsdxError("file not found: %s" % self.path)
        try:
            with zipfile.ZipFile(self.path, "r") as z:
                infos = z.infolist()
                if len(infos) > MAX_PARTS:
                    raise VsdxError("not a drawing: %d parts (max %d)" % (len(infos), MAX_PARTS))
                declared = sum(info.file_size for info in infos)
                if declared > MAX_TOTAL_BYTES or any(i.file_size > MAX_PART_BYTES for i in infos):
                    raise VsdxError(
                        "drawing is too large to open safely (%d MB unpacked, limit %d MB)"
                        % (declared // (1024 * 1024), MAX_TOTAL_BYTES // (1024 * 1024)))
                parts = {}
                total = 0
                for info in infos:
                    data = z.read(info.filename)      # the header can lie: measure it
                    total += len(data)
                    if len(data) > MAX_PART_BYTES or total > MAX_TOTAL_BYTES:
                        raise VsdxError(
                            "drawing is too large to open safely (%d MB unpacked, limit %d MB)"
                            % (total // (1024 * 1024), MAX_TOTAL_BYTES // (1024 * 1024)))
                    parts[info.filename] = data
        except zipfile.BadZipFile as exc:
            raise VsdxError("not a .vsdx package: %s" % exc)
        self.parts = parts
        self.order = [i.filename for i in infos]
        self._dirty = set()
        self._pages = None
        self._serial = 0
        self._smap = None
        self._xmlcache = {}

    # ---------------------------------------------------------------- package
    def _xml(self, part: str):
        cached = self._xmlcache.get(part)
        if cached is not None:
            return cached
        data = self.parts.get(part)
        if data is None:
            raise VsdxError("missing part: %s" % part)
        root = ET.fromstring(data)
        self._xmlcache[part] = root
        return root

    def _rels(self, part: str):
        base = os.path.dirname(part)
        rels_part = "%s/_rels/%s.rels" % (base, os.path.basename(part))
        if rels_part not in self.parts:
            return {}
        root = self._xml(rels_part)
        out = {}
        for rel in root:
            out[rel.get("Id")] = rel.get("Target")
        return out

    # ------------------------------------------------------------------ pages
    @property
    def pages(self):
        if self._pages is not None:
            return self._pages
        root = self._xml("visio/pages/pages.xml")
        rels = self._rels("visio/pages/pages.xml")
        pages = []
        for p in root.findall(_v("Page")):
            rel = p.find(_v("Rel"))
            target = rels.get(rel.get("{%s}id" % NS_R)) if rel is not None else None
            part = "visio/pages/" + os.path.basename(target) if target else None
            sheet = p.find(_v("PageSheet"))
            w = _f(sheet, "PageWidth", 8.5) if sheet is not None else 8.5
            h = _f(sheet, "PageHeight", 11.0) if sheet is not None else 11.0
            w = _to_inches(w, _u(sheet, "PageWidth"))
            h = _to_inches(h, _u(sheet, "PageHeight"))
            pages.append({
                "index": len(pages) + 1,
                "id": p.get("ID"),
                "name": p.get("NameU") or p.get("Name") or ("Page-%d" % (len(pages) + 1)),
                "part": part,
                "width": w,
                "height": h,
            })
        self._pages = pages
        return pages

    def page_part(self, page: int = 1) -> str:
        pages = self.pages
        if page < 1 or page > len(pages):
            raise VsdxError("page %d out of range (1..%d)" % (page, len(pages)))
        part = pages[page - 1]["part"]
        if part not in self.parts:
            raise VsdxError("page part not found: %s" % part)
        return part

    # ----------------------------------------------------------------- masters
    def masters(self):
        if "visio/masters/masters.xml" not in self.parts:
            return {}
        root = self._xml("visio/masters/masters.xml")
        rels = self._rels("visio/masters/masters.xml")
        out = {}
        for m in root.findall(_v("Master")):
            rel = m.find(_v("Rel"))
            target = rels.get(rel.get("{%s}id" % NS_R)) if rel is not None else None
            out[m.get("ID")] = {
                "id": m.get("ID"),
                "name": m.get("NameU") or m.get("Name") or "",
                "part": ("visio/masters/" + os.path.basename(target)) if target else None,
            }
        return out

    def _master_size(self, part: str):
        cache = getattr(self, "_msize", None)
        if cache is None:
            cache = self._msize = {}
        if part in cache:
            return cache[part]
        try:
            root = self._xml(part)
        except VsdxError:
            cache[part] = (0.0, 0.0, 0.0, 0.0)
            return cache[part]
        sh = root.find(_v("Shapes"))
        sh = sh.find(_v("Shape")) if sh is not None else None
        if sh is None:
            cache[part] = (0.0, 0.0, 0.0, 0.0)
            return cache[part]
        w = _f(sh, "Width", 0.0)
        h = _f(sh, "Height", 0.0)
        cache[part] = (w, h, _f(sh, "LocPinX", w / 2), _f(sh, "LocPinY", h / 2))
        return cache[part]

    # ------------------------------------------------------------------ shapes
    def _iter_shapes(self, shapes_el, parent_id=None, depth=0):
        if shapes_el is None:
            return
        for sh in shapes_el.findall(_v("Shape")):
            yield sh, parent_id, depth
            sub = sh.find(_v("Shapes"))
            if sub is not None:
                yield from self._iter_shapes(sub, sh.get("ID"), depth + 1)

    def _connects(self, part: str):
        root = self._xml(part)
        out = {}
        conns = root.find(_v("Connects"))
        if conns is None:
            return out
        for c in conns.findall(_v("Connect")):
            out.setdefault(c.get("FromSheet"), []).append({
                "to": c.get("ToSheet"),
                "cell": c.get("FromCell"),
            })
        return out

    @staticmethod
    def _line_points(sh):
        """The two end points of a 1-D line, as [start, end] in sheet coordinates."""
        try:
            return [(float(_cellv(sh, "BeginX") or 0), float(_cellv(sh, "BeginY") or 0)),
                    (float(_cellv(sh, "EndX") or 0), float(_cellv(sh, "EndY") or 0))]
        except (TypeError, ValueError):
            return []

    @staticmethod
    def _angle(sh):
        """Rotation of a shape in degrees, counter-clockwise (Visio convention)."""
        try:
            return float(_cellv(sh, "Angle") or 0)
        except (TypeError, ValueError):
            return 0.0

    def ports(self, sh, ox: float, oy: float, fallback: bool = True):
        """The connection points a connector end may glue to, in sheet coordinates.

        Visio stores them as Connection rows relative to the shape origin; when a
        shape has none it can still be glued anywhere on its outline, so the four
        side midpoints are the useful fallback.  Rotated shapes rotate their
        ports around the shape centre so dots and glued lines stay on the edge.
        """
        try:
            w = float(_cellv(sh, "Width") or 0)
            h = float(_cellv(sh, "Height") or 0)
        except ValueError:
            w = h = 0.0
        pts = []
        for sec in sh.findall(_v("Section")):
            if sec.get("N") != "Connection":
                continue
            for row in sec.findall(_v("Row")):
                try:
                    pts.append((ox + float(_cellv(row, "X") or 0),
                                oy + float(_cellv(row, "Y") or 0)))
                except ValueError:
                    continue
        if not pts:
            if not fallback or (w <= 0 and h <= 0):
                return []
            pts = [(ox, oy + h / 2.0),
                   (ox + w, oy + h / 2.0),
                   (ox + w / 2.0, oy),
                   (ox + w / 2.0, oy + h)]
        ang = self._angle(sh)
        if ang and w > 0 and h > 0:
            cx, cy = ox + w / 2.0, oy + h / 2.0
            rad = math.radians(ang)
            ca, sa = math.cos(rad), math.sin(rad)
            pts = [(cx + (px - cx) * ca - (py - cy) * sa,
                    cy + (px - cx) * sa + (py - cy) * ca) for px, py in pts]
        return [(round(px, 4), round(py, 4)) for px, py in pts]

    def shapes(self, page: int = 1):
        part = self.page_part(page)
        root = self._xml(part)
        connects = self._connects(part)
        masters = self.masters()
        out = []
        for sh, parent, depth in self._iter_shapes(root.find(_v("Shapes"))):
            master = masters.get(sh.get("Master"), {})
            w = _f(sh, "Width", 0.0)
            h = _f(sh, "Height", 0.0)
            locx = _f(sh, "LocPinX", w / 2)
            locy = _f(sh, "LocPinY", h / 2)
            pinx = _f(sh, "PinX", 0.0)
            piny = _f(sh, "PinY", 0.0)
            if (w == 0.0 or h == 0.0) and master.get("part"):
                mw, mh, mlx, mly = self._master_size(master["part"])
                w = w or mw
                h = h or mh
                locx = locx or mlx
                locy = locy or mly
            geom = sh.find(_v("Section"))
            kinds = []
            for sec in sh.findall(_v("Section")):
                if sec.get("N") == "Geometry":
                    for row in sec.findall(_v("Row")):
                        kinds.append(row.get("T") or "")
            props = {}
            for sec in sh.findall(_v("Section")):
                if sec.get("N") == "Property":
                    for row in sec.findall(_v("Row")):
                        nm = row.get("N") or ""
                        val = _cellv(row, "Value", "")
                        props[nm.replace("Prop.", "")] = val
            # A 1-D line also carries Begin/End, so the name decides: only a
            # "Line." sheet is a plain line, everything else with ends is a connector.
            is_line = str(sh.get("NameU") or "").startswith("Line.")
            is_connector = (not is_line) and any(
                _cell(sh, c) is not None for c in ("BeginX", "EndX"))
            out.append({
                "id": sh.get("ID"),
                "name": sh.get("NameU") or sh.get("Name") or "",
                "type": sh.get("Type") or "Shape",
                "parent": parent,
                "depth": depth,
                "master": master.get("name", ""),
                "text": _shape_text(sh),
                "bbox": {
                    "x": round(pinx - locx, 4),
                    "y": round(piny - locy, 4),
                    "w": round(w, 4),
                    "h": round(h, 4),
                },
                "ink": self._ink_box(sh, page),
                "geometry": [k for k in kinds if k],
                "connector": is_connector,
                "line": is_line,
                "points": ([] if getattr(self, "_no_points", False)
                           else (self.drawn_points(sh.get("ID"), page) if is_connector
                                 else (self._line_points(sh) if is_line else []))),
                "connects": connects.get(sh.get("ID"), []),
                # Rotation in degrees, counter-clockwise like Visio.  It used to be
                # dropped on the floor: the panel could not show or set it.
                "angle": round(self._angle(sh), 4),
                "foreign": self._foreign_of(sh, part),
                "flipx": str(_cell(sh, "FlipX") or "0"),
                "flipy": str(_cell(sh, "FlipY") or "0"),
                # The points a connector end may land on, in sheet coordinates.
                # The panel used to guess four bbox midpoints, which disagree with
                # the real Connection rows whenever a shape has them, so the drop
                # marker sat somewhere other than where the end actually landed.
                "ports": self.ports(sh, pinx - locx, piny - locy, fallback=not is_connector),
                "props": props,
            })
        return out

    def _foreign_of(self, sh, part: str):
        """A shape's embedded picture / OLE object, resolved against the page rels."""
        foreign = sh.find(_v("ForeignData"))
        if foreign is None:
            return None
        rel = foreign.get("Rel") or foreign.get("{%s}id" % NS_R)
        target = self._rels(part).get(rel) if rel else None
        if not target:
            return {"kind": "ole", "part": "", "rel": rel or ""}
        resolved = os.path.normpath(os.path.join(os.path.dirname(part), target)).replace(chr(92), "/")
        ext = os.path.splitext(resolved)[1].lower()
        kind = "image" if ext in (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff") else "ole"
        return {"kind": kind, "part": resolved, "rel": rel or ""}


    def _ink_box(self, sh, page: int = 1):
        """Where a MASTER instance actually draws, in page inches.

        A master maps its own union box onto the instance box, so a diamond with a
        margin draws inside it; routing to the cell box leaves a gap at the tip.
        Locally drawn shapes have no such inset, so they keep their cell box.
        """
        mid = sh.get("Master") or (sh.get("cells") or {}).get("Master")
        if not mid:
            return None
        try:
            found = self._master_geometry(mid)
        except Exception:
            return None
        if not found:
            return None
        subpaths, _mw, _mh = found
        xs, ys = [], []
        for path in subpaths:
            if "ellipse" in path:
                cx, cy, rx, ry = path["ellipse"]
                xs.extend([cx - rx, cx + rx])
                ys.extend([cy - ry, cy + ry])
            for x, y in path.get("pts") or []:
                xs.append(x)
                ys.append(y)
        if not xs:
            return None
        try:
            pinx = float((sh.get("cells") or {}).get("PinX") or 0)
            piny = float((sh.get("cells") or {}).get("PinY") or 0)
            w = float((sh.get("cells") or {}).get("Width") or 0)
            h = float((sh.get("cells") or {}).get("Height") or 0)
            locx = float((sh.get("cells") or {}).get("LocPinX") or w / 2)
            locy = float((sh.get("cells") or {}).get("LocPinY") or h / 2)
        except (TypeError, ValueError):
            return None
        bx, by = pinx - locx, piny - locy
        return {"x": round(bx + min(xs) * w, 4), "y": round(by + min(ys) * h, 4),
                "w": round((max(xs) - min(xs)) * w, 4), "h": round((max(ys) - min(ys)) * h, 4)}

    def _shape_info(self, sh, parent, depth):
        cells, formulas, units = {}, {}, {}
        for c in sh.findall(_v("Cell")):
            cells[c.get("N")] = c.get("V")
            if c.get("U"):
                units[c.get("N")] = c.get("U")
            if c.get("F") is not None:
                formulas[c.get("N")] = c.get("F")
        sections = {}
        for sec in sh.findall(_v("Section")):
            name = sec.get("N")
            rows = []
            for row in sec.findall(_v("Row")):
                rows.append({
                    "row": row.get("T") or row.get("N") or row.get("IX"),
                    "cells": {c.get("N"): c.get("V") for c in row.findall(_v("Cell"))},
                })
            sections.setdefault(name, []).append({"ix": sec.get("IX"), "cells": {
                c.get("N"): c.get("V") for c in sec.findall(_v("Cell"))}, "rows": rows})
        return {
            "id": sh.get("ID"),
            "name": sh.get("NameU") or sh.get("Name") or "",
            "type": sh.get("Type") or "Shape",
            "master": sh.get("Master"),
            "parent": parent,
            "depth": depth,
            "text": _shape_text(sh),
            "cells": cells,
            "units": units,
            "formulas": formulas,
            "styles": {
                "LineStyle": sh.get("LineStyle"),
                "FillStyle": sh.get("FillStyle"),
                "TextStyle": sh.get("TextStyle"),
            },
            "sections": sections,
        }

    #: Chromium-side notes the panel and the agent see: "the preview cannot
    #: draw this" is better than a silently empty area.
    def preview_gaps(self, page: int = 1):
        """Constructs this renderer knowingly approximates or skips."""
        gaps = {}
        part = self.page_part(page)
        root = self._xml(part)
        for sh, _parent, _depth in self._iter_shapes(root.find(_v("Shapes"))):
            info = self._shape_info(sh, _parent, _depth)
            foreign = self._foreign_of(sh, part)
            if foreign and foreign.get("kind") == "ole":
                gaps["ole"] = gaps.get("ole", 0) + 1
            for sec in sh.findall(_v("Section")):
                name = sec.get("N")
                if name in ("FillGradient", "LineGradient"):
                    gaps["gradient"] = gaps.get("gradient", 0) + 1
                if name == "TextBlock":
                    continue
            cells = info["cells"]
            if str(cells.get("TextDirection") or "0") not in ("0", ""):
                gaps["verticalText"] = gaps.get("verticalText", 0) + 1
            if str(cells.get("ShapeShdwType") or "0") not in ("0", ""):
                gaps["shadow"] = gaps.get("shadow", 0) + 1
            try:
                if int(float(str(cells.get("FillPattern") or 1))) > 1:
                    gaps["pattern"] = gaps.get("pattern", 0) + 1
            except (TypeError, ValueError):
                pass
        notes = {
            "ole": "OLE 对象（表格/公式等）只显示占位框",
            "pattern": "图案填充按线纹近似",
            "gradient": "渐变按两色线性近似",
            "verticalText": "竖排文字按旋转文本近似",
            "shadow": "阴影按轮廓偏移近似",
        }
        return [{"kind": kind, "count": count, "note": notes.get(kind, kind)}
                for kind, count in sorted(gaps.items())]

    def _shape_map(self, page: int = 1):
        """Every shape of one page, parsed once (rendering calls this per shape)."""
        cached = getattr(self, "_smap", None)
        if cached is not None and cached[0] == page and cached[1] == self._serial:
            return cached[2]
        part = self.page_part(page)
        root = self._xml(part)
        mapping = {}
        for sh, parent, depth in self._iter_shapes(root.find(_v("Shapes"))):
            mapping[sh.get("ID")] = self._shape_info(sh, parent, depth)
        self._smap = (page, self._serial, mapping)
        return mapping

    def shape(self, shape_id, page: int = 1):
        info = self._shape_map(page).get(str(shape_id))
        if info is None:
            raise VsdxError("shape %s not found on page %d" % (shape_id, page))
        return info

    # ------------------------------------------------------------------- edits
    def _page_root(self, page: int):
        part = self.page_part(page)
        return part, self._xml(part)

    def _write_page(self, part: str, root):
        self._route_cache = None
        self._smap = None
        self._serial += 1
        self.parts[part] = _tostring(root)
        self._xmlcache[part] = root
        self._dirty.add(part)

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

    def connect(self, from_id, to_id, page: int = 1, label: str = "",
                from_port=None, to_port=None, line_width=None, line_color=None,
                line_pattern=None):
        """Add a dynamic connector between two shapes.

        `from_port` / `to_port` pin the connector to a specific connection point
        when the caller knows which one the user grabbed; without them the end is
        put on the box edge facing the other shape.  `line_width` (inches),
        `line_color` and `line_pattern` let a generated diagram use visible
        arrows without changing the defaults stored in existing drawings.
        """
        part, root = self._page_root(page)
        page_shapes = {s["id"]: s for s in self.shapes(page)}
        a = page_shapes.get(str(from_id))
        b = page_shapes.get(str(to_id))
        if not a or not b:
            raise VsdxError("connect: shape ids %s -> %s not found" % (from_id, to_id))

        def center(s):
            bb = s["bbox"]
            return bb["x"] + bb["w"] / 2.0, bb["y"] + bb["h"] / 2.0

        def edge(s, tx, ty):
            """Point where the segment centre(s)->(tx,ty) leaves the shape box."""
            bb = s["bbox"]
            cx, cy = center(s)
            dx, dy = tx - cx, ty - cy
            if dx == 0 and dy == 0:
                return cx, cy
            hw, hh = bb["w"] / 2.0 or 0.01, bb["h"] / 2.0 or 0.01
            tx_ = hw / abs(dx) if dx else float("inf")
            ty_ = hh / abs(dy) if dy else float("inf")
            t = min(tx_, ty_)
            return cx + dx * t, cy + dy * t

        acx, acy = center(a)
        bcx, bcy = center(b)
        ax, ay = edge(a, bcx, bcy)
        bx, by = edge(b, acx, acy)
        if from_port is not None:
            ax, ay = float(from_port[0]), float(from_port[1])
        if to_port is not None:
            bx, by = float(to_port[0]), float(to_port[1])
        shapes_el = root.find(_v("Shapes"))
        sid = self._new_id(root)
        sh = ET.SubElement(shapes_el, _v("Shape"))
        sh.set("ID", sid)
        sh.set("NameU", "Dynamic connector.%s" % sid)
        sh.set("Type", "Shape")
        sh.set("LineStyle", "0")
        sh.set("FillStyle", "0")
        sh.set("TextStyle", "0")
        d = {
            "PinX": round((ax + bx) / 2.0, 6),
            "PinY": round((ay + by) / 2.0, 6),
            "Width": round(abs(bx - ax), 6) or 0.01,
            "Height": round(abs(by - ay), 6),
            "LocPinX": round(abs(bx - ax) / 2.0, 6),
            "LocPinY": round(abs(by - ay) / 2.0, 6),
            "BeginX": ax, "BeginY": ay, "EndX": bx, "EndY": by,
            "LineWeight": float(line_width) if line_width is not None else 0.01041666666666667,
            "LineColor": line_color or "#404040",
            "LinePattern": int(line_pattern) if line_pattern is not None else 1,
            "EndArrow": 4,
            "BeginArrow": 0,
        }
        for k, v in d.items():
            c = ET.SubElement(sh, _v("Cell"))
            c.set("N", k)
            c.set("V", str(v))
        if label:
            _set_shape_text(sh, label)
        conns = root.find(_v("Connects"))
        if conns is None:
            conns = ET.SubElement(root, _v("Connects"))
        for from_cell, to_shape in (("BeginX", a["id"]), ("EndX", b["id"])):
            c = ET.SubElement(conns, _v("Connect"))
            c.set("FromSheet", sid)
            c.set("FromCell", from_cell)
            c.set("ToSheet", to_shape)
            c.set("ToCell", "PinX")
        self._write_page(part, root)
        return sid

    # -------------------------------------------------------------- duplicate / probe
    DIRECTIONS = ("right", "left", "up", "down")

    def probe(self, shape_id, direction, gap=0.4, tol=0.35, reach=3.0, page: int = 1):
        """Is there an aligned neighbour on that side?  (drives the guide arrows)

        "Aligned" means the neighbour sits on that side, its centre line is within
        `tol` inches, the gap is at most `reach`, and it still has a free connection
        point on the side that faces us.
        """
        shapes = [s for s in self.shapes(page) if not s["connector"] and s["type"] != "Guide"]
        me = next((s for s in shapes if s["id"] == str(shape_id)), None)
        if me is None:
            raise VsdxError("shape %s not found" % shape_id)
        if direction not in self.DIRECTIONS:
            raise VsdxError("direction must be one of %s" % ", ".join(self.DIRECTIONS))
        b = me["bbox"]
        cx, cy = b["x"] + b["w"] / 2.0, b["y"] + b["h"] / 2.0
        best, best_d = None, None
        for other in shapes:
            if other["id"] == me["id"]:
                continue
            o = other["bbox"]
            ocx, ocy = o["x"] + o["w"] / 2.0, o["y"] + o["h"] / 2.0
            if direction == "right":
                ok = ocx > cx and abs(ocy - cy) <= tol
                gap_ = o["x"] - (b["x"] + b["w"])
            elif direction == "left":
                ok = ocx < cx and abs(ocy - cy) <= tol
                gap_ = b["x"] - (o["x"] + o["w"])
            elif direction == "up":
                ok = ocy > cy and abs(ocx - cx) <= tol
                gap_ = o["y"] - (b["y"] + b["h"])
            else:
                ok = ocy < cy and abs(ocx - cx) <= tol
                gap_ = b["y"] - (o["y"] + o["h"])
            if not ok or gap_ < -0.05 or gap_ > reach:
                continue
            if best_d is None or gap_ < best_d:
                best, best_d = other, gap_
        return {"ok": True, "shape_id": str(shape_id), "direction": direction,
                "target": best["id"] if best else None,
                "gap": round(best_d, 4) if best_d is not None else None,
                "bbox": b}

    def duplicate(self, shape_id, direction="right", gap=0.4, connect=True, page: int = 1):
        """Copy a shape onto the given side; optionally glue a connector to it."""
        if direction not in self.DIRECTIONS:
            raise VsdxError("direction must be one of %s" % ", ".join(self.DIRECTIONS))
        part, root = self._page_root(page)
        src = None
        for sh, _p, _d in self._iter_shapes(root.find(_v("Shapes"))):
            if sh.get("ID") == str(shape_id):
                src = sh
                break
        if src is None:
            raise VsdxError("shape %s not found on page %d" % (shape_id, page))
        new_id = self._new_id(root)
        clone = copy.deepcopy(src)
        clone.set("ID", new_id)
        name_u = clone.get("NameU") or ""
        if name_u.startswith("Sheet."):
            clone.set("NameU", "Sheet.%s" % new_id)
        # connectors never get duplicated as shapes; this is for 2-D nodes only
        if clone.get("NameU", "").lower().startswith("dynamic connector"):
            raise VsdxError("connectors cannot be duplicated this way")
        bbox = next(s for s in self.shapes(page) if s["id"] == str(shape_id))["bbox"]
        dx, dy = 0.0, 0.0
        if direction == "right":
            dx = bbox["w"] + gap
        elif direction == "left":
            dx = -(bbox["w"] + gap)
        elif direction == "up":
            dy = bbox["h"] + gap
        else:
            dy = -(bbox["h"] + gap)
        for cell in clone.findall(_v("Cell")):
            if cell.get("N") == "PinX":
                cell.set("V", str(round(float(cell.get("V") or 0) + dx, 6)))
            elif cell.get("N") == "PinY":
                cell.set("V", str(round(float(cell.get("V") or 0) + dy, 6)))
        # a clone must not inherit the source's glue rows
        for rel in clone.findall(_v("Connect")):
            clone.remove(rel)
        root.find(_v("Shapes")).append(clone)
        self._write_page(part, root)
        result = {"ok": True, "shape_id": str(shape_id), "new_id": new_id,
                  "direction": direction, "connected": False}
        if connect:
            self.connect(shape_id, new_id, page=page)
            result["connected"] = True
        return result

    # ---------------------------------------------------------- manual connector route
    def _connector_points(self, shape_id, page):
        """Current polyline of a connector: stored geometry, else Begin/End."""
        det = self.shape(shape_id, page)
        cells = det["cells"]
        pts = self.geometry_points(shape_id, page)
        if len(pts) >= 2:
            return pts
        return [(float(cells["BeginX"]), float(cells["BeginY"])),
                (float(cells["EndX"]), float(cells["EndY"]) )]

    ROUTE_OFFSET = 0.55

    def route_style(self, shape_id, style, page: int = 1):
        """Give a connector a simple manual detour: over, under, left or right.

        This is the one-click version of Visio's "move the line out of the way": the
        polyline is written to the file, so later edits can still drag it.
        """
        style = str(style or "auto").lower()
        if style == "auto":
            return self.clear_route(shape_id, page=page)
        if style not in ("up", "down", "left", "right"):
            raise VsdxError("style must be auto, up, down, left or right")
        det = self.shape(shape_id, page)
        c = det["cells"]
        bx, by = float(c["BeginX"]), float(c["BeginY"])
        ex, ey = float(c["EndX"]), float(c["EndY"])
        off = self.ROUTE_OFFSET
        vertical = abs(ey - by) >= abs(ex - bx)
        # A vertical line cannot sensibly detour "up": it would run back on itself.
        # For those the sideways styles bend the line, and up/down pick a side lane.
        if style in ("up", "down") and vertical:
            lane = max(bx, ex) + off if style == "up" else min(bx, ex) - off
            pts = [(bx, by), (lane, by), (lane, ey), (ex, ey)]
        elif style in ("left", "right") and not vertical:
            lane = max(by, ey) + off if style == "right" else min(by, ey) - off
            pts = [(bx, by), (bx, lane), (ex, lane), (ex, ey)]
        elif style == "up":
            lane = max(by, ey) + off
            pts = [(bx, by), (bx, lane), (ex, lane), (ex, ey)]
        elif style == "down":
            lane = min(by, ey) - off
            pts = [(bx, by), (bx, lane), (ex, lane), (ex, ey)]
        elif style == "left":
            lane = min(bx, ex) - off
            pts = [(bx, by), (lane, by), (lane, ey), (ex, ey)]
        else:
            lane = max(bx, ex) + off
            pts = [(bx, by), (lane, by), (lane, ey), (ex, ey)]
        # drop consecutive duplicates so the polyline has no zero-length segments
        def dedupe(items):
            out = [items[0]]
            for pt in items[1:]:
                if abs(pt[0] - out[-1][0]) > 1e-6 or abs(pt[1] - out[-1][1]) > 1e-6:
                    out.append(pt)
            return out

        clean = dedupe(pts)
        # A detour that starts and ends on the same side of both shapes folds back on
        # itself.  If that happens, take the sideways lane instead of drawing a loop.
        if len(clean) == 4:
            p0, p1, p2, p3 = clean
            if style in ("up", "down") and vertical:
                pass
            elif style in ("up", "down"):
                folded = (p1[0] == p0[0] and p2[0] == p3[0] and p1[1] == p2[1]
                          and abs(p3[1] - p0[1]) > 0.01 and p1[1] > p0[1] and p1[1] > p3[1])
                if folded:
                    lane = max(bx, ex) + off
                    clean = dedupe([(bx, by), (lane, by), (lane, ey), (ex, ey)])
        return self.set_route(shape_id, clean, page=page)

    JOG_TOL = 0.02        # inches; below this a "step" is a router artefact, not a corner

    @classmethod
    def _simplify(cls, points, tol: float = 1e-6, jog: float = None):
        """Drop duplicate points, micro steps and collinear points.

        A router that lands 0.017in beside the port it aimed at leaves a tiny
        perpendicular step.  In the file it is invisible, but on screen at 300%
        it reads as a kink in an otherwise straight run, and it hands the segment
        handles an extra run nobody wants to drag.  Collapsing it means moving the
        short run onto its neighbour, which never moves either end point.
        """
        if jog is None:
            jog = cls.JOG_TOL
        out = []
        for pt in points:
            if out and abs(pt[0] - out[-1][0]) < tol and abs(pt[1] - out[-1][1]) < tol:
                continue
            out.append(pt)
        if len(out) <= 2:
            return out
        # A short run between two parallel runs is a step, not a corner: join the
        # neighbours and re-run until nothing is left.  The *free* corner moves;
        # a glued end never does.
        def _dir(a, b):
            return "h" if abs(a[1] - b[1]) < tol else ("v" if abs(a[0] - b[0]) < tol else "d")
        changed = True
        while changed and len(out) > 3:
            changed = False
            for j in range(1, len(out) - 2):
                a, b = out[j], out[j + 1]
                if abs(b[0] - a[0]) + abs(b[1] - a[1]) >= jog:
                    continue
                before = _dir(out[j - 1], a)
                after = _dir(b, out[j + 2])
                if before != after or before == "d":
                    continue
                at_start = (j - 1 == 0)
                at_end = (j + 2 == len(out) - 1)
                if before == "v":            # two vertical runs, step sideways
                    if at_end:
                        out[j - 1] = (out[j + 2][0], out[j - 1][1])
                    elif at_start:
                        out[j + 2] = (out[j - 1][0], out[j + 2][1])
                    else:
                        out[j + 2] = (out[j - 1][0], out[j + 2][1])
                else:                        # two horizontal runs, step up/down
                    if at_end:
                        out[j - 1] = (out[j - 1][0], out[j + 2][1])
                    elif at_start:
                        out[j + 2] = (out[j + 2][0], out[j - 1][1])
                    else:
                        out[j + 2] = (out[j + 2][0], out[j - 1][1])
                del out[j:j + 2]
                changed = True
                break
                break
        keep = [out[0]]
        for i in range(1, len(out) - 1):
            ax, ay = keep[-1]
            bx, by = out[i]
            cx, cy = out[i + 1]
            cross = (bx - ax) * (cy - by) - (by - ay) * (cx - bx)
            if abs(cross) > tol:
                keep.append(out[i])
        keep.append(out[-1])
        return keep

    def drawn_points(self, shape_id, page: int = 1):
        """The polyline actually rendered for this connector (manual beats automatic)."""
        cells = self.shape(shape_id, page)["cells"]
        if str(cells.get("ShapeRouteStyle") or "") == "16":
            return [(float(cells.get("BeginX") or 0), float(cells.get("BeginY") or 0)),
                    (float(cells.get("EndX") or 0), float(cells.get("EndY") or 0))]
        manual = self.geometry_points(shape_id, page)
        # A hand-drawn route wins even when it is a plain two-point line: otherwise
        # the router would silently take back a connector the user straightened.
        if len(manual) >= 2:
            return self._simplify(manual)
        routes, _issues = self.page_routes(page)
        if routes.get(str(shape_id)):
            return self._simplify(routes[str(shape_id)])
        pts = self._connector_points(shape_id, page)
        if len(pts) == 2 and abs(pts[0][0] - pts[1][0]) > 1e-4 and abs(pts[0][1] - pts[1][1]) > 1e-4:
            conns = self._connects(self.page_part(page)).get(str(shape_id), [])
            if len(conns) == 1:
                c0 = conns[0]
                is_start_glued = str(c0.get("cell") or "").startswith("Begin")
                fp = pts[0] if is_start_glued else pts[1]
                tp = pts[1] if is_start_glued else pts[0]
                cand = self._ortho_from_glued(fp, tp, str(c0.get("to")), page)
                if cand:
                    return self._simplify(cand if is_start_glued else list(reversed(cand)))
            return self._simplify(self._end_adjusted(pts, "end", pts[1][0], pts[1][1]))
        return pts

    def _ortho_from_glued(self, fp, tp, glued_sid, page: int = 1):
        """Orthogonal path from a glued port `fp` on `glued_sid` to free point `tp`."""
        other_shape = next((s for s in self._plain_shapes(page) if s["id"] == str(glued_sid) and not s["connector"]), None)
        if not other_shape or not other_shape.get("bbox"):
            return None
        import route_grammar as _rg
        b = other_shape["bbox"]
        dx = fp[0] - (b["x"] + b["w"] / 2.0)
        dy = fp[1] - (b["y"] + b["h"] / 2.0)
        nx, ny = _rg._cardinal(dx, dy)
        stub, lane = _rg.STUB, _rg.LANE
        horiz = abs(nx) >= abs(ny)
        ahead = ((tp[0] - fp[0]) * nx > 0.05) if horiz else ((tp[1] - fp[1]) * ny > 0.05)
        if ahead:
            mid = (tp[0], fp[1]) if horiz else (fp[0], tp[1])
            return _rg._clean([fp, mid, tp])
        a = (fp[0] + nx * stub, fp[1] + ny * stub)
        if horiz:
            ly = b["y"] + b["h"] + lane if tp[1] >= b["y"] + b["h"] / 2.0 else b["y"] - lane
            cand = _rg._clean([fp, a, (a[0], ly), (tp[0], ly), tp])
        else:
            lx = b["x"] + b["w"] + lane if tp[0] >= b["x"] + b["w"] / 2.0 else b["x"] - lane
            cand = _rg._clean([fp, a, (lx, a[1]), (lx, tp[1]), tp])
        if _rg._crosses(cand, {str(glued_sid): b}, set()):
            if horiz:
                lx = b["x"] - lane if nx < 0 else b["x"] + b["w"] + lane
                cand = _rg._clean([fp, (lx, fp[1]), (lx, ly), (tp[0], ly), tp])
            else:
                ly = b["y"] - lane if ny < 0 else b["y"] + b["h"] + lane
                cand = _rg._clean([fp, (fp[0], ly), (lx, ly), (lx, tp[1]), tp])
        return cand

    def move_segment(self, shape_id, index, delta, page: int = 1):
        """Slide one run of a connector, Visio style.

        Contract (the panel interaction tests assert every line of it):
          * the two glued end points never move;
          * only the run under the cursor travels, by 'delta' along its normal;
          * the result stays axis aligned, so every corner is still a corner;
          * a two-point connector grows a jog first, because a straight run that
            touches an end has nothing it could slide without dragging that end.
        """
        # start from the polyline that is on screen, not the stored Begin/End pair:
        # otherwise the first drag throws away the automatic route
        pts = list(self.drawn_points(shape_id, page))
        if len(pts) < 2:
            raise VsdxError("connector %s has no geometry" % shape_id)
        i = int(index)
        if i < 0 or i >= len(pts) - 1:
            raise VsdxError("segment %s does not exist" % index)
        if not delta:
            return {"ok": True, "shape_id": str(shape_id), "points": len(pts), "delta": 0.0}

        horizontal = abs(pts[i + 1][1] - pts[i][1]) <= abs(pts[i + 1][0] - pts[i][0])
        if len(pts) == 2:
            # A straight connector has no interior run: give it a jog whose middle
            # run sits at the requested offset.  The ends stay exactly where they are.
            ax, ay = pts[0]
            bx, by = pts[1]
            third = 1.0 / 3.0
            if horizontal:
                m1 = ax + (bx - ax) * third
                m2 = ax + (bx - ax) * (1.0 - third)
                jog = [(ax, ay), (m1, ay), (m1, ay + delta), (m2, ay + delta),
                       (m2, ay), (bx, by)]
            else:
                m1 = ay + (by - ay) * third
                m2 = ay + (by - ay) * (1.0 - third)
                jog = [(ax, ay), (ax, m1), (ax + delta, m1), (ax + delta, m2),
                       (ax, m2), (bx, by)]
            return self.set_route(shape_id, self._simplify(jog), page=page)

        ax, ay = pts[i]
        bx, by = pts[i + 1]
        if horizontal:
            moved = [(ax, ay + delta), (bx, by + delta)]
        else:
            moved = [(ax + delta, ay), (bx + delta, by)]
        # Neighbouring runs are perpendicular and share this run x (or y), so they
        # stay axis aligned without being touched.  A run that touches an end is
        # replaced by a short stub plus the moved run, so the end itself never moves.
        if i == 0:
            out = [pts[0]] + moved + pts[2:]
        elif i == len(pts) - 2:
            out = pts[:i] + moved + [pts[-1]]
        else:
            out = pts[:i] + moved + pts[i + 2:]
        return self.set_route(shape_id, self._simplify(out), page=page)

    def move_endpoint(self, shape_id, end, x, y, page: int = 1):
        """Move one connector end to an exact point and drop that end's glue.

        Unlike reglue() this does not hunt for a connection point: the caller has
        already decided where the end goes (a free drag).  The polyline keeps its
        right angles: the last run is re-squared rather than left diagonal.
        """
        if str(end) not in ("start", "end"):
            raise VsdxError("end must be start or end")
        part, root = self._page_root(page)
        sid = str(shape_id)
        target = None
        for sh, _p, _d in self._iter_shapes(root.find(_v("Shapes"))):
            if sh.get("ID") == sid:
                target = sh
                break
        if target is None:
            raise VsdxError("shape %s not found on page %d" % (shape_id, page))
        prefix = "Begin" if end == "start" else "End"
        other_prefix = "End" if end == "start" else "Begin"
        prev_pts = list(self.drawn_points(sid, page))
        is_straight = str(_cellv(target, "ShapeRouteStyle") or "") == "16"
        other_sid = None
        conns = root.find(_v("Connects"))
        if conns is not None:
            for row in list(conns.findall(_v("Connect"))):
                if row.get("FromSheet") == sid and row.get("FromCell") == prefix + "X":
                    conns.remove(row)
                elif row.get("FromSheet") == sid and row.get("FromCell") == other_prefix + "X":
                    other_sid = row.get("ToSheet")
        x, y = float(x), float(y)
        _geo, _origin, pts = self._route_rows(target)
        for name, value in ((prefix + "X", x), (prefix + "Y", y)):
            cell = _cell(target, name)
            if cell is None:
                cell = ET.SubElement(target, _v("Cell"))
                cell.set("N", name)
            cell.set("V", str(round(value, 6)))
            if "F" in cell.attrib:
                del cell.attrib["F"]
        if len(prev_pts) >= 2:
            ox_pt, oy_pt = prev_pts[-1] if end == "start" else prev_pts[0]
            for name, value in ((other_prefix + "X", ox_pt), (other_prefix + "Y", oy_pt)):
                cell = _cell(target, name)
                if cell is None:
                    cell = ET.SubElement(target, _v("Cell"))
                    cell.set("N", name)
                cell.set("V", str(round(float(value), 6)))
                if "F" in cell.attrib:
                    del cell.attrib["F"]
        try:
            bx = float(_cellv(target, "BeginX") or 0)
            by = float(_cellv(target, "BeginY") or 0)
            ex = float(_cellv(target, "EndX") or 0)
            ey = float(_cellv(target, "EndY") or 0)
        except ValueError:
            bx = by = ex = ey = 0.0
        w = abs(ex - bx)
        h = abs(ey - by)
        for name, value in (("PinX", (bx + ex) / 2.0), ("PinY", (by + ey) / 2.0),
                            ("Width", w), ("Height", h),
                            ("LocPinX", w / 2.0), ("LocPinY", h / 2.0)):
            cell = _cell(target, name)
            if cell is None:
                cell = ET.SubElement(target, _v("Cell"))
                cell.set("N", name)
            cell.set("V", str(round(value, 6)))
        if is_straight:
            if _geo is not None:
                target.remove(_geo)
        else:
            new_pts = None
            if other_sid:
                fp = (bx, by) if end == "end" else (ex, ey)
                cand = self._ortho_from_glued(fp, (x, y), other_sid, page)
                if cand:
                    new_pts = list(reversed(cand)) if end == "start" else cand
            if new_pts is None:
                base = pts if len(pts) >= 2 else prev_pts
                if len(base) >= 2:
                    new_pts = self._simplify(self._end_adjusted(base, end, x, y))
            if new_pts and len(new_pts) >= 2:
                if _geo is None:
                    _geo = ET.SubElement(target, _v("Section"))
                    _geo.set("N", "Geometry")
                    _geo.set("IX", "0")
                ox = float(_cellv(target, "PinX") or 0) - float(_cellv(target, "LocPinX") or 0)
                oy = float(_cellv(target, "PinY") or 0) - float(_cellv(target, "LocPinY") or 0)
                self._write_route_rows(_geo, (ox, oy), new_pts)
        self._write_page(part, root)
        return {"ok": True, "shape_id": sid, "end": str(end),
                "x": round(x, 4), "y": round(y, 4)}


    def set_end_direction(self, shape_id, end, direction, page: int = 1):
        """Make one end leave its shape from the requested side.

        The end is re-glued to that side's connection point and the hand-drawn
        geometry is dropped so the router lays the line out from the new side,
        instead of keeping the old approach and bending back at the last inch.
        """
        if str(end) not in ("start", "end"):
            raise VsdxError("end must be start or end")
        direction = str(direction).lower()
        if direction not in ("top", "bottom", "left", "right"):
            raise VsdxError("direction must be top/bottom/left/right")
        sid = str(shape_id)
        prefix = "Begin" if end == "start" else "End"
        conns = self._connects(self.page_part(page)).get(sid, [])
        target = next((c["to"] for c in conns if c.get("cell") == prefix + "X"), None)
        if target is None:
            raise VsdxError("这一端还没有连到形状上：先把它拖到目标形状上，再调方向")
        box = next((s["bbox"] for s in self.shapes(page) if s["id"] == str(target)), None)
        if box is None:
            raise VsdxError("shape %s not found" % target)
        point = {"top": (box["x"] + box["w"] / 2.0, box["y"] + box["h"]),
                 "bottom": (box["x"] + box["w"] / 2.0, box["y"]),
                 "left": (box["x"], box["y"] + box["h"] / 2.0),
                 "right": (box["x"] + box["w"], box["y"] + box["h"] / 2.0)}[direction]
        self.reglue(sid, end, target, point[0], point[1], page)
        part, root = self._page_root(page)
        for sh, _p, _d in self._iter_shapes(root.find(_v("Shapes"))):
            if sh.get("ID") != sid:
                continue
            for sec in list(sh.findall(_v("Section"))):
                if sec.get("N") == "Geometry":
                    sh.remove(sec)
            break
        self._write_page(part, root)
        return {"ok": True, "shape_id": sid, "end": str(end), "direction": direction}


    def reglue(self, shape_id, end, to_id, x=None, y=None, page: int = 1):
        """Re-attach one end of a connector to another shape (drag the end handle).

        Visio keeps its glue rows in the page-level `<Connects>` element, not inside
        the shape, so that is where the row has to be rewritten.
        """
        if str(end) not in ("start", "end"):
            raise VsdxError("end must be start or end")
        det = self.shape(shape_id, page)
        c = det["cells"]
        prev_pts = list(self.drawn_points(shape_id, page))
        prefix = "Begin" if end == "start" else "End"
        other_prefix = "End" if end == "start" else "Begin"
        target = next((s for s in self.shapes(page) if s["id"] == str(to_id)), None)
        if target is None:
            raise VsdxError("shape %s not found" % to_id)
        # Snap to the target's nearest connection point.  A connector end must sit on a
        # port, otherwise Visio shows a floating stub that is not glued to anything.
        b = target["bbox"]
        ports = list(target.get("ports") or [])
        if not ports:
            ports = [(b["x"], b["y"] + b["h"] / 2.0),
                     (b["x"] + b["w"], b["y"] + b["h"] / 2.0),
                     (b["x"] + b["w"] / 2.0, b["y"]),
                     (b["x"] + b["w"] / 2.0, b["y"] + b["h"])]
        if x is None or y is None:
            x, y = b["x"] + b["w"] / 2.0, b["y"] + b["h"] / 2.0
        px, py = min(ports, key=lambda pt: (pt[0] - x) ** 2 + (pt[1] - y) ** 2)
        x, y = px, py
        part, root = self._page_root(page)
        conns = root.find(_v("Connects"))
        if conns is None:
            conns = ET.SubElement(root, _v("Connects"))
        # drop the old row for this end, then write a fresh one
        for row in list(conns.findall(_v("Connect"))):
            if row.get("FromSheet") == str(shape_id) and row.get("FromCell") == prefix + "X":
                conns.remove(row)
        row = ET.SubElement(conns, _v("Connect"))
        row.set("FromSheet", str(shape_id))
        row.set("FromCell", prefix + "X")
        row.set("ToSheet", str(to_id))
        row.set("ToCell", "PinX")
        for sh, _p, _d in self._iter_shapes(root.find(_v("Shapes"))):
            if sh.get("ID") != str(shape_id):
                continue
            for name, value in ((prefix + "X", x), (prefix + "Y", y)):
                cell = _cell(sh, name)
                if cell is None:
                    cell = ET.SubElement(sh, _v("Cell"))
                    cell.set("N", name)
                cell.set("V", str(round(float(value), 6)))
                if "F" in cell.attrib:
                    del cell.attrib["F"]
            if len(prev_pts) >= 2:
                ox_pt, oy_pt = prev_pts[-1] if end == "start" else prev_pts[0]
                for name, value in ((other_prefix + "X", ox_pt), (other_prefix + "Y", oy_pt)):
                    cell = _cell(sh, name)
                    if cell is None:
                        cell = ET.SubElement(sh, _v("Cell"))
                        cell.set("N", name)
                    cell.set("V", str(round(float(value), 6)))
                    if "F" in cell.attrib:
                        del cell.attrib["F"]
            # A connector with a hand-drawn route must move its end in the polyline
            # as well: otherwise the glue says one thing and the picture another.
            moved = self._move_route_end(sh, end, x, y)
            # Moving the end of a hand-drawn route can leave a segment running
            # straight through an unrelated shape (dragging the end across the
            # diagram does exactly that).  Hand-drawn geometry beats the router,
            # so the crossing would survive every later edit.  When that happens,
            # drop the hand-drawn route and let the router take over: it never
            # crosses a box, which is the behaviour a dragged end should show.
            if moved and self._route_crosses_shapes(sh, shape_id, page):
                for sec in list(sh.findall(_v("Section"))):
                    if sec.get("N") == "Geometry":
                        sh.remove(sec)
                try:
                    bx = float(_cellv(sh, "BeginX") or 0)
                    by = float(_cellv(sh, "BeginY") or 0)
                    ex = float(_cellv(sh, "EndX") or 0)
                    ey = float(_cellv(sh, "EndY") or 0)
                except ValueError:
                    bx = by = ex = ey = 0.0
                w = abs(ex - bx)
                h = abs(ey - by)
                for name, value in (("PinX", (bx + ex) / 2.0), ("PinY", (by + ey) / 2.0),
                                    ("Width", w), ("Height", h),
                                    ("LocPinX", w / 2.0), ("LocPinY", h / 2.0)):
                    cell = _cell(sh, name)
                    if cell is None:
                        cell = ET.SubElement(sh, _v("Cell"))
                        cell.set("N", name)
                    cell.set("V", str(round(value, 6)))
            break
        self._write_page(part, root)
        return {"ok": True, "shape_id": str(shape_id), "end": str(end), "to": str(to_id)}

    def _route_crosses_shapes(self, sh, shape_id, page: int = 1):
        """Does this connector's drawn polyline cut through an unrelated shape?

        The router guarantees this never happens; hand-drawn geometry does not,
        because the user (or an end drag) can put a segment anywhere.
        """
        _geo, _origin, pts = self._route_rows(sh)
        if len(pts) < 2:
            return False
        glued = set()
        for conn in self._connects(self.page_part(page)).get(str(shape_id), []):
            glued.add(str(conn.get("to")))
        boxes = {s["id"]: s["bbox"] for s in self.shapes(page) if not s["connector"]}
        for i in range(len(pts) - 1):
            x1, y1 = pts[i]
            x2, y2 = pts[i + 1]
            for sid, b in boxes.items():
                if self._seg_hits_box(x1, y1, x2, y2, b):
                    return True
        return False

    @staticmethod
    def _seg_hits_box(x1, y1, x2, y2, b, pad: float = 0.02, steps: int = 32):
        """True when the segment enters the box (a little padding absorbs touching)."""
        for k in range(steps + 1):
            t = float(k) / steps
            x = x1 + (x2 - x1) * t
            y = y1 + (y2 - y1) * t
            if (b["x"] + pad < x < b["x"] + b["w"] - pad
                    and b["y"] + pad < y < b["y"] + b["h"] - pad):
                return True
        return False

    @staticmethod
    def _route_rows(sh):
        """The geometry rows of a connector plus the origin its offsets use."""
        geo = None
        for sec in sh.findall(_v("Section")):
            if sec.get("N") == "Geometry":
                geo = sec
                break
        if geo is None:
            return None, None, []
        rows = [r for r in geo.findall(_v("Row"))
                if r.get("T") in ("MoveTo", "LineTo", "RelMoveTo", "RelLineTo")]
        try:
            ox = float(_cellv(sh, "PinX") or 0) - float(_cellv(sh, "LocPinX") or 0)
            oy = float(_cellv(sh, "PinY") or 0) - float(_cellv(sh, "LocPinY") or 0)
        except ValueError:
            return None, None, []
        pts = []
        for row in rows:
            try:
                pts.append((float(_cellv(row, "X") or 0) + ox,
                            float(_cellv(row, "Y") or 0) + oy))
            except ValueError:
                return None, None, []
        return geo, (ox, oy), pts

    @classmethod
    def _write_route_rows(cls, geo, origin, points):
        """Replace a connector geometry section with an explicit polyline."""
        for row in list(geo.findall(_v("Row"))):
            geo.remove(row)
        ox, oy = origin
        for i, (px, py) in enumerate(points):
            row = ET.SubElement(geo, _v("Row"))
            row.set("T", "MoveTo" if i == 0 else "LineTo")
            row.set("IX", str(i))
            for name, value in (("X", px - ox), ("Y", py - oy)):
                c = ET.SubElement(row, _v("Cell"))
                c.set("N", name)
                c.set("V", str(round(value, 6)))

    @staticmethod
    def _end_adjusted(pts, end, x, y):
        """Points of a route whose end moved, with the least possible change.

        The neighbouring bend follows the end instead of staying put: a horizontal
        run slides vertically, a vertical run slides sideways.  Adding a fresh jog
        at the old coordinate (what this used to do) made the line run out to the
        old corner and come straight back, which reads as a glitch.
        """
        pts = [tuple(pt) for pt in pts]
        x, y = float(x), float(y)
        if len(pts) == 2:
            fx, fy = pts[1] if str(end) == "start" else pts[0]
            if abs(x - fx) < 1e-6 or abs(y - fy) < 1e-6:
                return [(x, y), (fx, fy)] if str(end) == "start" else [(fx, fy), (x, y)]
            horiz = abs(pts[1][0] - pts[0][0]) >= abs(pts[1][1] - pts[0][1])
            bend = (x, fy) if horiz else (fx, y)
            return [(x, y), bend, (fx, fy)] if str(end) == "start" else [(fx, fy), bend, (x, y)]
        if str(end) == "start":
            ax, ay = pts[1]
            if abs(ay - pts[0][1]) < 1e-6:          # first run is horizontal
                pts[1] = (ax, y)
            elif abs(ax - pts[0][0]) < 1e-6:        # first run is vertical
                pts[1] = (x, ay)
            else:                                    # diagonal: square it off once
                pts.insert(1, (pts[0][0], y))
            pts[0] = (x, y)
        else:
            ax, ay = pts[-2]
            if abs(ay - pts[-1][1]) < 1e-6:         # last run is horizontal
                pts[-2] = (ax, y)
            elif abs(ax - pts[-1][0]) < 1e-6:       # last run is vertical
                pts[-2] = (x, ay)
            else:
                pts.insert(len(pts) - 1, (x, ay))
            pts[-1] = (x, y)
        return pts

    def _move_route_end(self, sh, end, x, y):
        """Move a hand-drawn connector end, keeping the route axis aligned."""
        geo, origin, pts = self._route_rows(sh)
        if geo is None or len(pts) < 2:
            return False
        pts = self._end_adjusted(pts, end, x, y)
        self._write_route_rows(geo, origin, self._simplify(pts))
        return True


    def bend(self, shape_id, x, y, page: int = 1):
        """Insert a bend at (x, y): the connector keeps its ends and gains a corner."""
        pts = self._connector_points(shape_id, page)
        best_i, best_d = 0, None
        for i in range(len(pts) - 1):
            ax, ay = pts[i]
            bx, by = pts[i + 1]
            mx, my = (ax + bx) / 2.0, (ay + by) / 2.0
            d = (mx - x) ** 2 + (my - y) ** 2
            if best_d is None or d < best_d:
                best_i, best_d = i, d
        new_pts = pts[:best_i + 1] + [(float(x), float(y))] + pts[best_i + 1:]
        return self.set_route(shape_id, new_pts, page)

    def set_route(self, shape_id, points, page: int = 1):
        """Write an explicit polyline into the connector's Geometry section.

        Refuses a route whose ends coincide: a zero-length connector is drawn as a
        bare arrow head floating in mid-air, which reads as a broken line and
        cannot be grabbed at all.
        """
        points = list(points)
        if len(points) < 2 or (
                abs(points[0][0] - points[-1][0]) < 1e-4
                and abs(points[0][1] - points[-1][1]) < 1e-4):
            raise VsdxError("a connector needs two distinct end points")
        part, root = self._page_root(page)
        det = self.shape(shape_id, page)
        cells = det["cells"]
        ox = float(cells.get("PinX") or 0) - float(cells.get("LocPinX") or 0)
        oy = float(cells.get("PinY") or 0) - float(cells.get("LocPinY") or 0)
        for sh, _p, _d in self._iter_shapes(root.find(_v("Shapes"))):
            if sh.get("ID") != str(shape_id):
                continue
            for sec in sh.findall(_v("Section")):
                if sec.get("N") == "Geometry":
                    sh.remove(sec)
            sec = ET.SubElement(sh, _v("Section"))
            sec.set("N", "Geometry")
            sec.set("IX", "0")
            for i, (px, py) in enumerate(points):
                row = ET.SubElement(sec, _v("Row"))
                row.set("T", "MoveTo" if i == 0 else "LineTo")
                row.set("IX", str(i))
                for name, value in (("X", px - ox), ("Y", py - oy)):
                    c = ET.SubElement(row, _v("Cell"))
                    c.set("N", name)
                    c.set("V", str(round(value, 6)))
            first, last = points[0], points[-1]
            for name, value in (("BeginX", first[0]), ("BeginY", first[1]),
                                ("EndX", last[0]), ("EndY", last[1])):
                c = _cell(sh, name)
                c.set("V", str(round(value, 6)))
                if "F" in c.attrib:
                    del c.attrib["F"]
            self._write_page(part, root)
            return {"ok": True, "shape_id": str(shape_id), "points": len(points)}
        raise VsdxError("connector %s not found" % shape_id)

    def clear_route(self, shape_id, page: int = 1):
        """Drop the manual polyline; the automatic router takes the connector back."""
        part, root = self._page_root(page)
        for sh, _p, _d in self._iter_shapes(root.find(_v("Shapes"))):
            if sh.get("ID") != str(shape_id):
                continue
            for sec in sh.findall(_v("Section")):
                if sec.get("N") == "Geometry":
                    sh.remove(sec)
            self._write_page(part, root)
            return {"ok": True, "shape_id": str(shape_id), "cleared": True}
        raise VsdxError("connector %s not found" % shape_id)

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
                if fl == "inh" and name in style_cells and name in Vsdx._STALE_PRONE:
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

    def _plain_shapes(self, page: int = 1):
        """shapes() without the connector polylines, safe to call from the router."""
        saved = getattr(self, "_no_points", False)
        self._no_points = True
        try:
            return self.shapes(page)
        finally:
            self._no_points = saved

    def page_routes(self, page: int = 1):
        """Automatic connector routes for this page: {connector id: [(x, y), ...]}."""
        cached = getattr(self, "_route_cache", None)
        if cached is not None and cached[0] == page:
            return cached[1], cached[2]
        import route_grammar as _rg
        # shapes() asks drawn_points() for connectors, which asks back for the routes:
        # build the graph from a plain read instead of going through shapes().
        plain = self._plain_shapes(page)
        nodes, edges = {}, []
        for sh in plain:
            if sh["connector"] or sh.get("type") == "Guide":
                continue
            det = self.shape(sh["id"], page)
            rows = []
            for sec in det["sections"].get("Connection", []):
                for row in sec["rows"]:
                    c_ = row["cells"]
                    rows.append((float(c_.get("X") or 0), float(c_.get("Y") or 0),
                                 float(c_.get("DirX") or 0), float(c_.get("DirY") or 0)))
            nodes[sh["id"]] = {"bbox": sh["bbox"], "conn": rows, "angle": sh.get("angle") or 0.0}
        for sh in plain:
            if not sh["connector"]:
                continue
            conns = sorted(
                sh.get("connects") or [],
                key=lambda x: 0 if str(x.get("cell") or "").startswith("Begin") else 1,
            )
            tos = [str(x["to"]) for x in conns]
            if len(tos) == 2 and tos[0] in nodes and tos[1] in nodes and tos[0] != tos[1]:
                edge = {"id": sh["id"], "a": tos[0], "b": tos[1]}
                # Hand the router the points the user actually glued to, so it does
                # not silently pick another side of the box and make a drop land
                # somewhere other than the marker promised.
                try:
                    cells = self.shape(sh["id"], page)["cells"]
                    for idx, conn in enumerate(conns):
                        prefix = "Begin" if str(conn.get("cell") or "").startswith("Begin") else "End"
                        edge["pin_" + ("a" if idx == 0 else "b")] = (
                            float(cells[prefix + "X"]), float(cells[prefix + "Y"]))
                except (KeyError, TypeError, ValueError):
                    pass
                edges.append(edge)
        try:
            routes, issues, self.route_choice = _rg.layout(nodes, edges)
        except Exception as exc:
            routes, issues = {}, [{"code": "router-error", "message": str(exc)}]
        self._route_cache = (page, routes, issues)
        return routes, issues

    def to_svg(self, page: int = 1, show_ids: bool = False, interactive: bool = False,
               background: bool = True) -> str:
        meta = self.pages[page - 1]
        W, H = meta["width"], meta["height"]
        shapes = self.shapes(page)
        # connectors whose two ends coincide; collected while drawing so the panel
        # and validate() can report them instead of showing a broken line
        self.degenerate = []
        view = self.view_box(page)
        out = []
        out.append(
            '<svg xmlns="http://www.w3.org/2000/svg" width="%0.0f" height="%0.0f" '
            'overflow="visible" viewBox="%0.4f %0.4f %0.4f %0.4f" '
            'font-family="Segoe UI, Arial, sans-serif">'
            % (view["w"] * 96, view["h"] * 96, view["x"], view["y"], view["w"], view["h"])
        )
        if background:
            out.append('<rect x="%0.4f" y="%0.4f" width="%0.4f" height="%0.4f" fill="#F4F5F7"/>'
                       % (view["x"], view["y"], view["w"], view["h"]))
            out.append('<rect x="0" y="0" width="%0.3f" height="%0.3f" fill="#FFFFFF" '
                       'stroke="#C9CDD4" stroke-width="0.01"/>' % (W, H))
        else:
            # Transparent sheet: the panel paints the grid behind it, so the page
            # is only an outline.  vector-effect keeps the hairlines crisp at any zoom.
            out.append('<rect x="0" y="0" width="%0.3f" height="%0.3f" fill="none" '
                       'stroke="#9AA3AF" stroke-width="0.012" stroke-dasharray="0.08 0.06" '
                       'vector-effect="non-scaling-stroke"/>' % (W, H))
        # Arrow head marker; one per connector colour (kept small and simple).
        arrow_colors = set()
        for _s in shapes:
            if _s["connector"]:
                _c = self.style(_s["id"], page).get("line") or "#404040"
                if str(self.style(_s["id"], page).get("end_arrow") or "0") != "0":
                    arrow_colors.add(_c)
        if arrow_colors:
            out.append("<defs>")
            for _c in sorted({_hex6(c) or "#404040" for c in arrow_colors}):
                out.append('<marker id="dshv-arrow-%s" viewBox="0 0 10 10" refX="9" refY="5" '
                           'markerWidth="5" markerHeight="5" orient="auto-start-reverse">'
                           '<path d="M 0 0 L 10 5 L 0 10 z" fill="%s"/></marker>' % (_c.lstrip("#"), _c))
            out.append("</defs>")
        by_id = {sh["id"]: sh for sh in shapes}

        def group_matrix(shape):
            """Compose a shape's group ancestors into one SVG matrix (or None).

            A group can rotate, scale (its own Width/Height versus the box its
            children actually occupy) and flip its children.  Nested groups
            compose about each ancestor's centre, so a rotated, resized group
            still lines up with what Visio draws.
            """
            chain, node, seen = [], shape, set()
            while node.get("parent") and node["parent"] not in seen:
                seen.add(node["parent"])
                parent = by_id.get(node["parent"])
                if parent is None:
                    break
                chain.append(parent)
                node = parent
            if not chain:
                return None
            m = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
            for parent in reversed(chain):
                bbox = parent["bbox"]
                ang = math.radians(-(parent.get("angle") or 0.0))
                ca, sa = math.cos(ang), math.sin(ang)
                cx = bbox["x"] + bbox["w"] / 2.0
                cy = H - (bbox["y"] + bbox["h"] / 2.0)
                # Scale: a group wider than the box its children occupy stretches
                # them (Visio rewrites child cells on resize; a file edited by hand
                # or by a generator can leave the two out of step).
                sx = sy = 1.0
                natural = children_box(parent["id"], page)
                if natural and natural[0] > 0.01 and natural[1] > 0.01:
                    # Shrink only: a group box LARGER than its children is usually
                    # padding the author put there on purpose, scaling up would
                    # stretch every child for no reason.
                    ratio_x = bbox["w"] / natural[0] if bbox["w"] > 0.01 else 1.0
                    ratio_y = bbox["h"] / natural[1] if bbox["h"] > 0.01 else 1.0
                    sx = ratio_x if ratio_x < 0.999 else 1.0
                    sy = ratio_y if ratio_y < 0.999 else 1.0
                parent_cells = self.shape(parent["id"], page)["cells"]
                if str(parent_cells.get("FlipX") or "0") not in ("0", ""):
                    sx = -sx
                if str(parent_cells.get("FlipY") or "0") not in ("0", ""):
                    sy = -sy
                # T(c) R S T(-c)
                rot = (ca * sx, sa * sx, -sa * sy, ca * sy,
                       cx - (ca * sx) * cx + (sa * sy) * cy,
                       cy - (sa * sx) * cx - (ca * sy) * cy)
                m = (rot[0] * m[0] + rot[2] * m[1], rot[1] * m[0] + rot[3] * m[1],
                     rot[0] * m[2] + rot[2] * m[3], rot[1] * m[2] + rot[3] * m[3],
                     rot[0] * m[4] + rot[2] * m[5] + rot[4], rot[1] * m[4] + rot[3] * m[5] + rot[5])
            return m

        def children_box(group_id, page_no):
            """Union bbox of a group's direct children, in page inches."""
            xs, ys = [], []
            for child in shapes:
                if child.get("parent") != str(group_id):
                    continue
                bbox = child["bbox"]
                xs.extend([bbox["x"], bbox["x"] + bbox["w"]])
                ys.extend([bbox["y"], bbox["y"] + bbox["h"]])
            if not xs:
                return None
            return (max(xs) - min(xs), max(ys) - min(ys))

        page_routes, route_issues = self.page_routes(page)
        self.route_issues = route_issues
        open_group = (lambda sid: '<g data-shape-id="%s">' % _esc(sid)) if interactive else (lambda sid: "<g>")
        for s in shapes:
            if s["connector"] or s.get("type") == "Guide":
                continue
            group_m = group_matrix(s)
            if group_m:
                out.append(('<g data-shape-id="%s" ' % _esc(s["id"]) if interactive else "<g ")
                           + 'transform="matrix(%0.6f %0.6f %0.6f %0.6f %0.4f %0.4f)">' % group_m)
            # 1-D lines are drawn by their own pass below: their box is zero-height
            # most of the time, which the shape loop skips outright.
            if s.get("line"):
                continue
            bb = s["bbox"]
            if bb["w"] <= 0 or bb["h"] <= 0:
                continue
            x = bb["x"]
            y = H - bb["y"] - bb["h"]
            # Rotation lives in the Angle cell and used to be ignored by the
            # renderer, so a rotated shape in a real drawing came out upright.
            ang = s.get("angle") or 0.0
            if ang:
                _cx = bb["x"] + bb["w"] / 2.0
                _cy = H - (bb["y"] + bb["h"] / 2.0)
                _rot = ' transform="rotate(%0.4f %0.4f %0.4f)"' % (-ang, _cx, _cy)
                out.append('<g data-shape-id="%s"%s>' % (_esc(s["id"]), _rot) if interactive
                           else '<g%s>' % _rot)
            else:
                out.append(open_group(s["id"]))
            st = self.style(s["id"], page)
            cells = self.shape(s["id"], page)["cells"]
            fill = _hex6(st.get("fill")) or "#FFFFFF"
            stroke = _hex6(st.get("line")) or "#404040"
            text_color = _hex6(st.get("text")) or "#1A1A1A"
            weight = st.get("weight_in") or 0.0104
            try:
                fill_op = 1.0 - float(cells.get("FillForegndTrans") or 0.0)
            except (TypeError, ValueError):
                fill_op = 1.0
            fill_op = max(0.0, min(1.0, fill_op))
            foreign = s.get("foreign") or {}
            if foreign.get("kind") == "image" and foreign.get("part") in self.parts:
                data = self.parts[foreign["part"]]
                if len(data) <= 4 * 1024 * 1024:
                    ext = os.path.splitext(foreign["part"])[1].lower()
                    mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                            ".gif": "image/gif", ".bmp": "image/bmp",
                            ".tif": "image/tiff", ".tiff": "image/tiff"}.get(ext, "image/png")
                    out.append('<image x="%0.4f" y="%0.4f" width="%0.4f" height="%0.4f" '
                               'preserveAspectRatio="none" href="data:%s;base64,%s"/>'
                               % (x, y, bb["w"], bb["h"], mime,
                                  base64.b64encode(data).decode("ascii")))
            elif foreign.get("kind") == "ole":
                # Nothing to draw without the original application: show where it
                # sits instead of leaving a silent hole in the preview.
                out.append('<rect x="%0.4f" y="%0.4f" width="%0.4f" height="%0.4f" '
                           'fill="#F4F5F7" stroke="#9AA3AF" stroke-width="0.01" '
                           'stroke-dasharray="0.06 0.04"/>' % (x, y, bb["w"], bb["h"]))
                out.append('<text x="%0.4f" y="%0.4f" font-size="%0.4f" fill="#6B7280" '
                           'text-anchor="middle" dominant-baseline="middle">OLE</text>'
                           % (bb["x"] + bb["w"] / 2.0, H - (bb["y"] + bb["h"] / 2.0),
                              max(0.06, min(0.18, bb["h"] / 4.0))))
            pattern = str(st.get("pattern") or "1")
            # FillPattern > 1 is a legacy hatch (2..8 are line hatches at fixed
            # angles); Visio keeps the two colours in FillForegnd/FillBkgnd.
            pattern_index = 1
            try:
                pattern_index = int(float(str(cells.get("FillPattern") or 1)))
            except (TypeError, ValueError):
                pattern_index = 1
            if pattern_index > 1 and pattern != "0":
                pid = "dshv-pat-%s" % _esc(s["id"])
                back = _hex6(str(cells.get("FillBkgnd") or "")) or "#FFFFFF"
                angle = {2: 0, 3: 90, 4: 45, 5: 135, 6: 0, 7: 90, 8: 45}.get(pattern_index, 45)
                out.append('<defs><pattern id="%s" width="0.08" height="0.08" patternUnits="userSpaceOnUse" '
                           'patternTransform="rotate(%d)"><rect width="0.08" height="0.08" fill="%s"/>'
                           '<line x1="0" y1="0" x2="0" y2="0.08" stroke="%s" stroke-width="0.012"/>'
                           '</pattern></defs>' % (pid, angle, back, fill))
                fill = "url(#%s)" % pid
            gradient = st.get("gradient")
            if gradient and pattern != "0":
                gid = "dshv-grad-%s" % _esc(s["id"])
                ang = math.radians(gradient.get("angle") or 0.0)
                half = 0.5
                x1 = half - half * math.cos(ang)
                y1 = half + half * math.sin(ang)
                x2 = half + half * math.cos(ang)
                y2 = half - half * math.sin(ang)
                out.append('<defs><linearGradient id="%s" x1="%0.3f" y1="%0.3f" x2="%0.3f" y2="%0.3f">'
                           '<stop offset="0" stop-color="%s"/><stop offset="1" stop-color="%s"/>'
                           '</linearGradient></defs>'
                           % (gid, x1, y1, x2, y2, gradient.get("from") or fill,
                              gradient.get("to") or gradient.get("from") or fill))
                fill = "url(#%s)" % gid
            paths = self.geometry_paths(s["id"], page)
            try:
                rounding = max(0.0, float(cells.get("Rounding") or 0.0))
            except (TypeError, ValueError):
                rounding = 0.0

            def _path_d(pts, closed, ox=0.0, oy=0.0):
                if closed and rounding > 1e-6 and len(pts) >= 4:
                    # Deduplicate closing point if identical to first point.
                    ring = pts[:-1] if math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-6 else pts
                    n = len(ring)
                    if n >= 3:
                        k = 0.5522847498
                        cmds = []
                        for i in range(n):
                            p_prev = ring[(i - 1) % n]
                            p_curr = ring[i]
                            p_next = ring[(i + 1) % n]
                            vx1, vy1 = p_prev[0] - p_curr[0], p_prev[1] - p_curr[1]
                            vx2, vy2 = p_next[0] - p_curr[0], p_next[1] - p_curr[1]
                            d1 = math.hypot(vx1, vy1)
                            d2 = math.hypot(vx2, vy2)
                            if d1 < 1e-6 or d2 < 1e-6:
                                sx, sy = p_curr[0] + ox, H - (p_curr[1] + oy)
                                cmds.append(("M %0.4f %0.4f" if i == 0 else "L %0.4f %0.4f") % (sx, sy))
                                continue
                            t = min(rounding, d1 * 0.5, d2 * 0.5)
                            ix = p_curr[0] + vx1 * (t / d1)
                            iy = p_curr[1] + vy1 * (t / d1)
                            ex = p_curr[0] + vx2 * (t / d2)
                            ey = p_curr[1] + vy2 * (t / d2)
                            c1x = ix + (p_curr[0] - ix) * k
                            c1y = iy + (p_curr[1] - iy) * k
                            c2x = ex + (p_curr[0] - ex) * k
                            c2y = ey + (p_curr[1] - ey) * k
                            sx, sy = ix + ox, H - (iy + oy)
                            cmds.append(("M %0.4f %0.4f" if i == 0 else "L %0.4f %0.4f") % (sx, sy))
                            cmds.append("C %0.4f %0.4f %0.4f %0.4f %0.4f %0.4f" % (
                                c1x + ox, H - (c1y + oy),
                                c2x + ox, H - (c2y + oy),
                                ex + ox, H - (ey + oy),
                            ))
                        return " ".join(cmds) + " Z"
                d_str = "M %0.4f %0.4f" % (pts[0][0] + ox, H - (pts[0][1] + oy))
                for px, py in pts[1:]:
                    d_str += " L %0.4f %0.4f" % (px + ox, H - (py + oy))
                if closed:
                    d_str += " Z"
                return d_str
            if paths and pattern == "0":
                out.append('<rect x="%0.3f" y="%0.3f" width="%0.3f" height="%0.3f" fill="transparent" stroke="none"/>'
                           % (x, y, bb["w"], bb["h"]))
            if not paths:
                # Text-only shape: no box of its own, but keep a click target.
                out.append('<rect x="%0.3f" y="%0.3f" width="%0.3f" height="%0.3f" fill="transparent" stroke="none"/>'
                           % (x, y, bb["w"], bb["h"]))
            shadow = st.get("shadow")
            for p in paths:
                if shadow and not p["no_fill"] and pattern != "0":
                    # A cheap, honest drop shadow: the same silhouette, offset and faded.
                    if "ellipse" in p:
                        cx0, cy0, rx, ry = p["ellipse"]
                        out.append('<ellipse cx="%0.4f" cy="%0.4f" rx="%0.4f" ry="%0.4f" fill="%s" '
                                   'fill-opacity="0.30" stroke="none"/>'
                                   % (cx0 + shadow["dx"], H - (cy0 + shadow["dy"]), rx, ry, shadow["color"]))
                    else:
                        sd = _path_d(p["pts"], p.get("closed"), shadow["dx"], shadow["dy"])
                        out.append('<path d="%s" fill="%s" fill-opacity="0.30" stroke="none"/>'
                                   % (sd, shadow["color"]))
                fill_attr = "none" if (p["no_fill"] or pattern == "0") else fill
                if p["no_line"] or weight <= 0:
                    stroke_attr = ' stroke="none"'
                else:
                    stroke_attr = ' stroke="%s" stroke-width="%0.4f"' % (stroke, weight)
                if "ellipse" in p:
                    cx0, cy0, rx, ry = p["ellipse"]
                    out.append('<ellipse cx="%0.4f" cy="%0.4f" rx="%0.4f" ry="%0.4f" fill="%s"%s/>'
                               % (cx0, H - cy0, rx, ry, fill_attr, stroke_attr))
                else:
                    d = _path_d(p["pts"], p.get("closed"))
                    opacity_attr = '' if fill_op >= 1.0 else ' fill-opacity="%0.2f"' % fill_op
                    out.append('<path d="%s" fill="%s"%s%s stroke-linejoin="round"/>'
                               % (d, fill_attr, opacity_attr, stroke_attr))
                    # Thin geometry (lines, connectors, arrows) is hard to hit: add an
                    # invisible 12px stroke that keeps its width at any zoom.
                    thin = (not p.get("closed")) or bb["w"] < 0.35 or bb["h"] < 0.35
                    if thin:
                        out.append('<path d="%s" fill="none" stroke="transparent" stroke-width="12" '
                                   'vector-effect="non-scaling-stroke" pointer-events="stroke"/>' % d)
            if s["text"]:
                info = self.shape(s["id"], page)
                # Paragraph bullets: Visio keeps them as formatting, not as text,
                # so a bulleted list used to render as plain lines.
                bullets = {}
                for sec in (info.get("sections") or {}).get("Paragraph") or []:
                    for row in sec.get("rows") or []:
                        row_cells = row.get("cells") or {}
                        if str(row_cells.get("Bullet") or "0") in ("0", ""):
                            continue
                        try:
                            index = int(row.get("row") or 0)
                        except (TypeError, ValueError):
                            index = 0
                        bullets[index] = str(row_cells.get("BulletStr") or "\u2022")
                raw_lines = []
                for index, line in enumerate(s["text"].split("\n")[:8]):
                    mark = bullets.get(index)
                    raw_lines.append((mark + " " + line).strip() if mark else line)
                cells = info["cells"]
                # TextDirection 1/2 = Visio's vertical text box: it wraps on the
                # box height and each line is rotated around its anchor.
                vertical = str(cells.get("TextDirection") or "0") not in ("0", "")
                tb = {}
                for sec in (info.get("sections") or {}).get("TextBlock") or []:
                    tb.update(sec.get("cells") or {})

                def tnum(name, default):
                    try:
                        raw = tb.get(name)
                        return float(raw) if raw not in (None, "") else default
                    except (TypeError, ValueError):
                        return default

                # Visio's default text block margins are 4pt (0.0556in).  Ignoring
                # them let a long caption bleed out of its shape; honouring them is
                # also what makes the wrap points land where Visio puts them.
                lm = max(0.0, tnum("LeftMargin", 0.0556))
                rm = max(0.0, tnum("RightMargin", 0.0556))
                tm = max(0.0, tnum("TopMargin", 0.0556))
                bm = max(0.0, tnum("BottomMargin", 0.0556))
                valign = int(tnum("VerticalAlign", 1))
                try:
                    tw = float(cells.get("TxtWidth") or 0) or bb["w"]
                except (TypeError, ValueError):
                    tw = bb["w"]
                tw = max(0.25, min(tw, bb["w"]) - lm - rm)
                if vertical:
                    # A vertical text box runs down the shape: the line budget is
                    # the box HEIGHT, otherwise a tall label wraps after 4 letters.
                    run_len = min(float(cells.get("TxtHeight") or 0) or bb["h"], bb["h"])
                    tw = max(0.25, run_len - tm - bm)
                font_pt = st.get("font_pt")
                fs = (font_pt / 72.0) if font_pt else max(0.06, min(0.22, bb["h"] / (len(raw_lines) + 1.6)))
                em = max(_text_em(ln) for ln in raw_lines) or 1.0
                # Visio keeps the point size and wraps; only shapes we generated
                # ourselves (no TextBlock) shrink to fit, because their font size
                # is an auto-fit guess rather than a real cell value.
                if not tb and fs * em > tw:
                    fs = tw / em
                # Soft-wrap to the text box, the way Visio does.  Without this a long
                # caption runs straight out of its shape (and pushes lines off-centre).
                lines = []
                budget = max(1.0, (tw * 0.94) / fs)
                for raw in raw_lines:
                    if _text_em(raw) <= budget or not raw:
                        lines.append(raw)
                        continue
                    # Latin text breaks at spaces; a token wider than the line (or a
                    # CJK run, which has no spaces) falls back to per-character.
                    line = ""
                    for word in re.findall(r"\S+\s*", raw):
                        if _text_em(line + word) <= budget:
                            line += word
                            continue
                        if line.strip():
                            lines.append(line.rstrip())
                            line = ""
                        if _text_em(word) <= budget:
                            line = word
                            continue
                        piece = ""
                        for ch in word:
                            if _text_em(piece + ch) > budget and piece:
                                lines.append(piece)
                                piece = ch
                            else:
                                piece += ch
                        line = piece
                    if line.strip():
                        lines.append(line.rstrip())
                lines = lines[:10]
                if len(lines) != len(raw_lines):
                    fs = min(fs, max(0.05, (bb["h"] * 0.86) / (len(lines) * 1.35)))
                # Text anchor: master instances inherit TxtPin* in master units,
                # which lands outside a resized instance -> centre on the box.
                is_master = bool(s.get("master") or cells.get("Master"))
                try:
                    if is_master or cells.get("TxtPinX") is None:
                        tx = bb["x"] + bb["w"] / 2.0
                    else:
                        tx = float(cells["TxtPinX"]) + float(cells.get("PinX") or 0) - float(cells.get("LocPinX") or 0)
                    if is_master or cells.get("TxtPinY") is None:
                        ty = bb["y"] + bb["h"] / 2.0
                    else:
                        ty = float(cells["TxtPinY"]) + float(cells.get("PinY") or 0) - float(cells.get("LocPinY") or 0)
                except (KeyError, TypeError, ValueError):
                    tx, ty = bb["x"] + bb["w"] / 2, bb["y"] + bb["h"] / 2
                if vertical:
                    # A vertical text box is centred on the box and the run rotates
                    # about that point (TxtPin* would put it beside the shape).
                    tx, ty = bb["x"] + bb["w"] / 2.0, bb["y"] + bb["h"] / 2.0
                # VerticalAlign: 0 top, 1 middle, 2 bottom (Visio default is middle).
                block_h = len(lines) * fs * 1.35
                top_edge = bb["y"] + bb["h"] - tm
                if valign == 0:
                    ty = top_edge - block_h / 2.0
                elif valign == 2:
                    ty = bb["y"] + bm + block_h / 2.0
                else:
                    ty = (top_edge + bb["y"] + bm) / 2.0
                try:
                    bkgnd = int(float(cells.get("TextBkgnd") or 0))
                except (TypeError, ValueError):
                    bkgnd = 0
                if bkgnd != 0:
                    _bg = st.get("text_bkgnd") or "#FFFFFF"
                    _bh = len(lines) * fs * 1.35 + fs * 0.4
                    out.append('<rect x="%0.4f" y="%0.4f" width="%0.4f" height="%0.4f" fill="%s"/>'
                               % (tx - tw / 2.0, H - ty - _bh / 2.0, tw, _bh, _bg))
                runs = self.text_runs(s["id"], page) or []
                for i, ln in enumerate(lines):
                    fill = text_color
                    for run_text, run_color in runs:
                        if run_text.strip() and run_text.strip() == ln.strip() and run_color:
                            fill = run_color
                            break
                    y_line = H - ty + (i - (len(lines) - 1) / 2.0) * fs * 1.35
                    rot = (' transform="rotate(90 %0.4f %0.4f)"' % (tx, H - ty)) if vertical else ''
                    out.append('<text x="%0.4f" y="%0.4f" font-size="%0.4f" fill="%s" text-anchor="middle" dominant-baseline="middle"%s>%s</text>'
                               % (tx, y_line, fs, fill, rot, _esc(ln[:120])))
            if show_ids:
                out.append('<text x="%0.3f" y="%0.3f" font-size="0.09" fill="#C0392B" text-anchor="start">#%s</text>'
                           % (x, y - 0.03, s["id"]))
            out.append("</g>")
            if group_m:
                out.append("</g>")
        _shape_out = out
        out = []
        for s in shapes:
            if not s.get("line"):
                continue
            det = self.shape(s["id"], page)
            c = det["cells"]
            try:
                x1, y1 = float(c["BeginX"]), float(c["BeginY"])
                x2, y2 = float(c["EndX"]), float(c["EndY"])
            except (KeyError, TypeError, ValueError):
                continue
            cst = self.style(s["id"], page)
            line_color = cst.get("line") or "#404040"
            raw_width = cst.get("weight_in") or 0.0
            width_attr = ('stroke-width="1" vector-effect="non-scaling-stroke"'
                          if raw_width < 0.007 else 'stroke-width="%0.4f"' % raw_width)
            arrow_on = str(cst.get("end_arrow") or "0") != "0"
            marker = 'url(#dshv-arrow-%s)' % line_color.lstrip("#") if arrow_on else "none"
            out.append(open_group(s["id"]))
            ends = "%0.4f %0.4f %0.4f %0.4f" % (x1, H - y1, x2, H - y2)
            out.append('<line x1="%0.4f" y1="%0.4f" x2="%0.4f" y2="%0.4f" '
                       'stroke="%s" %s marker-end="%s" stroke-linecap="round"/>'
                       % (x1, H - y1, x2, H - y2, line_color, width_attr, marker))
            # fat invisible target: a hairline is almost impossible to click
            out.append('<line x1="%0.4f" y1="%0.4f" x2="%0.4f" y2="%0.4f" '
                       'stroke="transparent" stroke-width="12" '
                       'vector-effect="non-scaling-stroke" pointer-events="stroke"/>'
                       % (x1, H - y1, x2, H - y2))
            out.append("</g>")
        _line_out = out
        out = []
        _drawn_routes = []
        for s in shapes:
            if not s["connector"]:
                continue
            det = self.shape(s["id"], page)
            c = det["cells"]
            try:
                x1, y1 = float(c["BeginX"]), float(c["BeginY"])
                x2, y2 = float(c["EndX"]), float(c["EndY"])
            except (KeyError, TypeError, ValueError):
                continue
            cst = self.style(s["id"], page)
            line_color = cst.get("line") or "#404040"
            # A connector's own weight is often a hairline (0.0002in), which is
            # sub-pixel on screen; keep it visible but thin.
            raw_width = cst.get("weight_in") or 0.0
            # Keep the stored weight.  Vision treats a hairline as 1 screen pixel, so
            # do the same instead of pretending the file says 0.75pt.
            width_attr = ('stroke-width="1" vector-effect="non-scaling-stroke"'
                          if raw_width < 0.007 else 'stroke-width="%0.4f"' % raw_width)
            end_on = str(cst.get("end_arrow") or "0") != "0"
            begin_on = str(cst.get("begin_arrow") or "0") != "0"
            marker = 'url(#dshv-arrow-%s)' % line_color.lstrip("#") if end_on else "none"
            marker_start = 'url(#dshv-arrow-%s)' % line_color.lstrip("#") if begin_on else "none"
            out.append(open_group(s["id"]))
            # Draw exactly the polyline the panel shows: drawn_points() already
            # prefers a hand-drawn route, falls back to the router, and drops
            # duplicate and micro-step points.  Rendering raw Geometry here is what
            # turned a 0.017in router step into a visible kink at high zoom.
            pts_ = self.drawn_points(s["id"], page)
            distinct = (len(pts_) >= 2
                        and (abs(pts_[0][0] - pts_[-1][0]) > 1e-4
                             or abs(pts_[0][1] - pts_[-1][1]) > 1e-4))
            if distinct:
                d = _path_with_jumps(pts_, _drawn_routes, H)
                _drawn_routes.append(pts_)
                # LinePattern 2 = dashed: a rework / return link in a process map.
                _dash = ' stroke-dasharray="0.24 0.15"' if str(cst.get('pattern') or '1') == '2' else ''
                out.append('<path d="%s" fill="none" stroke="%s" %s%s marker-start="%s" '
                       'marker-end="%s" stroke-linejoin="round"/>'
                       % (d, line_color, width_attr, _dash, marker_start, marker))
            else:
                # Both ends coincide: there is no line to draw.  A zero-length path
                # still paints its arrow head, which looks like a line that broke off
                # in mid-air and cannot be grabbed.  Mark the spot instead, and keep
                # a click target so the connector can still be selected and deleted.
                px, py = (pts_[0] if pts_ else (x1, y1))
                d = "M %0.4f %0.4f L %0.4f %0.4f" % (px, H - py, px, H - py)
                out.append('<circle cx="%0.4f" cy="%0.4f" r="0.075" fill="none" '
                           'stroke="#E5484D" stroke-width="2" '
                           'vector-effect="non-scaling-stroke" '
                           'stroke-dasharray="3 2"/>'
                           % (px, H - py))
                self.degenerate.append(s["id"])
            # fat, invisible target so a 0.01in line can be clicked
            out.append('<path d="%s" fill="none" stroke="transparent" stroke-width="12" '
                       'vector-effect="non-scaling-stroke" pointer-events="stroke"/>' % d)
            if s["text"]:
                mx, my = (x1 + x2) / 2.0, H - (y1 + y2) / 2.0
                # Trust the text pin unconditionally: move_label writes TxtPin*
                # and the UI drag must actually move the label.  The old 0.3in
                # guard snapped every deliberately repositioned label back to the
                # middle of the line, which read as 'the text cannot be moved'.
                if c.get("TxtPinX") is not None and c.get("TxtPinY") is not None:
                    try:
                        ox = float(c["TxtPinX"]) - float(c.get("LocPinX") or 0)
                        oy = float(c["TxtPinY"]) - float(c.get("LocPinY") or 0)
                        mx = float(c.get("PinX") or 0) + ox
                        my = H - (float(c.get("PinY") or 0) + oy)
                    except (TypeError, ValueError):
                        pass
                label = [ln for ln in s["text"].split("\n") if ln.strip()][:4]
                runs = self.text_runs(s["id"], page) or []
                for i, ln in enumerate(label):
                    fill = cst.get("text") or "#1A1A1A"
                    for run_text, run_color in runs:
                        if run_text.strip() and run_text.strip() == ln.strip() and run_color:
                            fill = run_color
                            break
                    out.append('<text x="%0.3f" y="%0.3f" font-size="0.08" fill="%s" text-anchor="middle">%s</text>'
                               % (mx, my + (i - (len(label) - 1) / 2.0) * 0.105, fill, _esc(ln[:60])))
            out.append("</g>")
        out.append("</svg>")
        _k = 0
        while _k < len(_shape_out) and not _shape_out[_k].startswith('<g'):
            _k += 1
        _close = [c for c in out if c.strip() == '</svg>']
        _conn = [c for c in out if c.strip() != '</svg>']
        # A line has no fill, so it must sit above the shapes: drawn underneath it
        # would simply disappear behind a white box.
        # Shapes first, then connectors ON TOP of them.  Putting _conn before
        # _shape_out made opaque lane bands and node boxes cover every arrow - a
        # generated swimlane diagram looked like it had no connectors at all.
        out = _shape_out[:_k] + _shape_out[_k:] + _conn + _line_out + _close
        return "\n".join(out)

    def save_svg(self, out_path: str, page: int = 1, show_ids: bool = False) -> str:
        svg = self.to_svg(page, show_ids)
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(svg)
        return out_path

    # -------------------------------------------------------------------- save
    def _prune_backups(self, keep: int = 20):
        _prune_backups_for(self.path, keep)

    LENGTH_UNITS = ("MM", "CM", "M", "PT", "IN", "FT")

    def normalize_units(self):
        """Rewrite mixed-unit cells into Visio internal units (inches, no U).

        Generators often write inch values while labelling them U="MM"/U="PT",
        or write a line weight in points. Visio honours U, so the drawing then
        opens with a tiny page, invisible text or 70x too thick lines. Here the
        values are converted into inches and the misleading U attribute is
        dropped, so Visio and the preview agree.
        """
        changed = 0
        page_cells = ("PageWidth", "PageHeight", "PageScale", "DrawingScale",
                      "LineToNodeX", "LineToNodeY", "LineToLineX", "LineToLineY",
                      "PageLeftMargin", "PageRightMargin", "PageTopMargin", "PageBottomMargin")
        pages_part = "visio/pages/pages.xml"
        root = self._xml(pages_part)
        for cell in root.iter(_v("Cell")):
            unit = str(cell.get("U") or "").upper()
            if not unit or cell.get("N") not in page_cells:
                continue
            try:
                float(cell.get("V"))
            except (TypeError, ValueError):
                continue
            # The values are already inches; the U label is what misleads Visio.
            cell.attrib.pop("U", None)
            changed += 1
        self.parts[pages_part] = _tostring(root)
        self._dirty.add(pages_part)
        self._pages = None

        for part in [n for n in self.order if n.startswith("visio/pages/page") and n.endswith(".xml")]:
            root = self._xml(part)
            touched = 0
            for cell in root.iter(_v("Cell")):
                unit = str(cell.get("U") or "").upper()
                if not unit:
                    continue
                name = cell.get("N")
                try:
                    v = float(cell.get("V"))
                except (TypeError, ValueError):
                    continue
                if name == "LineWeight":
                    # weights are written in points; Visio stores inches
                    cell.set("V", _fmt(v / 72.0 if unit == "PT" else _to_inches(v, unit)))
                elif unit in self.LENGTH_UNITS:
                    # everything else is already inches (only the label is wrong)
                    pass
                else:
                    continue
                cell.attrib.pop("U", None)
                touched += 1
            if touched:
                self.parts[part] = _tostring(root)
                self._xmlcache[part] = root
                self._dirty.add(part)
                changed += touched
        self._serial += 1
        self._smap = None
        return {"cells": changed}

    def save(self, out_path: str = None, backup: bool = True, keep_backups: int = 20) -> str:
        out_path = os.path.abspath(out_path or self.path)
        if backup and out_path == self.path:
            backup_file(self.path, keep_backups)
        tmp = out_path + ".tmp"
        try:
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
                for name in self.order:
                    z.writestr(name, self.parts[name])
                for name, data in self.parts.items():
                    if name not in self.order:
                        z.writestr(name, data)
            _replace_with_retry(tmp, out_path)
        except BaseException:
            # A failed save (read-only target, a file lock) must not leave a
            # half-written <drawing>.vsdx.tmp next to the drawing forever.
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
        self._serial += 1
        self._smap = None
        return out_path

    # ------------------------------------------------------------------ reports
    def info(self):
        return {
            "path": self.path,
            "pages": [{"index": p["index"], "name": p["name"], "width_in": p["width"], "height_in": p["height"]} for p in self.pages],
            "masters": list(self.masters().values()),
            "parts": len(self.parts),
        }

    def text_dump(self) -> str:
        lines = ["# %s" % os.path.basename(self.path)]
        for p in self.pages:
            lines.append("\n## %s (page %d, %.2f x %.2f in)" % (p["name"], p["index"], p["width"], p["height"]))
            for s in self.shapes(p["index"]):
                if s["depth"] > 0:
                    continue
                t = s["text"].replace("\n", " / ")
                bb = s["bbox"]
                lines.append("- #%s %s%s [%s] %.2f,%.2f %.2fx%.2f%s" % (
                    s["id"],
                    ("<%s> " % s["master"]) if s["master"] else "",
                    ("(%s) " % s["type"]) if s["type"] != "Shape" else "",
                    t,
                    bb["x"], bb["y"], bb["w"], bb["h"],
                    " -> %s" % ",".join(c["to"] for c in s["connects"]) if s["connects"] else "",
                ))
        return "\n".join(lines)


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


def _port(box, side):
    x, y, w, h = box["x"], box["y"], box["w"], box["h"]
    return {"L": (x, y + h / 2.0), "R": (x + w, y + h / 2.0),
            "T": (x + w / 2.0, y + h), "B": (x + w / 2.0, y)}[side]


def _facing(A, B):
    acx, acy = A["x"] + A["w"] / 2.0, A["y"] + A["h"] / 2.0
    bcx, bcy = B["x"] + B["w"] / 2.0, B["y"] + B["h"] / 2.0
    if abs(bcx - acx) >= abs(bcy - acy):
        return ("R", "L") if bcx > acx else ("L", "R")
    return ("T", "B") if bcy > acy else ("B", "T")


def _pick_side(A, B, taken):
    first, _ = _facing(A, B)
    for side in [first] + [s for s in ("R", "B", "L", "T") if s != first]:
        if side not in taken:
            return side
    return first


def _ortho(A, B, sa, sb, gap=0.28):
    ax, ay = _port(A, sa)
    bx, by = _port(B, sb)
    a_h, b_h = sa in ("L", "R"), sb in ("L", "R")
    if a_h and b_h:
        if sa == sb:
            xo = max(ax, bx) + gap if sa == "R" else min(ax, bx) - gap
            return [(ax, ay), (xo, ay), (xo, by), (bx, by)]
        mid = (ax + bx) / 2.0
        return [(ax, ay), (mid, ay), (mid, by), (bx, by)]
    if (not a_h) and (not b_h):
        if sa == sb:
            yo = max(ay, by) + gap if sa == "T" else min(ay, by) - gap
            return [(ax, ay), (ax, yo), (bx, yo), (bx, by)]
        mid = (ay + by) / 2.0
        return [(ax, ay), (ax, mid), (bx, mid), (bx, by)]
    if a_h:
        return [(ax, ay), (bx, ay), (bx, by)]
    return [(ax, ay), (ax, by), (bx, by)]


def route_page(shapes):
    # The ink box (geometry) beats the cell box: a master instance can draw its
    # outline inside the box it was given, and a line would stop short of the tip.
    boxes = {s["id"]: (s.get("ink") or s["bbox"]) for s in shapes
             if not s["connector"] and s["type"] != "Guide"}
    claimed = {sid: set() for sid in boxes}
    routes = {}
    for c in shapes:
        if not c["connector"]:
            continue
        tos = [str(x["to"]) for x in (c.get("connects") or [])]
        if len(tos) != 2 or tos[0] not in boxes or tos[1] not in boxes:
            continue
        a, b = tos
        sa = _pick_side(boxes[a], boxes[b], claimed[a])
        sb = _pick_side(boxes[b], boxes[a], claimed[b])
        claimed[a].add(sa)
        claimed[b].add(sb)
        routes[c["id"]] = _ortho(boxes[a], boxes[b], sa, sb)
    return routes


def _path_with_jumps(pts, others, flip, radius=0.07):
    """Path string for a connector, hopping over lines it crosses.

    Points are in sheet coordinates (y up); flip converts to SVG.  Only
    right-angle crossings hop - the Visio line-jump convention.
    """
    def svg(p):
        return (p[0], flip - p[1])

    d = "M %0.4f %0.4f" % svg(pts[0])
    for (a, b) in zip(pts, pts[1:]):
        (x1, y1), (x2, y2) = a, b
        horizontal = abs(y1 - y2) < 1e-9
        vertical = abs(x1 - x2) < 1e-9
        cuts = []
        if horizontal or vertical:
            for other in others:
                for (oa, ob) in zip(other, other[1:]):
                    (ox1, oy1), (ox2, oy2) = oa, ob
                    if horizontal and abs(ox1 - ox2) < 1e-9:
                        if min(x1, x2) < ox1 < max(x1, x2) and min(oy1, oy2) < y1 < max(oy1, oy2):
                            cuts.append(ox1)
                    elif vertical and abs(oy1 - oy2) < 1e-9:
                        if min(y1, y2) < oy1 < max(y1, y2) and min(ox1, ox2) < x1 < max(ox1, ox2):
                            cuts.append(oy1)
        forward = (x2 > x1) if horizontal else (y2 > y1)
        cuts.sort(reverse=not forward)
        for cut in cuts:
            if horizontal:
                step = radius if x2 > x1 else -radius
                d += " L %0.4f %0.4f" % svg((cut - step, y1))
                mid = svg((cut, y1))
                d += " Q %0.4f %0.4f %0.4f %0.4f" % (mid[0], mid[1] - radius * 1.6,
                                                     svg((cut + step, y1))[0], svg((cut + step, y1))[1])
            else:
                step = radius if y2 > y1 else -radius
                d += " L %0.4f %0.4f" % svg((x1, cut - step))
                mid = svg((x1, cut))
                d += " Q %0.4f %0.4f %0.4f %0.4f" % (mid[0] - radius * 1.6, mid[1],
                                                     svg((x1, cut + step))[0], svg((x1, cut + step))[1])
        d += " L %0.4f %0.4f" % svg(b)
    return d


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


def _replace_with_retry(source: str, target: str, attempts: int = 6) -> None:
    """os.replace, retried: on Windows an AV scanner or Explorer can hold the
    target for a moment and the rename fails with WinError 5/32."""
    for attempt in range(attempts):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(0.02 * (attempt + 1))


def _tostring(root) -> bytes:
    return b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n' + ET.tostring(root, encoding="utf-8")
