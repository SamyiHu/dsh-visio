#!/usr/bin/env python
"""Gradient fills, drop shadows and vertical text.

Three things a "just the numbers" renderer used to drop on the floor: a themed
gradient became a flat colour, a shadow disappeared, and a vertical text box read
sideways. They are approximations, but they are visible approximations, and the
PNG path paints the same thing the panel shows.

Run:  python tests/test_effects.py
"""
from __future__ import annotations

import os
import re
import shutil
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.join(os.path.dirname(HERE), "engine")
OUT = os.path.join(HERE, "_out")
sys.path.insert(0, ENGINE)

import blank_doc  # noqa: E402
import svg_raster  # noqa: E402
from vsdx_core import Vsdx  # noqa: E402


class EffectTests(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(OUT, ignore_errors=True)
        os.makedirs(OUT, exist_ok=True)
        self.path = os.path.join(OUT, "effects.vsdx")

    def _shape(self, **cells):
        blank_doc.create(self.path, 8.5, 5.5)
        doc = Vsdx(self.path)
        sid = doc.add_shape(1, 2.0, 2.0, 3.0, 2.0, "Effects", kind="rect",
                            fill="#DDEBFF", line="#355694")
        if cells:
            doc.set_cells(sid, cells)
        doc.save(backup=False)
        return Vsdx(self.path), sid

    def test_gradient_becomes_an_svg_gradient(self):
        doc, _ = self._shape(FillGradType=1, FillGradAngle=45,
                             FillBkgnd="#355694")
        svg = doc.to_svg(1, interactive=False)
        self.assertIn("<linearGradient", svg)
        self.assertIn('fill="url(#dshv-grad-', svg)
        self.assertIn('stop-color="#DDEBFF"', svg)
        self.assertIn('stop-color="#355694"', svg)

    def test_gradient_reaches_the_png(self):
        doc, _ = self._shape(FillGradType=1, FillGradAngle=0, FillBkgnd="#355694")
        image = svg_raster.rasterize(doc.to_svg(1, interactive=False), scale=96)
        # left and right of the box should differ: that is what a gradient means
        left = image.getpixel((int((2.3 + 0.25) * 96), int((5.5 - 3.0 + 0.25) * 96)))
        right = image.getpixel((int((4.7 + 0.25) * 96), int((5.5 - 3.0 + 0.25) * 96)))
        self.assertGreater(abs(left[0] - right[0]) + abs(left[2] - right[2]), 25,
                           "the gradient painted flat: %r vs %r" % (left, right))

    def test_shadow_is_a_faded_copy(self):
        doc, _ = self._shape(ShapeShdwType=1, ShdwOffsetX=0.12, ShdwOffsetY=-0.12,
                             ShdwForegnd="#404040")
        svg = doc.to_svg(1, interactive=False)
        self.assertIn('fill-opacity="0.30"', svg)
        self.assertIn("M 2.1200", svg)   # the silhouette moved by the offset

    def test_vertical_text_is_rotated(self):
        doc, _ = self._shape(TextDirection=1)
        svg = doc.to_svg(1, interactive=False)
        self.assertRegex(svg, r'<text[^>]*transform="rotate\(90 ')

    def test_no_effects_keeps_the_plain_output(self):
        doc, _ = self._shape()
        svg = doc.to_svg(1, interactive=False)
        self.assertNotIn("<linearGradient", svg)
        self.assertNotIn('fill-opacity="0.30"', svg)
        self.assertNotIn("rotate(90", svg)


if __name__ == "__main__":
    unittest.main(verbosity=2)
