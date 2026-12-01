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


def add_group(doc, angle):
    part, root = doc._page_root(1)
    shapes = root.find(_v("Shapes"))
    group = ET.SubElement(shapes, _v("Shape"))
    group.set("ID", "900")
    group.set("Type", "Group")
    group.set("NameU", "Group.900")
    _cell(group, "PinX", 4.0)
    _cell(group, "PinY", 3.0)
    _cell(group, "Width", 2.0)
    _cell(group, "Height", 2.0)
    _cell(group, "LocPinX", 1.0)
    _cell(group, "LocPinY", 1.0)
    _cell(group, "Angle", angle)
    inner = ET.SubElement(group, _v("Shapes"))
    inner.append(_square(901, 3.3, 3.0, 0.8, "#FFE7C7"))
    inner.append(_square(902, 4.7, 3.0, 0.8, "#DDEBFF"))
    doc._write_page(part, root)


class GroupRenderTests(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(OUT, ignore_errors=True)
        os.makedirs(OUT, exist_ok=True)

    def _doc(self, angle):
        path = os.path.join(OUT, "group-%s.vsdx" % angle)
        blank_doc.create(path, 8.5, 5.5)
        doc = Vsdx(path)
        add_group(doc, angle)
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
