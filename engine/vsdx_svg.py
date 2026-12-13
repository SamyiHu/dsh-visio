"""Interactive and export SVG renderer for Vsdx pages."""
from __future__ import annotations

import base64
import math
import os
import re

from vsdx_routing import _path_with_jumps
from vsdx_xml import _esc, _hex6, _text_em


class VsdxSvgMixin:
    """SVG rendering methods mixed into Vsdx."""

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

        def _mat_mul(a, b):
            return (a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1],
                    a[0] * b[2] + a[2] * b[3], a[1] * b[2] + a[3] * b[3],
                    a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5])

        def children_bounds(group_id):
            """Union bounds (min_x, min_y, max_x, max_y) of a group's direct children."""
            xs, ys = [], []
            for child in shapes:
                if child.get("parent") != str(group_id):
                    continue
                bbox = child["bbox"]
                xs.extend([bbox["x"], bbox["x"] + bbox["w"]])
                ys.extend([bbox["y"], bbox["y"] + bbox["h"]])
            if not xs:
                return None
            return (min(xs), min(ys), max(xs), max(ys))

        def group_matrix(shape):
            """Compose a shape's group ancestors into one SVG matrix (or None).

            Real Visio stores grouped children in their parent group's local
            coordinate system (0..parent.Width, 0..parent.Height), so each local
            ancestor contributes a translation T(parent.x, -parent.y) in SVG space
            before rotation, scale and flip about the parent's centre.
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
            for parent in chain:
                bbox = parent["bbox"]
                bounds = children_bounds(parent["id"])
                if bounds is not None:
                    ucx = (bounds[0] + bounds[2]) / 2.0
                    ucy = (bounds[1] + bounds[3]) / 2.0
                    dist_local = math.hypot(ucx - bbox["w"] / 2.0, ucy - bbox["h"] / 2.0)
                    dist_page = math.hypot(ucx - (bbox["x"] + bbox["w"] / 2.0),
                                           ucy - (bbox["y"] + bbox["h"] / 2.0))
                    if dist_local < dist_page - 1e-6:
                        m = _mat_mul((1.0, 0.0, 0.0, 1.0, bbox["x"], -bbox["y"]), m)
                ang = math.radians(-(parent.get("angle") or 0.0))
                ca, sa = math.cos(ang), math.sin(ang)
                cx = bbox["x"] + bbox["w"] / 2.0
                cy = H - (bbox["y"] + bbox["h"] / 2.0)
                # Scale: a group wider than the box its children occupy stretches
                # them (Visio rewrites child cells on resize; a file edited by hand
                # or by a generator can leave the two out of step).
                sx = sy = 1.0
                if bounds is not None:
                    nat_w = bounds[2] - bounds[0]
                    nat_h = bounds[3] - bounds[1]
                    if nat_w > 0.01 and nat_h > 0.01:
                        # Shrink only: a group box LARGER than its children is usually
                        # padding the author put there on purpose, scaling up would
                        # stretch every child for no reason.
                        ratio_x = bbox["w"] / nat_w if bbox["w"] > 0.01 else 1.0
                        ratio_y = bbox["h"] / nat_h if bbox["h"] > 0.01 else 1.0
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
                m = _mat_mul(rot, m)
            return m

        page_routes, route_issues = self.page_routes(page)
        self.route_issues = route_issues
        open_group = (lambda sid: '<g data-shape-id="%s">' % _esc(sid)) if interactive else (lambda sid: "<g>")
        for s in shapes:
            if s["connector"] or s.get("type") == "Guide":
                continue
            # 1-D lines are drawn by their own pass below: their box is zero-height
            # most of the time, which the shape loop skips outright.
            if s.get("line"):
                continue
            bb = s["bbox"]
            if bb["w"] <= 0 or bb["h"] <= 0:
                continue
            group_m = group_matrix(s)
            if group_m:
                out.append(('<g data-shape-id="%s" ' % _esc(s["id"]) if interactive else "<g ")
                           + 'transform="matrix(%0.6f %0.6f %0.6f %0.6f %0.4f %0.4f)">' % group_m)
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
