#!/usr/bin/env python
"""Bad input must fail as a clean error, never as a traceback.

Every one of these paths used to be able to crash the engine (or, worse, answer
ok:true with nonsense).  The bridge contract is: BadRequest / VsdxError produce
{"ok": false, "error": "..."} and nothing else; only an unexpected exception may
carry a "trace" key, and there should be none here.

Run:  python tests/test_robustness.py
"""
from __future__ import annotations

import io
import json
import os
import shutil
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.join(os.path.dirname(HERE), "engine")
OUT = os.path.join(HERE, "_out")
sys.path.insert(0, ENGINE)

import blank_doc  # noqa: E402
import visio_bridge  # noqa: E402
from vsdx_core import _v  # noqa: E402


def call(payload):
    """One in-process bridge round trip (a child process is not needed)."""
    saved_in, saved_out = sys.stdin, sys.stdout
    sys.stdin = io.StringIO(json.dumps(payload, ensure_ascii=False))
    sys.stdout = io.StringIO()
    try:
        code = visio_bridge.main()
        body = sys.stdout.getvalue().strip()
    finally:
        sys.stdin, sys.stdout = saved_in, saved_out
    result = json.loads(body)
    result["_exit"] = code
    return result


class RobustnessTests(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(OUT, ignore_errors=True)
        os.makedirs(OUT, exist_ok=True)
        self.path = os.path.join(OUT, "drawing.vsdx")
        blank_doc.create(self.path, 8.5, 5.5)

    def assertCleanError(self, result, needle=None):
        self.assertFalse(result.get("ok"), "expected a failure, got success: %r" % (result,))
        self.assertNotEqual(result["_exit"], 0, "a failed call must exit non-zero")
        self.assertIsInstance(result.get("error"), str)
        self.assertEqual(result.get("trace"), None, "an expected error leaked a traceback")
        if needle:
            self.assertIn(needle, result["error"])

    # ---- paths ---------------------------------------------------------
    def test_missing_file(self):
        self.assertCleanError(call({"action": "open", "path": os.path.join(OUT, "nope.vsdx")}), "not found")

    def test_wrong_suffix(self):
        txt = os.path.join(OUT, "notes.txt")
        open(txt, "w").close()
        self.assertCleanError(call({"action": "open", "path": txt}), ".vsdx")

    def test_folder_instead_of_file(self):
        self.assertCleanError(call({"action": "open", "path": OUT}), ".vsdx")

    def test_export_refuses_to_overwrite_the_drawing(self):
        self.assertCleanError(
            call({"action": "export", "path": self.path, "format": "svg", "out": self.path}), ".svg")
        self.assertCleanError(
            call({"action": "export", "path": self.path, "format": "png", "out": self.path + ".svg"}), ".png")

    # ---- payloads ------------------------------------------------------
    def test_unknown_action(self):
        self.assertCleanError(call({"action": "nonsense"}), "unknown action")

    def test_empty_request(self):
        result = call({})
        self.assertCleanError(result, "unknown action")

    def test_bad_shape_id(self):
        self.assertCleanError(
            call({"action": "set_text", "path": self.path, "shape_id": "999", "text": "x"}), "not found")

    def test_bad_cell_name(self):
        self.assertCleanError(
            call({"action": "set_cells", "path": self.path, "shape_id": "1", "cells": {"../evil": 1}}), "cell name")

    def test_nan_width(self):
        self.assertCleanError(
            call({"action": "add_shape", "path": self.path, "kind": "rect", "x": 1, "y": 1,
                  "w": "nan", "h": 1}), "out of range")

    def test_malformed_json(self):
        saved_in, saved_out = sys.stdin, sys.stdout
        sys.stdin = io.StringIO("{not json")
        sys.stdout = io.StringIO()
        try:
            code = visio_bridge.main()
            body = sys.stdout.getvalue().strip()
        finally:
            sys.stdin, sys.stdout = saved_in, saved_out
        result = json.loads(body)
        self.assertFalse(result.get("ok"))
        self.assertEqual(code, 1)
        self.assertIn("JSON", result["error"])

    def test_create_rejects_a_bad_file_name(self):
        self.assertCleanError(
            call({"action": "create", "dir": OUT, "name": "bad:name", "width": 8, "height": 6}), "cannot contain")

    def test_create_refuses_to_overwrite_without_the_flag(self):
        result = call({"action": "create", "dir": OUT, "name": "drawing", "width": 8, "height": 6})
        self.assertCleanError(result, "already exists")

    def test_formula_cell_needs_force(self):
        # give the shape a formula, then try to overwrite it with a literal
        doc = visio_bridge.load_doc(self.path)
        sid = doc.add_shape(1, 1, 1, 1.5, 1, "x")
        part, root = doc._page_root(1)
        for sh, _p, _d in doc._iter_shapes(root.find(_v("Shapes"))):
            if sh.get("ID") == sid:
                for cell in sh.findall(_v("Cell")):
                    if cell.get("N") == "FillForegnd":
                        cell.set("F", 'THEMEVAL("FillColor")')
        doc._write_page(part, root)
        doc.save(backup=False)
        visio_bridge.forget_doc(self.path)

        result = call({"action": "set_cells", "path": self.path, "shape_id": sid,
                       "cells": {"FillForegnd": "#123456"}})
        self.assertCleanError(result, "formula")
        ok = call({"action": "set_cells", "path": self.path, "shape_id": sid,
                   "cells": {"FillForegnd": "#123456"}, "force": True})
        self.assertTrue(ok.get("ok"), ok)


if __name__ == "__main__":
    unittest.main(verbosity=2)
