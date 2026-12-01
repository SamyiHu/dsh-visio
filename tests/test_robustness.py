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

    # ---- text that XML cannot carry ------------------------------------
    def test_control_characters_never_corrupt_the_package(self):
        doc = visio_bridge.load_doc(self.path)
        sid = doc.add_shape(1, 1, 1, 1.5, 1, "A")
        doc.save(backup=False)
        visio_bridge.forget_doc(self.path)

        result = call({"action": "set_text", "path": self.path, "shape_id": sid,
                       "text": "A\x00B\x01C\x1bD"})
        self.assertTrue(result.get("ok"), result)
        visio_bridge.forget_doc(self.path)          # read it back from disk
        state = call({"action": "open", "path": self.path})
        self.assertTrue(state.get("ok"), state)
        self.assertEqual([s["text"] for s in state["shapes"] if s["id"] == sid], ["ABCD"])

    def test_a_lone_surrogate_is_dropped_and_cannot_kill_the_daemon(self):
        import subprocess
        doc = visio_bridge.load_doc(self.path)
        sid = doc.add_shape(1, 1, 1, 1.5, 1, "A")
        doc.save(backup=False)
        visio_bridge.forget_doc(self.path)

        # A real child process: the reply used to be UTF-8 encoded, and a lone
        # surrogate made json.dumps raise, which killed the daemon mid-request.
        request = ('{"action":"set_text","path":%s,"shape_id":%s,"text":"A\\ud800B"}'
                   % (json.dumps(self.path), json.dumps(sid)))
        proc = subprocess.run(
            [sys.executable, os.path.join(ENGINE, "visio_bridge.py"), "--serve"],
            input=request + "\n" + json.dumps({"action": "ping"}) + "\n",
            capture_output=True, text=True, encoding="utf-8", errors="replace")
        replies = [line for line in proc.stdout.strip().split("\n") if line.strip()]
        self.assertEqual(len(replies), 2,
                         "the daemon died on a lone surrogate: %r / %r" % (proc.stdout, proc.stderr))
        self.assertTrue(json.loads(replies[0]).get("ok"), replies[0])
        self.assertTrue(json.loads(replies[1]).get("ok"), replies[1])

        visio_bridge.forget_doc(self.path)
        state = call({"action": "open", "path": self.path})
        self.assertTrue(state.get("ok"), state)
        self.assertEqual([s["text"] for s in state["shapes"] if s["id"] == sid], ["AB"])

    # ---- hostile packages and failing writes ---------------------------
    def test_a_non_zip_file_is_a_clean_error(self):
        bogus = os.path.join(OUT, "bogus.vsdx")
        with open(bogus, "wb") as fh:
            fh.write(b"not a zip at all")
        self.assertCleanError(call({"action": "open", "path": bogus}), "not a .vsdx package")

    def test_an_oversized_package_is_refused_before_it_is_loaded(self):
        import vsdx_core
        saved = vsdx_core.MAX_TOTAL_BYTES
        vsdx_core.MAX_TOTAL_BYTES = 100          # every real drawing is larger
        try:
            with self.assertRaises(vsdx_core.VsdxError):
                vsdx_core.Vsdx(self.path)
        finally:
            vsdx_core.MAX_TOTAL_BYTES = saved

    def test_a_failed_save_leaves_no_tmp_and_says_why(self):
        # A read-only drawing is not portable as a trigger: on POSIX, rename() over
        # a read-only file still succeeds when the folder is writable. Fail the
        # final replace instead, which is what a lock or a full disk looks like.
        import vsdx_core
        doc = visio_bridge.load_doc(self.path)
        sid = doc.add_shape(1, 1, 1, 1.5, 1, "A")
        doc.save(backup=False)
        visio_bridge.forget_doc(self.path)

        def refuse(*_args, **_kwargs):
            raise PermissionError(13, "denied by the test")

        original = vsdx_core._replace_with_retry
        vsdx_core._replace_with_retry = refuse
        try:
            result = call({"action": "set_text", "path": self.path, "shape_id": sid, "text": "x"})
            self.assertCleanError(result, "cannot write")
        finally:
            vsdx_core._replace_with_retry = original
        leftovers = [n for n in os.listdir(OUT) if n.endswith(".tmp")]
        self.assertEqual(leftovers, [], "a failed save left %r behind" % leftovers)

    # ---- cell and create guards ----------------------------------------
    def test_text_in_a_numeric_cell_is_refused(self):
        doc = visio_bridge.load_doc(self.path)
        sid = doc.add_shape(1, 1, 1, 1.5, 1, "A")
        doc.save(backup=False)
        visio_bridge.forget_doc(self.path)
        self.assertCleanError(call({"action": "set_cells", "path": self.path, "shape_id": sid,
                                    "cells": {"Width": "abc"}}), "must be a number")
        self.assertCleanError(call({"action": "set_cells", "path": self.path, "shape_id": sid,
                                    "cells": {"Width": "-2"}}), "greater than 0")
        ok = call({"action": "set_cells", "path": self.path, "shape_id": sid, "cells": {"Width": "2.5"}})
        self.assertTrue(ok.get("ok"), ok)

    def test_create_overwrite_keeps_a_backup(self):
        before = set(n for n in os.listdir(OUT) if ".bak-" in n)
        result = call({"action": "create", "dir": OUT, "name": "drawing",
                       "width": 8, "height": 6, "overwrite": True})
        self.assertTrue(result.get("ok"), result)
        added = [n for n in os.listdir(OUT) if ".bak-" in n and n not in before]
        self.assertTrue(added, "overwriting a drawing left no .bak next to it")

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
