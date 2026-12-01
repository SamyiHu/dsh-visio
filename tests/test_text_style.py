#!/usr/bin/env python
"""Style inheritance, paragraph bullets and legacy fill patterns."""
from __future__ import annotations

import io
import json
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
from vsdx_core import Vsdx  # noqa: E402
import visio_bridge  # noqa: E402

def call(payload):
    """One in-process bridge round trip."""
    saved_in, saved_out = sys.stdin, sys.stdout
    sys.stdin = io.StringIO(json.dumps(payload))
    sys.stdout = io.StringIO()
    try:
        visio_bridge.main()
        body = sys.stdout.getvalue().strip()
    finally:
        sys.stdin, sys.stdout = saved_in, saved_out
    return json.loads(body)


SHEETS_INLINE = (
    '<StyleSheet ID="2" NameU="Base">'
    '<Cell N="FillForegnd" V="#CC0000"/><Cell N="LineColor" V="#00AA00"/>'
    '</StyleSheet>'
    '<StyleSheet ID="3" NameU="Derived" FillStyle="2" LineStyle="2">'
    '<Cell N="LineColor" V="#0000CC"/>'
    '</StyleSheet>'
)


def add_style_sheets(path):
    """Append two sheets inside the document's existing <StyleSheets> block."""
    with zipfile.ZipFile(path) as zf:
        parts = {name: zf.read(name) for name in zf.namelist()}
    doc = parts["visio/document.xml"].decode("utf-8")
    if "<StyleSheets>" in doc:
        doc = doc.replace("<StyleSheets>", "<StyleSheets>" + SHEETS_INLINE, 1)
    else:
        doc = doc.replace("</VisioDocument>", "<StyleSheets>" + SHEETS_INLINE + "</StyleSheets></VisioDocument>")
    parts["visio/document.xml"] = doc.encode("utf-8")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in parts.items():
            zf.writestr(name, data)


class StyleInheritanceTests(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(OUT, ignore_errors=True)
        os.makedirs(OUT, exist_ok=True)
        self.path = os.path.join(OUT, "styled.vsdx")
        blank_doc.create(self.path, 8.5, 5.5)
        add_style_sheets(self.path)
        doc = Vsdx(self.path)
        self.sid = doc.add_shape(1, 1, 1, 2, 1, "A")
        part, root = doc._page_root(1)
        ns = "{http://schemas.microsoft.com/office/visio/2012/main}"
        for shape in root.find(ns + "Shapes"):
            if shape.get("ID") != self.sid:
                continue
            shape.set("FillStyle", "3")
            shape.set("LineStyle", "3")
            for cell in list(shape.findall(ns + "Cell")):
                if cell.get("N") in ("FillForegnd", "LineColor"):
                    shape.remove(cell)
        doc._write_page(part, root)
        doc.save(backup=False)

    def test_a_style_chain_reaches_its_base_sheet(self):
        style = Vsdx(self.path).style(self.sid, 1)
        self.assertEqual(str(style.get("fill")).upper(), "#CC0000",
                         "the base sheet's fill did not come through the chain")
        self.assertEqual(str(style.get("line")).upper(), "#0000CC",
                         "the derived sheet should win for the cell it overrides")


class BulletTests(unittest.TestCase):
    def test_bullets_are_drawn(self):
        shutil.rmtree(OUT, ignore_errors=True)
        os.makedirs(OUT, exist_ok=True)
        path = os.path.join(OUT, "bullets.vsdx")
        blank_doc.create(path, 8.5, 5.5)
        doc = Vsdx(path)
        sid = doc.add_shape(1, 1, 3, 3, 1.5, "first\nsecond", kind="rect")
        part, root = doc._page_root(1)
        ns = "{http://schemas.microsoft.com/office/visio/2012/main}"
        for shape in root.find(ns + "Shapes"):
            if shape.get("ID") != sid:
                continue
            section = shape.makeelement(ns + "Section", {"N": "Paragraph", "IX": "0"})
            for index in (0, 1):
                row = shape.makeelement(ns + "Row", {"T": str(index), "IX": str(index)})
                for name, value in (("Bullet", "1"), ("BulletStr", "\u2022")):
                    row.append(shape.makeelement(ns + "Cell", {"N": name, "V": value}))
                section.append(row)
            shape.append(section)
        doc._write_page(part, root)
        doc.save(backup=False)
        svg = Vsdx(path).to_svg(1, interactive=False)
        self.assertIn("first", svg)
        self.assertIn("\u2022", svg)


class ParagraphActionTests(unittest.TestCase):
    """The panel's bullet checkbox goes through the engine action."""

    def test_bullet_toggles_through_the_bridge(self):
        shutil.rmtree(OUT, ignore_errors=True)
        os.makedirs(OUT, exist_ok=True)
        path = os.path.join(OUT, "para.vsdx")
        blank_doc.create(path, 8.5, 5.5)
        doc = Vsdx(path)
        sid = doc.add_shape(1, 1, 3, 3, 1.5, "one\ntwo", kind="rect")
        doc.save(backup=False)

        on = call({"action": "paragraph", "path": path, "shape_id": sid, "bullet": True})
        self.assertTrue(on.get("ok"), on)
        self.assertTrue(on["detail"]["paragraph"]["bullet"])
        self.assertIn("\u2022", Vsdx(path).to_svg(1, interactive=False))

        off = call({"action": "paragraph", "path": path, "shape_id": sid, "bullet": False})
        self.assertFalse(off["detail"]["paragraph"]["bullet"])
        self.assertNotIn("\u2022", Vsdx(path).to_svg(1, interactive=False))


class PatternTests(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(OUT, ignore_errors=True)
        os.makedirs(OUT, exist_ok=True)
        self.path = os.path.join(OUT, "pattern.vsdx")
        blank_doc.create(self.path, 8.5, 5.5)
        doc = Vsdx(self.path)
        self.sid = doc.add_shape(1, 2, 2, 3, 2, "hatch", kind="rect", fill="#3355AA")
        doc.set_cells(self.sid, {"FillPattern": 4, "FillBkgnd": "#FFFFFF"})
        doc.save(backup=False)

    def test_pattern_becomes_an_svg_hatch(self):
        svg = Vsdx(self.path).to_svg(1, interactive=False)
        self.assertIn("<pattern", svg)
        self.assertIn('fill="url(#dshv-pat-', svg)

    def test_hatch_reaches_the_png(self):
        svg = Vsdx(self.path).to_svg(1, interactive=False)
        image = svg_raster.rasterize(svg, scale=96)
        row = [image.getpixel((int((2.2 + i * 0.1 + 0.25) * 96), int((5.5 - 3.0 + 0.25) * 96))) for i in range(8)]
        self.assertGreater(len({pixel for pixel in row}), 1, "the hatch painted flat: %r" % (row,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
