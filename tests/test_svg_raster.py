#!/usr/bin/env python
"""Parity and coverage tests for the PNG path (engine/svg_raster.py).

The contract this file defends: **the PNG export paints the same SVG the panel
shows**.  So every test starts from a real drawing, asks the engine for the SVG
the browser would receive, and checks the raster of it — no second renderer.

Run:  python tests/test_svg_raster.py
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
from vsdx_core import Vsdx  # noqa: E402

SVG_NS = "{http://www.w3.org/2000/svg}"

#: Everything to_svg() may emit.  A new element here means svg_raster must learn
#: to paint it, otherwise the export silently loses that feature.
SUPPORTED = {"svg", "g", "defs", "marker", "rect", "circle", "ellipse", "line",
             "path", "text", "tspan"}


def px(x, dpi=96):
    """User-unit x (inches) -> pixel column; the viewBox starts at -0.25."""
    return int(round((x + 0.25) * dpi))


def py(y, dpi=96):
    return int(round((y + 0.25) * dpi))


def dark_pixels(image):
    data = image.tobytes()
    return sum(1 for i in range(0, len(data), 3) if data[i] + data[i + 1] + data[i + 2] < 330)


def near(pixel, colour, tol=40):
    return all(abs(int(pixel[i]) - colour[i]) <= tol for i in range(3))


class RasterTests(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(OUT, ignore_errors=True)
        os.makedirs(OUT, exist_ok=True)
        self.path = os.path.join(OUT, "raster.vsdx")
        blank_doc.create(self.path, 8.5, 5.5)
        doc = Vsdx(self.path)
        self.box = doc.add_shape(1, 1.0, 3.0, 2.0, 1.0, text="Alpha", kind="rect",
                                 fill="#DDEBFF", line="#3355AA", angle=25)
        self.dot = doc.add_shape(1, 5.0, 3.2, 1.6, 1.0, text="Beta", kind="ellipse",
                                 fill="#FFE7C7")
        self.link = doc.connect(self.box, self.dot, label="flow",
                                line_color="#17365D", line_pattern=2, line_width=0.02)
        doc.save()
        self.svg = Vsdx(self.path).to_svg(1, interactive=False)

    # ------------------------------------------------------------------ svg
    def test_every_element_the_generator_emits_is_supported(self):
        root = ET.fromstring(self.svg)
        used = {el.tag.replace(SVG_NS, "") for el in root.iter()}
        unknown = sorted(used - SUPPORTED)
        self.assertEqual(unknown, [], "svg_raster cannot paint: " + ", ".join(unknown))

    def test_transform_and_marker_features_are_exercised(self):
        """The fixture must really contain the features this file exists for."""
        self.assertIn("transform=\"rotate(", self.svg, "rotation is not covered")
        self.assertIn("stroke-dasharray", self.svg, "dashes are not covered")
        self.assertIn("marker-end", self.svg, "arrow heads are not covered")

    # --------------------------------------------------------------- pixels
    def test_size_follows_the_requested_dpi(self):
        image = svg_raster.rasterize(self.svg, scale=96)
        self.assertEqual(image.size, (864, 576))
        hd = svg_raster.rasterize(self.svg, scale=192)
        self.assertEqual(hd.size, (1728, 1152))

    def test_rotation_is_painted_not_flattened(self):
        """A 25° box must be a rotated parallelogram, not its axis-aligned bbox."""
        image = svg_raster.rasterize(self.svg, scale=96)
        fill = (0xDD, 0xEB, 0xFF)
        background = (255, 255, 255)
        # The unrotated top-left corner of the shape's box is outside the rotated
        # silhouette; the centre stays inside.  A bbox-only raster fails the first.
        # The box spans x 1..3, y 1.5..2.5 in SVG space (y grows downwards) and is
        # rotated -25 deg around (2, 2): its unrotated top-left corner is outside.
        corner = image.getpixel((px(1.02), py(1.53)))
        centre = image.getpixel((px(2.0), py(2.0)))
        self.assertTrue(near(centre, fill), "shape fill missing at the centre: %r" % (centre,))
        self.assertTrue(near(corner, background, 12),
                        "the rotated corner was painted: the transform was ignored (%r)" % (corner,))

    def test_text_is_painted_inside_the_shape(self):
        image = svg_raster.rasterize(self.svg, scale=96)
        label = image.crop((px(1.6), py(1.85), px(2.4), py(2.15)))
        self.assertGreater(dark_pixels(label), 40, "the shape label is missing from the raster")

    def test_connector_line_dashes_and_arrow_head_are_painted(self):
        image = svg_raster.rasterize(self.svg, scale=96)
        stroke = (0x17, 0x36, 0x5D)
        # The route leaves the 25°-rotated box at its rotated right midpoint and runs right.
        import math
        row = py(2.0 - math.sin(math.radians(25)))
        hits, gaps, run = 0, 0, 0
        for x in range(px(2.98), px(3.95)):
            if near(image.getpixel((x, row)), stroke, 60):
                hits += 1
                if run == 0:
                    gaps += 1
                run += 1
            else:
                run = 0
        self.assertGreater(hits, 20, "the connector line is missing from the raster")
        self.assertGreaterEqual(gaps, 2, "the dashed pattern was lost (painted solid)")
        head = image.crop((px(4.8), py(1.65), px(5.08), py(1.95)))
        solid = sum(1 for i in range(0, len(head.tobytes()), 3)
                    if near(tuple(head.tobytes()[i:i + 3]), stroke, 70))
        self.assertGreater(solid, 25, "the arrow head is missing from the raster")

    def test_background_and_page_are_opaque(self):
        image = svg_raster.rasterize(self.svg, scale=96)
        self.assertTrue(near(image.getpixel((2, 2)), (0xF4, 0xF5, 0xF7), 12),
                        "the workspace background should match the SVG, not a guess")
        self.assertTrue(near(image.getpixel((432, 300)), (255, 255, 255), 6),
                        "the page should be white")


class UnshapableTextTests(unittest.TestCase):
    """A font without glyphs for some characters must not abort the whole export.

    libraqm refuses an entire run when the font cannot provide a glyph for one of
    its characters (an emoji on a box with no emoji font), which used to raise
    "raqm_layout() failed" out of `snapshot` — the drawing then had no PNG at all.
    """

    def test_an_emoji_does_not_abort_the_export(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="2" height="0.6" '
               'viewBox="0 0 2 0.6" font-family="DejaVu Sans">'
               '<rect x="0" y="0" width="2" height="0.6" fill="#FFFFFF"/>'
               '<text x="0.1" y="0.4" font-size="0.2" fill="#000000">\U0001F600 ok</text></svg>')
        image = svg_raster.rasterize(svg, scale=96)
        self.assertGreater(image.size[0], 0)
        ink = sum(1 for value in image.convert("L").getdata() if value < 128)
        self.assertGreater(ink, 20, "the export came out blank: the whole text run was dropped")

    def test_closed_path_strokes_the_closing_segment(self):
        """A path closed with Z (like a rounded rectangle) must stroke its final closing edge."""
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="2" height="2" viewBox="0 0 2 2">'
               '<rect x="0" y="0" width="2" height="2" fill="#FFFFFF"/>'
               '<path d="M 0.3 0.3 L 1.7 0.3 L 1.7 1.7 L 0.3 1.7 Z" '
               'fill="none" stroke="#000000" stroke-width="0.04"/></svg>')
        image = svg_raster.rasterize(svg, scale=100).convert("L")
        # Left edge (closing segment from (0.3,1.7) back to (0.3,0.3)) passes through (x=30, y=100)
        left_band = [image.getpixel((x, 100)) for x in range(25, 36)]
        self.assertLess(min(left_band), 80, "closing Z segment on left edge was not stroked")


if __name__ == "__main__":
    unittest.main(verbosity=2)
