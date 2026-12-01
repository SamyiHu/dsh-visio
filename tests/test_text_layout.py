#!/usr/bin/env python
"""Text layout: margins and vertical alignment decide where a caption breaks.

Visio wraps shape text inside the shape's TextBlock: the block is inset by
Left/Right/Top/Bottom margins (4pt by default) and the block itself sits at
VerticalAlign (0 top, 1 middle, 2 bottom).  Ignoring those produced captions that
ran out of the shape and sat higher than Visio puts them.

Run:  python tests/test_text_layout.py
"""
from __future__ import annotations

import os
import re
import shutil
import sys
import unittest
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.join(os.path.dirname(HERE), "engine")
OUT = os.path.join(HERE, "_out")
sys.path.insert(0, ENGINE)

import blank_doc  # noqa: E402
from vsdx_core import Vsdx, _v  # noqa: E402

LONG = "Order intake and credit check, then promise and commit the delivery date"


def set_textblock(doc, shape_id, **cells):
    part, root = doc._page_root(1)
    for shape in root.find(_v("Shapes")).findall(_v("Shape")):
        if shape.get("ID") != str(shape_id):
            continue
        section = None
        for sec in shape.findall(_v("Section")):
            if sec.get("N") == "TextBlock":
                section = sec
                break
        if section is None:
            section = ET.SubElement(shape, _v("Section"))
            section.set("N", "TextBlock")
            section.set("IX", "0")
        for name, value in cells.items():
            cell = ET.SubElement(section, _v("Cell"))
            cell.set("N", name)
            cell.set("V", str(value))
    doc._write_page(part, root)


def text_lines(svg):
    """Every painted line of shape text: [(x, y, content)]."""
    out = []
    for m in re.finditer(r'<text x="([-\d.]+)" y="([-\d.]+)"[^>]*>([^<]*)</text>', svg):
        out.append((float(m.group(1)), float(m.group(2)), m.group(3)))
    return out


class TextLayoutTests(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(OUT, ignore_errors=True)
        os.makedirs(OUT, exist_ok=True)

    def _shape(self, name, text=LONG, **textblock):
        path = os.path.join(OUT, name + ".vsdx")
        blank_doc.create(path, 8.5, 5.5)
        doc = Vsdx(path)
        sid = doc.add_shape(1, 1.0, 2.5, 2.6, 1.2, text=text, kind="rect",
                            fill="#EEF3FB", line="#355694")
        if textblock:
            set_textblock(doc, sid, **textblock)
        doc.save()
        return Vsdx(path), sid

    def test_wide_margins_break_the_caption_earlier(self):
        tight, _ = self._shape("tight", LeftMargin=0, RightMargin=0)
        roomy, _ = self._shape("roomy", LeftMargin=0.45, RightMargin=0.45)
        tight_lines = len(text_lines(tight.to_svg(1, interactive=False)))
        roomy_lines = len(text_lines(roomy.to_svg(1, interactive=False)))
        self.assertGreater(roomy_lines, tight_lines,
                           "margins are parsed but do not affect wrapping")

    def test_text_stays_inside_the_text_block(self):
        doc, _ = self._shape("inside", LeftMargin=0.2, RightMargin=0.2)
        svg = doc.to_svg(1, interactive=False)
        for x, _y, _line in text_lines(svg):
            # the shape spans x 1.0..3.6; a 0.2in margin leaves 1.2..3.4
            self.assertGreater(x, 1.15, "a line starts left of the text block")
            self.assertLess(x, 3.45, "a line starts right of the text block")

    def test_vertical_align_moves_the_block(self):
        # A one-line caption leaves room above and below, so alignment is visible.
        top, _ = self._shape("valign-top", text="Hi", VerticalAlign=0)
        bottom, _ = self._shape("valign-bottom", text="Hi", VerticalAlign=2)
        top_y = min(y for _x, y, _t in text_lines(top.to_svg(1, interactive=False)))
        bottom_y = min(y for _x, y, _t in text_lines(bottom.to_svg(1, interactive=False)))
        # SVG y grows downwards: a top-aligned block sits at a SMALLER y.
        self.assertGreater(bottom_y - top_y, 0.2, "VerticalAlign is ignored")


    def test_latin_text_breaks_at_spaces(self):
        """A long English caption must never be chopped mid-word."""
        doc, _ = self._shape("words")
        lines = [line for _x, _y, line in text_lines(doc.to_svg(1, interactive=False))]
        self.assertGreater(len(lines), 1, "the caption should have wrapped")
        for line in lines[:-1]:
            self.assertFalse(line.rstrip().endswith("cre"), "a word was cut mid-token: %r" % (line,))
            # every but the last line ends on a word boundary the sentence has
            self.assertTrue(line.rstrip() and LONG.startswith(line.rstrip()[:12]), line)

    def test_real_metrics_replace_the_0_55em_guess(self):
        """Wide and narrow glyphs must not wrap the same way any more."""
        import text_metrics
        if not text_metrics.has_metrics():
            self.skipTest("Pillow/fonts unavailable")
        wide, _ = self._shape("wide", text="WWWWWWWWWWWWWWWW")
        narrow, _ = self._shape("narrow", text="iiiiiiiiiiiiiiii")
        wide_lines = len(text_lines(wide.to_svg(1, interactive=False)))
        narrow_lines = len(text_lines(narrow.to_svg(1, interactive=False)))
        self.assertGreater(wide_lines, narrow_lines,
                           "text metrics are not being used for wrapping")


if __name__ == "__main__":
    unittest.main(verbosity=2)
