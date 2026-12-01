#!/usr/bin/env python
"""Master-instance geometry: a drawing authored in Visio must preview as drawn.

Instances of a stencil master carry no Geometry of their own — only a Master id.
Everything the panel draws for them comes from the master part, scaled into the
instance box.  These tests build a stencil the way Visio does (Rel* rows and an
Ellipse section), place instances without local geometry, and check that the
preview and the PNG both show a real outline.

Run:  python tests/test_master_geometry.py
"""
from __future__ import annotations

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
import stencil  # noqa: E402
import svg_raster  # noqa: E402
from vsdx_core import Vsdx  # noqa: E402

NS = 'xmlns="http://schemas.microsoft.com/office/visio/2012/main"'
RNS = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'

CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="xml" ContentType="application/xml"/>
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Override PartName="/visio/masters/masters.xml" ContentType="application/vnd.ms-visio.masters+xml"/>
<Override PartName="/visio/masters/master1.xml" ContentType="application/vnd.ms-visio.master+xml"/>
<Override PartName="/visio/masters/master2.xml" ContentType="application/vnd.ms-visio.master+xml"/>
<Override PartName="/visio/masters/master3.xml" ContentType="application/vnd.ms-visio.master+xml"/>
<Override PartName="/visio/document.xml" ContentType="application/vnd.ms-visio.drawing.main+xml"/>
</Types>"""

MASTERS = """<?xml version="1.0" encoding="UTF-8"?>
<Masters {ns} {rns}>
<Master ID="1" NameU="Rel Diamond" Name="Rel Diamond" Prompt="Decision" Icon="1">
<PageSheet><Cell N="PageWidth" V="8.5"/><Cell N="PageHeight" V="11"/></PageSheet><Rel r:id="rId1"/></Master>
<Master ID="2" NameU="Oval Badge" Name="Oval Badge" Prompt="Oval" Icon="1">
<PageSheet><Cell N="PageWidth" V="8.5"/><Cell N="PageHeight" V="11"/></PageSheet><Rel r:id="rId2"/></Master>
<Master ID="3" NameU="Tagged Box" Name="Tagged Box" Prompt="Box with a tag" Icon="1">
<PageSheet><Cell N="PageWidth" V="8.5"/><Cell N="PageHeight" V="11"/></PageSheet><Rel r:id="rId3"/></Master>
</Masters>"""

MASTER_RELS = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.microsoft.com/visio/2010/relationships/master" Target="master1.xml"/>
<Relationship Id="rId2" Type="http://schemas.microsoft.com/visio/2010/relationships/master" Target="master2.xml"/>
<Relationship Id="rId3" Type="http://schemas.microsoft.com/visio/2010/relationships/master" Target="master3.xml"/>
</Relationships>"""

MASTER_DIAMOND = """<?xml version="1.0" encoding="UTF-8"?>
<MasterContents {ns}>
<Shapes>
<Shape ID="1" Type="Shape" NameU="Rel Diamond">
<Cell N="PinX" V="0.6"/><Cell N="PinY" V="0.6"/>
<Cell N="Width" V="1.2"/><Cell N="Height" V="1.2"/>
<Cell N="LocPinX" V="0.6"/><Cell N="LocPinY" V="0.6"/>
<Cell N="FillForegnd" V="#E8F0FE"/><Cell N="LineColor" V="#2F6FBF"/><Cell N="LineWeight" V="0.015"/>
<Section N="Geometry" IX="0">
<Cell N="NoFill" V="0"/><Cell N="NoLine" V="0"/>
<Row T="RelMoveTo" IX="1"><Cell N="X" V="0.5"/><Cell N="Y" V="0"/></Row>
<Row T="RelLineTo" IX="2"><Cell N="X" V="1"/><Cell N="Y" V="0.5"/></Row>
<Row T="RelLineTo" IX="3"><Cell N="X" V="0.5"/><Cell N="Y" V="1"/></Row>
<Row T="RelLineTo" IX="4"><Cell N="X" V="0"/><Cell N="Y" V="0.5"/></Row>
<Row T="RelLineTo" IX="5"><Cell N="X" V="0.5"/><Cell N="Y" V="0"/></Row>
</Section>
</Shape>
</Shapes>
</MasterContents>"""

MASTER_OVAL = """<?xml version="1.0" encoding="UTF-8"?>
<MasterContents {ns}>
<Shapes>
<Shape ID="1" Type="Shape" NameU="Oval Badge">
<Cell N="PinX" V="0.8"/><Cell N="PinY" V="0.4"/>
<Cell N="Width" V="1.6"/><Cell N="Height" V="0.8"/>
<Cell N="LocPinX" V="0.8"/><Cell N="LocPinY" V="0.4"/>
<Cell N="FillForegnd" V="#FFF3E0"/><Cell N="LineColor" V="#B26A00"/><Cell N="LineWeight" V="0.015"/>
<Section N="Geometry" IX="0">
<Row T="Ellipse" IX="1"><Cell N="X" V="0.8"/><Cell N="Y" V="0.4"/><Cell N="A" V="0.8"/><Cell N="B" V="0.4"/></Row>
</Section>
</Shape>
</Shapes>
</MasterContents>"""



MASTER_TWO_PART = """<?xml version="1.0" encoding="UTF-8"?>
<MasterContents {ns}>
<Shapes>
<Shape ID="1" Type="Shape" NameU="Body">
<Cell N="PinX" V="0.75"/><Cell N="PinY" V="0.5"/>
<Cell N="Width" V="1.5"/><Cell N="Height" V="1.0"/>
<Cell N="LocPinX" V="0.75"/><Cell N="LocPinY" V="0.5"/>
<Cell N="FillForegnd" V="#E8F0FE"/><Cell N="LineColor" V="#2F6FBF"/>
<Section N="Geometry" IX="0">
<Row T="RelMoveTo" IX="1"><Cell N="X" V="0"/><Cell N="Y" V="0"/></Row>
<Row T="RelLineTo" IX="2"><Cell N="X" V="1"/><Cell N="Y" V="0"/></Row>
<Row T="RelLineTo" IX="3"><Cell N="X" V="1"/><Cell N="Y" V="1"/></Row>
<Row T="RelLineTo" IX="4"><Cell N="X" V="0"/><Cell N="Y" V="1"/></Row>
<Row T="RelLineTo" IX="5"><Cell N="X" V="0"/><Cell N="Y" V="0"/></Row>
</Section>
</Shape>
<Shape ID="2" Type="Shape" NameU="Tag">
<Cell N="PinX" V="1.5"/><Cell N="PinY" V="0.85"/>
<Cell N="Width" V="0.3"/><Cell N="Height" V="0.3"/>
<Cell N="LocPinX" V="0.15"/><Cell N="LocPinY" V="0.15"/>
<Cell N="FillForegnd" V="#FFD166"/><Cell N="LineColor" V="#B26A00"/>
<Section N="Geometry" IX="0">
<Row T="RelMoveTo" IX="1"><Cell N="X" V="0.5"/><Cell N="Y" V="0"/></Row>
<Row T="RelLineTo" IX="2"><Cell N="X" V="1"/><Cell N="Y" V="0.5"/></Row>
<Row T="RelLineTo" IX="3"><Cell N="X" V="0.5"/><Cell N="Y" V="1"/></Row>
<Row T="RelLineTo" IX="4"><Cell N="X" V="0"/><Cell N="Y" V="0.5"/></Row>
<Row T="RelLineTo" IX="5"><Cell N="X" V="0.5"/><Cell N="Y" V="0"/></Row>
</Section>
</Shape>
</Shapes>
</MasterContents>"""


def build_stencil(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", CONTENT_TYPES.format())
        zf.writestr("_rels/.rels", '<?xml version="1.0"?>'
                    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                    '<Relationship Id="rId1" Type="http://schemas.microsoft.com/visio/2010/relationships/masters" '
                    'Target="visio/masters/masters.xml"/></Relationships>')
        zf.writestr("visio/masters/masters.xml", MASTERS.format(ns=NS, rns=RNS))
        zf.writestr("visio/masters/_rels/masters.xml.rels", MASTER_RELS)
        zf.writestr("visio/masters/master1.xml", MASTER_DIAMOND.format(ns=NS))
        zf.writestr("visio/masters/master2.xml", MASTER_OVAL.format(ns=NS))
        zf.writestr("visio/masters/master3.xml", MASTER_TWO_PART.format(ns=NS))
        zf.writestr("visio/document.xml", '<?xml version="1.0"?><VisioDocument %s/>' % NS)


class MasterGeometryTests(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(OUT, ignore_errors=True)
        os.makedirs(OUT, exist_ok=True)
        self.stencil = os.path.join(OUT, "visio-style.vssx")
        build_stencil(self.stencil)
        self.path = os.path.join(OUT, "instances.vsdx")
        blank_doc.create(self.path, 8.5, 5.5)
        doc = Vsdx(self.path)
        self.diamond_master = stencil.import_master(doc, self.stencil, "1")
        self.oval_master = stencil.import_master(doc, self.stencil, "2")
        # rows=None == the Visio-authored case: the instance has no Geometry at all
        self.diamond = doc.add_master_shape(self.diamond_master, page=1, x=1.0, y=3.0, w=1.2, h=1.2)
        self.oval = doc.add_master_shape(self.oval_master, page=1, x=4.0, y=3.0, w=1.6, h=0.8)
        doc.save()
        self.doc = Vsdx(self.path)

    def test_rel_rows_become_a_diamond_outline(self):
        paths = self.doc.geometry_paths(self.diamond, 1)
        self.assertTrue(paths, "a master instance with only Rel* rows lost its outline")
        pts = paths[0]["pts"]
        self.assertGreaterEqual(len(pts), 4)
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        self.assertAlmostEqual(min(xs), 1.0, places=3)
        self.assertAlmostEqual(max(xs), 2.2, places=3)
        self.assertAlmostEqual(min(ys), 3.0, places=3)
        self.assertAlmostEqual(max(ys), 4.2, places=3)
        self.assertTrue(paths[0]["closed"], "the diamond outline should be closed")

    def test_ellipse_row_becomes_a_real_ellipse(self):
        paths = self.doc.geometry_paths(self.oval, 1)
        self.assertTrue(paths, "an Ellipse-row master produced no geometry")
        self.assertIn("ellipse", paths[0])
        cx, cy, rx, ry = paths[0]["ellipse"]
        self.assertAlmostEqual(cx, 4.8, places=3)
        self.assertAlmostEqual(cy, 3.4, places=3)
        self.assertAlmostEqual(rx, 0.8, places=3)
        self.assertAlmostEqual(ry, 0.4, places=3)

    def test_a_master_with_two_shapes_renders_both(self):
        """Master parts are mini pages: an icon plus a tag must both come through."""
        doc = Vsdx(self.path)
        master = stencil.import_master(doc, self.stencil, "3")
        sid = doc.add_master_shape(master, page=1, x=5.0, y=1.0, w=3.0, h=2.0)   # no local rows
        doc.save()
        doc = Vsdx(self.path)
        paths = doc.geometry_paths(sid, 1)
        self.assertEqual(len(paths), 2, "the second shape of the master is missing: %r" % (paths,))
        xs = [p[0] for path in paths for p in path["pts"]]
        ys = [p[1] for path in paths for p in path["pts"]]
        self.assertAlmostEqual(min(xs), 5.0, places=3)
        self.assertAlmostEqual(max(xs), 8.0, places=3)
        self.assertAlmostEqual(min(ys), 1.0, places=3)
        self.assertAlmostEqual(max(ys), 3.0, places=3)
        svg = doc.to_svg(1, interactive=False)
        # The tag is a diamond poking out of the body's right edge; the instance
        # style (not the master's per-shape colour) paints both.
        self.assertIn("L 8.0000 2.8000", svg, "the tag shape did not reach the SVG")

    def test_svg_draws_the_outlines_not_just_text(self):
        svg = self.doc.to_svg(1, interactive=False)
        # RelMoveTo(0.5, 0) of a 1.2in box at (1.0, 3.0) -> page (1.6, 2.5) in SVG space
        self.assertIn('<path d="M 1.6000 2.5000', svg, "the diamond outline is missing")
        self.assertIn('L 2.2000 1.9000', svg, "the diamond is not a diamond: " + svg)
        self.assertIn("<ellipse", svg, "the oval lost its ellipse")

    def test_png_shows_the_diamond(self):
        svg = self.doc.to_svg(1, interactive=False)
        image = svg_raster.rasterize(svg, scale=96)
        # centre of the diamond (1.6, 3.6 in page space; SVG y is flipped)
        centre = image.getpixel((int(1.6 * 96) + 24, int((5.5 - 3.6) * 96) + 24))
        corner = image.getpixel((int(1.05 * 96) + 24, int((5.5 - 4.15) * 96) + 24))
        self.assertLess(sum(centre), 740, "the diamond fill is missing from the PNG")
        self.assertGreater(sum(corner), 735, "the diamond's bbox corner should stay empty")


class MasterInstanceTests(unittest.TestCase):
    def test_a_master_instance_with_its_own_geometry_does_not_crash(self):
        """Regression: a stale self._master_outline() call broke every master
        instance whose local geometry had more than two points."""
        shutil.rmtree(OUT, ignore_errors=True)
        os.makedirs(OUT, exist_ok=True)
        path = os.path.join(OUT, "instance.vsdx")
        blank_doc.create(path, 8.5, 5.5)
        doc = Vsdx(path)
        sid = doc.add_shape(1, 2, 2, 3, 2, "inst", kind="rect")
        part, root = doc._page_root(1)
        ns = "{http://schemas.microsoft.com/office/visio/2012/main}"
        for shape in root.find(ns + "Shapes"):
            if shape.get("ID") == sid:
                shape.set("Master", "42")
        doc._write_page(part, root)
        doc.save(backup=False)

        # No such master part: the local outline must be used, without raising.
        paths = Vsdx(path).geometry_paths(sid, 1)
        self.assertTrue(paths)
        svg = Vsdx(path).to_svg(1, interactive=False)
        self.assertIn("<path", svg)


class MasterKeyTests(unittest.TestCase):
    def test_master_lookup_accepts_a_name(self):
        """Real files write Master="Process" instead of the numeric id."""
        doc = Vsdx.__new__(Vsdx)
        doc.masters = lambda: {"2": {"id": "2", "name": "Dynamic connector", "part": "visio/masters/master1.xml"}}
        self.assertEqual(doc._master_key("2"), "2")
        self.assertEqual(doc._master_key("Dynamic connector"), "2")
        self.assertEqual(doc._master_key("dynamic CONNECTOR"), "2")
        self.assertIsNone(doc._master_key("Process"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
