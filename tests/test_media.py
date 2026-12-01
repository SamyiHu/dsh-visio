#!/usr/bin/env python
"""Embedded pictures and OLE objects must not be invisible holes in the preview.

A .vsdx keeps bitmaps in `visio/media/*` and points at them from a shape's
<ForeignData Rel="..."/>; OLE objects use the same element with a different
payload.  The renderer used to skip both, so those drawings came out with empty
rectangles.  Pictures are now inlined as data: URIs (the panel and the PNG path
both understand them) and OLE objects get a labelled placeholder.

Run:  python tests/test_media.py
"""
from __future__ import annotations

import io
import os
import shutil
import sys
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.join(os.path.dirname(HERE), "engine")
OUT = os.path.join(HERE, "_out")
sys.path.insert(0, ENGINE)

import blank_doc  # noqa: E402
import svg_raster  # noqa: E402
from vsdx_core import Vsdx, _v  # noqa: E402
from PIL import Image  # noqa: E402


def png_bytes(colour=(220, 40, 60)):
    buffer = io.BytesIO()
    Image.new("RGB", (24, 16), colour).save(buffer, format="PNG")
    return buffer.getvalue()


SHAPE = """<Shape ID="7" Type="Shape" NameU="Sheet.7">
<Cell N="PinX" V="3"/><Cell N="PinY" V="3"/>
<Cell N="Width" V="2"/><Cell N="Height" V="1.2"/>
<Cell N="LocPinX" V="1"/><Cell N="LocPinY" V="0.6"/>
<Cell N="LineColor" V="#000000"/>
<ForeignData Rel="rIdImg" ForeignType="Bitmap"/>
</Shape>"""

OLE_SHAPE = """<Shape ID="8" Type="Shape" NameU="Sheet.8">
<Cell N="PinX" V="6"/><Cell N="PinY" V="3"/>
<Cell N="Width" V="1.5"/><Cell N="Height" V="1"/>
<Cell N="LocPinX" V="0.75"/><Cell N="LocPinY" V="0.5"/>
<ForeignData Rel="rIdOle" ForeignType="OLE2"/>
</Shape>"""

RELS = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rIdImg" Type="http://schemas.microsoft.com/visio/2010/relationships/image" Target="../media/image1.png"/>
<Relationship Id="rIdOle" Type="http://schemas.microsoft.com/visio/2010/relationships/oleObject" Target="../media/ole1.bin"/>
</Relationships>"""


def build(path):
    """A minimal drawing with one bitmap shape and one OLE shape."""
    blank_doc.create(path, 8.5, 5.5)
    with zipfile.ZipFile(path) as zf:
        parts = {name: zf.read(name) for name in zf.namelist()}

    page = parts["visio/pages/page1.xml"].decode("utf-8")
    if "<Shapes/>" in page:
        page = page.replace("<Shapes/>", "<Shapes>" + SHAPE + OLE_SHAPE + "</Shapes>")
    else:
        page = page.replace("</Shapes>", SHAPE + OLE_SHAPE + "</Shapes>")
    parts["visio/pages/page1.xml"] = page.encode("utf-8")
    parts["visio/pages/_rels/page1.xml.rels"] = RELS.encode("utf-8")
    parts["visio/media/image1.png"] = png_bytes()
    parts["visio/media/ole1.bin"] = b"OLE-PAYLOAD"

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in parts.items():
            zf.writestr(name, data)


class MediaTests(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(OUT, ignore_errors=True)
        os.makedirs(OUT, exist_ok=True)
        self.path = os.path.join(OUT, "media.vsdx")
        build(self.path)
        self.doc = Vsdx(self.path)

    def test_shapes_report_what_they_embed(self):
        foreign = {s["id"]: s.get("foreign") for s in self.doc.shapes(1)}
        self.assertEqual(foreign.get("7", {}).get("kind"), "image")
        self.assertEqual(foreign.get("7", {}).get("part"), "visio/media/image1.png")
        self.assertEqual(foreign.get("8", {}).get("kind"), "ole")

    def test_svg_inlines_the_picture(self):
        svg = self.doc.to_svg(1, interactive=False)
        self.assertIn("<image", svg)
        self.assertIn("data:image/png;base64,", svg)
        self.assertIn("OLE", svg, "an OLE object should be labelled, not silently skipped")

    def test_png_shows_the_picture(self):
        import re
        svg = self.doc.to_svg(1, interactive=False)
        tag = re.search(r'<image[^>]*x="([-\d.]+)" y="([-\d.]+)" width="([-\d.]+)" height="([-\d.]+)"', svg)
        self.assertIsNotNone(tag, "no <image> in the SVG")
        bx, by, bw, bh = (float(v) for v in tag.groups())
        image = svg_raster.rasterize(svg, scale=96)
        # sample the middle of the picture, in device pixels (viewBox starts at -0.25in)
        pixel = image.getpixel((int((bx + bw / 2 + 0.25) * 96), int((by + bh / 2 + 0.25) * 96)))
        self.assertLess(abs(pixel[0] - 220), 30, "the picture did not reach the PNG: %r" % (pixel,))
        self.assertLess(pixel[1], 90)


if __name__ == "__main__":
    unittest.main(verbosity=2)
