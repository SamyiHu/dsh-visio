"""vsdx_core - dependency-free reader / editor / preview renderer for Visio .vsdx.

Only the Python standard library is used. A .vsdx is an OPC (zip) package; this module
keeps every part in memory, edits only the parts it needs to, and writes a new package.

Domain methods live in focused mixins (vsdx_edit, vsdx_routing, vsdx_style, vsdx_svg)
and shared XML helpers (vsdx_xml) while Vsdx remains the single public entry point.
"""
from __future__ import annotations

import math
import os
import shutil
import time
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

from vsdx_xml import (  # noqa: F401 - re-exported for callers & tests
    NS_PR, NS_R, NS_V, R, V, VsdxError,
    _cell, _cellv, _esc, _f, _fmt, _hex6, _rgb, _set_shape_text,
    _shape_text, _text_em, _to_inches, _u, _v, xml_safe,
)
from vsdx_edit import VsdxEditMixin
from vsdx_routing import VsdxRoutingMixin, _path_with_jumps, route_page  # noqa: F401
from vsdx_style import VsdxStyleMixin
from vsdx_svg import VsdxSvgMixin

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



class Vsdx(VsdxEditMixin, VsdxRoutingMixin, VsdxStyleMixin, VsdxSvgMixin):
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
            # Per MS-VSDX, Cell V is already stored in internal inches; U="MM" is
            # only the display unit. Dividing by 25.4 shrunk metric A4 pages 25.4x.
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
