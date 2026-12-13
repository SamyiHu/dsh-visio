#!/usr/bin/env python
"""Fetch open-source real Microsoft Visio (.vsdx) test files and scan engine compatibility.

Downloads Apache-2.0 `.vsdx` fixtures from `apache/poi` (`test-data/diagram`) into
gitignored `tests/_out/corpus/apache-poi/`, then runs a 4-stage compatibility scan:
  1. Parse & Inspect (`Vsdx`, `pages`, `shapes`, `text`, `validate`, `preview_gaps`)
  2. SVG Render (`to_svg` + XML well-formedness check across all pages)
  3. PNG Rasterize (`svg_raster.rasterize` on page 1, saved to `tests/_out/corpus/rendered/`)
  4. Round-trip Edit & Save (edit shape text on copy, save, reopen, verify ZIP parts & SVG)

Usage:
  python scripts/check_real_visio.py --fetch-only
  python scripts/check_real_visio.py --offline
  python scripts/check_real_visio.py
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
import traceback
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = os.path.join(ROOT, "engine")
sys.path.insert(0, ENGINE)

import svg_raster  # noqa: E402
import visio_bridge  # noqa: E402
from vsdx_core import Vsdx  # noqa: E402

CORPUS_ROOT = os.path.join(ROOT, "tests", "_corpus")
POI_DIR = os.path.join(CORPUS_ROOT, "apache-poi")
RENDERED_DIR = os.path.join(CORPUS_ROOT, "rendered")
ROUNDTRIP_DIR = os.path.join(CORPUS_ROOT, "roundtrip")

POI_API = "https://api.github.com/repos/apache/poi/contents/test-data/diagram"
POI_RAW_BASE = "https://raw.githubusercontent.com/apache/poi/trunk/test-data/diagram"
POI_KNOWN_VSDX = [
    "60489.vsdx",
    "60973.vsdx",
    "github260.vsdx",
    "test.vsdx",
    "test_text_extraction.vsdx",
    "clusterfuzz-testcase-minimized-POIVisioFuzzer-4513310052515840.vsdx",
    "clusterfuzz-testcase-minimized-POIVisioFuzzer-5026516754628608.vsdx",
    "clusterfuzz-testcase-minimized-POIVisioFuzzer-5313947071217664.vsdx",
    "clusterfuzz-testcase-minimized-POIVisioFuzzer-5492358185353216.vsdx",
    "clusterfuzz-testcase-minimized-POIVisioFuzzer-5842659694215168.vsdx",
    "clusterfuzz-testcase-minimized-POIVisioFuzzer-5981064948219904.vsdx",
    "clusterfuzz-testcase-minimized-POIVisioFuzzer-6312416206454784.vsdx",
    "clusterfuzz-testcase-minimized-POIVisioFuzzer-6358126418591744.vsdx",
]


def _http_get(url: str) -> bytes:
    headers = {
        "User-Agent": "dsh-visio-corpus-check",
        "Accept": "application/vnd.github+json",
    }
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {tok}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def fetch_poi_corpus(refresh: bool = False) -> list[str]:
    os.makedirs(POI_DIR, exist_ok=True)
    pairs = []
    try:
        raw = _http_get(POI_API)
        items = json.loads(raw.decode("utf-8"))
        for item in sorted(items, key=lambda x: x.get("name", "")):
            name = str(item.get("name", ""))
            if name.lower().endswith(".vsdx") and item.get("download_url"):
                pairs.append((name, item["download_url"]))
    except Exception:
        pairs = [(n, f"{POI_RAW_BASE}/{n}") for n in POI_KNOWN_VSDX]
    downloaded = []
    for name, url in pairs:
        dest = os.path.join(POI_DIR, name)
        if not refresh and os.path.exists(dest) and os.path.getsize(dest) > 0:
            downloaded.append(dest)
            continue
        data = _http_get(url)
        with open(dest, "wb") as fh:
            fh.write(data)
        print(f"fetched {name} ({len(data)} bytes)")
        downloaded.append(dest)
    print(f"corpus ready: {len(downloaded)} .vsdx file(s) in {POI_DIR}")
    return downloaded


def _collect_local_vsdx() -> list[str]:
    found = []
    if not os.path.isdir(CORPUS_ROOT):
        return found
    for dirpath, dirnames, filenames in os.walk(CORPUS_ROOT):
        dirnames[:] = [d for d in dirnames if d not in ("rendered", "roundtrip")]
        for name in sorted(filenames):
            if name.lower().endswith(".vsdx"):
                found.append(os.path.join(dirpath, name))
    return sorted(found)


def scan_file(path: str) -> dict:
    name = os.path.basename(path)
    stem = os.path.splitext(name)[0]
    rec = {
        "name": name,
        "rel": os.path.relpath(path, CORPUS_ROOT).replace("\\", "/"),
        "size_kb": round(os.path.getsize(path) / 1024.0, 1),
        "pages": 0,
        "shapes": 0,
        "parse_ok": False,
        "svg_ok": False,
        "png_ok": False,
        "roundtrip_ok": False,
        "validate_errors": None,
        "validate_warnings": None,
        "preview_gaps": [],
        "timings_ms": {},
        "errors": [],
        "rendered_png": None,
    }

    # 1. Parse & Inspect
    t0 = time.perf_counter()
    doc = None
    try:
        doc = Vsdx(path)
        rec["pages"] = len(doc.pages)
        total_shapes = 0
        gaps_seen = {}
        for p in range(1, rec["pages"] + 1):
            shs = doc.shapes(p)
            total_shapes += len(shs)
            for gap in (doc.preview_gaps(p) or []):
                k = gap.get("kind", "unknown")
                gaps_seen[k] = gaps_seen.get(k, 0) + int(gap.get("count") or 1)
        rec["shapes"] = total_shapes
        rec["preview_gaps"] = [{"kind": k, "count": v} for k, v in sorted(gaps_seen.items())]
        val = visio_bridge.handle({"action": "validate", "path": path, "page": 1})
        rec["validate_errors"] = val["counts"]["error"]
        rec["validate_warnings"] = val["counts"]["warn"]
        visio_bridge.handle({"action": "text", "path": path})
        rec["parse_ok"] = True
    except Exception as exc:
        rec["errors"].append(f"parse: {type(exc).__name__}: {exc}\n{traceback.format_exc(limit=4)}")
    rec["timings_ms"]["parse"] = round((time.perf_counter() - t0) * 1000.0, 1)

    if not rec["parse_ok"] or doc is None:
        return rec

    # 2. SVG Render (all pages)
    t1 = time.perf_counter()
    first_svg = None
    try:
        for p in range(1, rec["pages"] + 1):
            svg = doc.to_svg(p, interactive=False, background=True)
            ET.fromstring(svg)
            if p == 1:
                first_svg = svg
        rec["svg_ok"] = True
    except Exception as exc:
        rec["errors"].append(f"svg: {type(exc).__name__}: {exc}\n{traceback.format_exc(limit=4)}")
    rec["timings_ms"]["svg"] = round((time.perf_counter() - t1) * 1000.0, 1)

    # 3. PNG Rasterize (page 1)
    t2 = time.perf_counter()
    if rec["svg_ok"] and first_svg:
        try:
            os.makedirs(RENDERED_DIR, exist_ok=True)
            out_png = os.path.join(RENDERED_DIR, f"{stem}_p1.png")
            img = svg_raster.rasterize(first_svg, scale=96)
            img.save(out_png)
            rec["png_ok"] = os.path.exists(out_png) and os.path.getsize(out_png) > 0
            rec["rendered_png"] = os.path.relpath(out_png, CORPUS_ROOT).replace("\\", "/")
        except Exception as exc:
            rec["errors"].append(f"png: {type(exc).__name__}: {exc}")
    rec["timings_ms"]["png"] = round((time.perf_counter() - t2) * 1000.0, 1)

    # 4. Round-trip Edit & Save
    t3 = time.perf_counter()
    try:
        os.makedirs(ROUNDTRIP_DIR, exist_ok=True)
        copy_path = os.path.join(ROUNDTRIP_DIR, name)
        shutil.copy2(path, copy_path)
        with zipfile.ZipFile(path, "r") as z0:
            orig_media_masters = {
                n for n in z0.namelist()
                if n.startswith(("visio/media/", "visio/masters/"))
            }
        doc_rw = Vsdx(copy_path)
        p1_shapes = doc_rw.shapes(1)
        editable = next((s for s in p1_shapes if not s.get("connector")), None)
        if editable is not None:
            doc_rw.set_text(editable["id"], (editable.get("text") or "") + " [rt]", page=1)
        doc_rw.save(backup=False)
        doc_re = Vsdx(copy_path)
        if len(doc_re.pages) != rec["pages"]:
            raise RuntimeError(f"page count drifted: {rec['pages']} -> {len(doc_re.pages)}")
        with zipfile.ZipFile(copy_path, "r") as z1:
            after_names = set(z1.namelist())
        missing = sorted(orig_media_masters - after_names)
        if missing:
            raise RuntimeError(f"lost zip parts on save: {missing[:5]}")
        svg_re = doc_re.to_svg(1, interactive=False, background=True)
        ET.fromstring(svg_re)
        rec["roundtrip_ok"] = True
    except Exception as exc:
        rec["errors"].append(f"roundtrip: {type(exc).__name__}: {exc}\n{traceback.format_exc(limit=4)}")
    rec["timings_ms"]["roundtrip"] = round((time.perf_counter() - t3) * 1000.0, 1)

    return rec


def write_reports(results: list[dict]) -> None:
    os.makedirs(CORPUS_ROOT, exist_ok=True)
    gap_totals: dict[str, int] = {}
    for r in results:
        for g in r["preview_gaps"]:
            gap_totals[g["kind"]] = gap_totals.get(g["kind"], 0) + g["count"]

    summary = {
        "total": len(results),
        "parse_ok": sum(1 for r in results if r["parse_ok"]),
        "svg_ok": sum(1 for r in results if r["svg_ok"]),
        "png_ok": sum(1 for r in results if r["png_ok"]),
        "roundtrip_ok": sum(1 for r in results if r["roundtrip_ok"]),
        "gap_totals": gap_totals,
        "results": results,
    }
    with open(os.path.join(CORPUS_ROOT, "report.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2)

    lines = [
        "# Real Visio (.vsdx) Corpus Compatibility Report",
        "",
        f"- **Files scanned**: {summary['total']}",
        f"- **Parse & Validate**: {summary['parse_ok']}/{summary['total']}",
        f"- **SVG Render (all pages, valid XML)**: {summary['svg_ok']}/{summary['total']}",
        f"- **PNG Rasterize (page 1)**: {summary['png_ok']}/{summary['total']}",
        f"- **Round-trip Edit + Save**: {summary['roundtrip_ok']}/{summary['total']}",
        "",
        "## Preview Gaps Summary",
        "",
    ]
    if gap_totals:
        for k, v in sorted(gap_totals.items(), key=lambda kv: -kv[1]):
            lines.append(f"- `{k}`: {v}")
    else:
        lines.append("- None")

    lines += [
        "",
        "## Per-File Results",
        "",
        "| File | KB | Pages | Shapes | Parse | SVG | PNG | Round-trip | Val Err/Warn | Gaps | Time (ms) |",
        "|---|---:|---:|---:|:---:|:---:|:---:|:---:|---:|---|---:|",
    ]
    for r in results:
        t_all = round(sum(r["timings_ms"].values()), 1)
        val_s = "-" if r["validate_errors"] is None else f"{r['validate_errors']}/{r['validate_warnings']}"
        gaps_s = ", ".join(f"{g['kind']}x{g['count']}" for g in r["preview_gaps"]) or "-"
        png_cell = f"[ok]({r['rendered_png']})" if r["png_ok"] and r["rendered_png"] else ("ok" if r["png_ok"] else "FAIL")
        lines.append(
            f"| `{r['name']}` | {r['size_kb']} | {r['pages']} | {r['shapes']} "
            f"| {'ok' if r['parse_ok'] else 'FAIL'} | {'ok' if r['svg_ok'] else 'FAIL'} "
            f"| {png_cell} | {'ok' if r['roundtrip_ok'] else 'FAIL'} "
            f"| {val_s} | {gaps_s} | {t_all} |"
        )

    failures = [r for r in results if r["errors"]]
    if failures:
        lines += ["", "## Failures & Stack Traces", ""]
        for r in failures:
            lines.append(f"### `{r['name']}`")
            for err in r["errors"]:
                lines.append("```text")
                lines.append(err.strip())
                lines.append("```")

    md_path = os.path.join(CORPUS_ROOT, "report.md")
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"\nReport written to {md_path}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Real Visio (.vsdx) corpus compatibility scanner")
    parser.add_argument("--fetch-only", action="store_true", help="Only fetch the corpus and exit")
    parser.add_argument("--offline", action="store_true", help="Skip downloading; scan cached files only")
    parser.add_argument("--refresh", action="store_true", help="Re-download corpus files")
    args = parser.parse_args()

    if not args.offline:
        fetch_poi_corpus(refresh=args.refresh)
    if args.fetch_only:
        return 0

    files = _collect_local_vsdx()
    if not files:
        print("No .vsdx files found in tests/_out/corpus/. Run without --offline first.", file=sys.stderr)
        return 1

    results = []
    for path in files:
        r = scan_file(path)
        results.append(r)
        status = "OK  " if (r["parse_ok"] and r["svg_ok"] and r["png_ok"] and r["roundtrip_ok"]) else "WARN"
        gaps = ",".join(f"{g['kind']}x{g['count']}" for g in r["preview_gaps"])
        print(
            f"{status} {r['name']:<38} p={r['pages']} s={r['shapes']:<4} "
            f"parse={'Y' if r['parse_ok'] else 'N'} svg={'Y' if r['svg_ok'] else 'N'} "
            f"png={'Y' if r['png_ok'] else 'N'} rt={'Y' if r['roundtrip_ok'] else 'N'}"
            + (f"  gaps=[{gaps}]" if gaps else "")
        )

    write_reports(results)
    bad = sum(1 for r in results if not (r["parse_ok"] and r["svg_ok"] and r["roundtrip_ok"]))
    print(f"\nSummary: {len(results) - bad}/{len(results)} passed core checks (parse+svg+roundtrip)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
