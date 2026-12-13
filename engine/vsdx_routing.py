"""Connector wiring, orthogonal routing, endpoint/segment editing and line jumps for Vsdx."""
from __future__ import annotations

import copy
import xml.etree.ElementTree as ET

from vsdx_xml import VsdxError, _cell, _cellv, _set_shape_text, _v


class VsdxRoutingMixin:
    """Connector routing and manipulation methods mixed into Vsdx."""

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
