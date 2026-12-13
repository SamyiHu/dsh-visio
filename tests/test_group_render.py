#!/usr/bin/env python
"""Group children: a group must preview as a group, including its rotation.

Visio stores grouped shapes as child <Shape> elements inside the group's own
<Shapes>; the preview used to skip every child (depth > 0), so a grouped diagram
came out empty. These tests build a group by hand, render it, and check that the
children are painted and that the group angle really rotates them.

Run:  python tests/test_group_render.py
"""
from __future__ import annotations

import os
import shutil
import sys
import unittest
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.join(os.path.dirname(HERE), "engine")
OUT = os.path.join(HERE, "_out")
sys.path.insert(0, ENGINE)

import blank_doc  # noqa: E402
import svg_raster  # noqa: E402
from vsdx_core import Vsdx, _v  # noqa: E402


def _cell(shape, name, value):
    cell = ET.SubElement(shape, _v("Cell"))
    cell.set("N", name)
    cell.set("V", str(value))


def _square(shape_id, cx, cy, size, fill):
    shape = ET.Element(_v("Shape"))
    shape.set("ID", str(shape_id))
    shape.set("Type", "Shape")
    shape.set("NameU", "Sheet.%d" % shape_id)
    _cell(shape, "PinX", cx)
    _cell(shape, "PinY", cy)
    _cell(shape, "Width", size)
    _cell(shape, "Height", size)
    _cell(shape, "LocPinX", size / 2.0)
    _cell(shape, "LocPinY", size / 2.0)
    _cell(shape, "FillForegnd", fill)
    _cell(shape, "LineColor", "#355694")
    _cell(shape, "LineWeight", 0.012)
    sec = ET.SubElement(shape, _v("Section"))
    sec.set("N", "Geometry")
    sec.set("IX", "0")
    # Geometry rows are shape-local (0..size); the renderer adds the pin offset.
    corners = [(0, 0), (size, 0), (size, size), (0, size), (0, 0)]
    for index, (x, y) in enumerate(corners):
        row = ET.SubElement(sec, _v("Row"))
        row.set("T", "MoveTo" if index == 0 else "LineTo")
        row.set("IX", str(index))
        _cell(row, "X", round(x, 4))
        _cell(row, "Y", round(y, 4))
    return shape


def add_group(doc, angle, width=None, height=None, flipx=None, flipy=None):
    part, root = doc._page_root(1)
    shapes = root.find(_v("Shapes"))
    group = ET.SubElement(shapes, _v("Shape"))
    group.set("ID", "900")
    group.set("Type", "Group")
    group.set("NameU", "Group.900")
    _cell(group, "PinX", 4.0)
    _cell(group, "PinY", 3.0)
    _cell(group, "Width", width if width is not None else 2.0)
    _cell(group, "Height", height if height is not None else 2.0)
    _cell(group, "LocPinX", 1.0)
    _cell(group, "LocPinY", 1.0)
    _cell(group, "Angle", angle)
    if flipx is not None:
        _cell(group, "FlipX", flipx)
    if flipy is not None:
        _cell(group, "FlipY", flipy)
    inner = ET.SubElement(group, _v("Shapes"))
    inner.append(_square(901, 3.3, 3.0, 0.8, "#FFE7C7"))
    inner.append(_square(902, 4.7, 3.0, 0.8, "#DDEBFF"))
    doc._write_page(part, root)


class GroupRenderTests(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(OUT, ignore_errors=True)
        os.makedirs(OUT, exist_ok=True)

    def _doc(self, angle, **options):
        path = os.path.join(OUT, "group-%s-%s.vsdx" % (angle, "-".join(str(v) for v in options.values())))
        blank_doc.create(path, 8.5, 5.5)
        doc = Vsdx(path)
        add_group(doc, angle, **options)
        doc.save()
        return Vsdx(path)

    def test_children_are_reported_with_depth(self):
        doc = self._doc(0)
        kids = [s for s in doc.shapes(1) if s["parent"] == "900"]
        self.assertEqual(len(kids), 2, "group children are missing from the model")
        self.assertTrue(all(k["depth"] == 1 for k in kids))

    def test_svg_paints_children_and_the_group_matrix(self):
        svg = self._doc(30).to_svg(1, interactive=False)
        self.assertIn("matrix(", svg, "a rotated group should emit a transform")
        self.assertIn('fill="#FFE7C7"', svg, "child fill missing from the SVG")
        self.assertIn('fill="#DDEBFF"', svg, "second child fill missing from the SVG")

    def test_resizing_the_group_scales_its_children(self):
        """A group wider than the box its children occupy stretches them."""
        import re as _re
        svg = self._doc(0, width=1.2).to_svg(1, interactive=False)
        matrices = [tuple(float(v) for v in m.groups())
                    for m in _re.finditer(r"matrix\(([-\d.]+) ([-\d.]+) ([-\d.]+) ([-\d.]+) ([-\.\d]+) ([-\.\d]+)\)", svg)]
        self.assertTrue(matrices, "a resized group should emit a matrix")
        # children span 2.2in; a 1.2in group shrinks them by ~0.55
        self.assertTrue(any(abs(abs(m[0]) - 1.2 / 2.2) < 0.05 for m in matrices),
                        "group scale is not applied: %r" % (matrices,))

    def test_flipped_group_mirrors_its_children(self):
        import re as _re
        svg = self._doc(0, flipx=1).to_svg(1, interactive=False)
        matrices = [tuple(float(v) for v in m.groups())
                    for m in _re.finditer(r"matrix\(([-\d.]+) ([-\d.]+) ([-\d.]+) ([-\d.]+) ([-\.\d]+) ([-\.\d]+)\)", svg)]
        self.assertTrue(any(m[0] < -0.5 for m in matrices), "FlipX did not mirror the group: %r" % (matrices,))

    def test_rotation_changes_the_picture(self):
        flat = svg_raster.rasterize(self._doc(0).to_svg(1, interactive=False), scale=96)
        turned = svg_raster.rasterize(self._doc(30).to_svg(1, interactive=False), scale=96)
        self.assertEqual(flat.size, turned.size)
        diff = 0
        fdata, tdata = flat.tobytes(), turned.tobytes()
        for i in range(0, len(fdata), 3):
            if abs(fdata[i] - tdata[i]) > 40 or abs(fdata[i + 1] - tdata[i + 1]) > 40:
                diff += 1
        self.assertGreater(diff, 400, "rotating the group by 30 degrees changed almost nothing")
        # the child fill must survive the rotation
        colours = {turned.getpixel((x, y)) for x in range(0, turned.width, 3) for y in range(0, turned.height, 3)}
        self.assertIn((255, 231, 199), colours, "child fill vanished once the group was rotated")

    def test_zero_height_group_child_does_not_leave_unclosed_g(self):
        """Real Visio groups often hold 0-height helper children; SVG XML must stay balanced."""
        path = os.path.join(OUT, "group-zero-child.vsdx")
        blank_doc.create(path, 8.5, 5.5)
        doc = Vsdx(path)
        add_group(doc, 0)
        part, root = doc._page_root(1)
        group = next(el for el in root.iter(_v("Shape")) if el.get("ID") == "900")
        inner = group.find(_v("Shapes"))
        helper = ET.SubElement(inner, _v("Shape"))
        helper.set("ID", "903")
        helper.set("Type", "Shape")
        helper.set("NameU", "Sheet.903")
        _cell(helper, "PinX", 1.0)
        _cell(helper, "PinY", 1.0)
        _cell(helper, "Width", 1.0)
        _cell(helper, "Height", 0.0)
        _cell(helper, "LocPinX", 0.5)
        _cell(helper, "LocPinY", 0.0)
        doc._write_page(part, root)
        svg = doc.to_svg(1, interactive=False)
        ET.fromstring(svg)  # raises ParseError if any <g> was left unclosed

    def test_local_coord_group_children_translate_to_parent_origin(self):
        """Real Visio stores group children in 0..W, 0..H local coords; matrix must translate them."""
        import re as _re
        path = os.path.join(OUT, "group-local.vsdx")
        blank_doc.create(path, 11.0, 8.5)
        doc = Vsdx(path)
        part, root = doc._page_root(1)
        shapes = root.find(_v("Shapes"))
        group = ET.SubElement(shapes, _v("Shape"))
        group.set("ID", "910")
        group.set("Type", "Group")
        group.set("NameU", "Group.910")
        _cell(group, "PinX", 5.0)
        _cell(group, "PinY", 4.0)
        _cell(group, "Width", 2.0)
        _cell(group, "Height", 1.0)
        _cell(group, "LocPinX", 1.0)
        _cell(group, "LocPinY", 0.5)
        inner = ET.SubElement(group, _v("Shapes"))
        # Child in parent-local coords: bottom-left (0, 0), center (1.0, 0.5).
        inner.append(_square(911, 1.0, 0.5, 0.8, "#FFE7C7"))
        doc._write_page(part, root)
        svg = doc.to_svg(1, interactive=False)
        ET.fromstring(svg)
        matrices = [tuple(float(v) for v in m.groups())
                    for m in _re.finditer(r"matrix\(([-\d.]+) ([-\d.]+) ([-\d.]+) ([-\d.]+) ([-\.\d]+) ([-\.\d]+)\)", svg)]
        # Parent bottom-left is (4.0, 3.5) -> SVG translation (+4.0, -3.5)
        self.assertTrue(any(abs(m[4] - 4.0) < 0.01 and abs(m[5] + 3.5) < 0.01 for m in matrices),
                        "local-coord child was not translated to parent origin: %r" % (matrices,))

    def test_metric_page_width_unit_does_not_shrink_page(self):
        """MS-VSDX PageWidth V is already in inches even when U='MM'."""
        path = os.path.join(OUT, "metric-a4.vsdx")
        blank_doc.create(path, 11.6929, 8.2677)
        doc = Vsdx(path)
        pages_root = doc._xml("visio/pages/pages.xml")
        for cell in pages_root.iter(_v("Cell")):
            if cell.get("N") in ("PageWidth", "PageHeight"):
                cell.set("U", "MM")
        doc._write_page("visio/pages/pages.xml", pages_root)
        doc.save(backup=False)
        reloaded = Vsdx(path)
        self.assertAlmostEqual(reloaded.pages[0]["width"], 11.6929, places=3)
        self.assertAlmostEqual(reloaded.pages[0]["height"], 8.2677, places=3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
