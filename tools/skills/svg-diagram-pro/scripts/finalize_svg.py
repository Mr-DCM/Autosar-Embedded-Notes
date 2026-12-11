#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
finalize_svg.py — One-command QA & PNG preview closure for svg-diagram-pro (v1.1.0).
Runs in fail-fast order:
  1. verify_svg.py (UTF-8 no BOM, XML, viewBox clipping, native card overflow & text overlap)
  2. audit_svg_aesthetics.py --strict (line crossings, edge-through-card, text-on-edge, aspect ratio)
  3. render_svg_gallery.py --single (headless browser PNG export for mandatory visual review)

Usage:
  python finalize_svg.py <target.svg> [--out-dir <dir>] [--clean] [--scale 2] [--no-render] [--json]
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


def run_step(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)


def emit(receipt: dict, as_json: bool) -> None:
    if as_json:
        print(json.dumps(receipt, ensure_ascii=False, indent=2))
        return
    status = "PASS" if receipt["ok"] else "FAIL"
    print(f"[{status}] {receipt['target']} | failed_gate={receipt['failed_gate'] or 'none'}")
    if receipt.get("aesthetics"):
        a = receipt["aesthetics"]
        print(
            f"  Aesthetics: Tier {a.get('tier')} ({a.get('w')}x{a.get('h')}, hw={a.get('hw_ratio')}, "
            f"x={a.get('crossings')}, card={a.get('edge_card_hits')}, txt={a.get('text_edge_hits')})"
        )
    if receipt.get("png"):
        print(f"  Preview PNG: {receipt['png']} (visual_review={receipt['visual_review']})")
    elif receipt.get("visual_review"):
        print(f"  Visual Review: {receipt['visual_review']}")
    for err in receipt.get("errors", []):
        print(f"  ERROR: {err}")


def main() -> int:
    ap = argparse.ArgumentParser(description="One-command QA & preview closure for SVG diagrams.")
    ap.add_argument("target", help="Path to target .svg file")
    ap.add_argument("--out-dir", default="./svg_preview", help="Output directory for PNG preview (default ./svg_preview)")
    ap.add_argument("--clean", action="store_true", help="Export borderless clean PNG (for PPT/Word/Docs)")
    ap.add_argument("--scale", type=float, default=1.0, help="Device scale factor (e.g. 2 for Retina PNG)")
    ap.add_argument("--no-render", action="store_true", help="Skip headless browser PNG export (static gates only)")
    ap.add_argument("--json", action="store_true", help="Emit compact structured JSON receipt")
    args = ap.parse_args()

    target = Path(args.target)
    scripts_dir = Path(__file__).resolve().parent
    receipt: dict = {
        "ok": False,
        "target": target.as_posix(),
        "failed_gate": None,
        "gates": {"verify": "pending", "aesthetics": "pending", "render": "pending"},
        "aesthetics": None,
        "png": None,
        "visual_review": "not_run",
        "errors": [],
    }

    if not target.is_file() or target.suffix.lower() != ".svg":
        receipt["failed_gate"] = "input"
        receipt["errors"].append(f"SVG file not found: {target}")
        emit(receipt, args.json)
        return 2

    # Gate 1: verify_svg.py
    p1 = run_step([sys.executable, str(scripts_dir / "verify_svg.py"), str(target)])
    if p1.returncode != 0:
        receipt["failed_gate"] = "verify"
        receipt["gates"]["verify"] = "fail"
        lines = [ln.strip() for ln in (p1.stdout + "\n" + p1.stderr).splitlines() if ln.strip()]
        receipt["errors"].extend(lines[-12:])
        emit(receipt, args.json)
        return 1
    receipt["gates"]["verify"] = "pass"

    # Gate 2: audit_svg_aesthetics.py --strict --json-stdout
    p2 = run_step(
        [sys.executable, str(scripts_dir / "audit_svg_aesthetics.py"), "--strict", "--json-stdout", str(target)]
    )
    try:
        arr = json.loads(p2.stdout)
        if isinstance(arr, list) and arr:
            receipt["aesthetics"] = arr[0]
    except Exception:
        pass
    if p2.returncode != 0:
        receipt["failed_gate"] = "aesthetics"
        receipt["gates"]["aesthetics"] = "fail"
        if receipt["aesthetics"] and receipt["aesthetics"].get("flags"):
            receipt["errors"].append("Aesthetics flags: " + ", ".join(receipt["aesthetics"]["flags"]))
        elif p2.stderr.strip():
            receipt["errors"].append(p2.stderr.strip())
        emit(receipt, args.json)
        return 1
    receipt["gates"]["aesthetics"] = "pass"

    # Gate 3: render_svg_gallery.py --single
    if args.no_render:
        receipt["gates"]["render"] = "skipped"
        receipt["visual_review"] = "skipped_by_flag"
        receipt["ok"] = True
        emit(receipt, args.json)
        return 0

    out_dir = Path(args.out_dir)
    cmd3 = [
        sys.executable,
        str(scripts_dir / "render_svg_gallery.py"),
        "--single",
        "--out-dir",
        str(out_dir),
        "--scale",
        str(args.scale),
    ]
    if args.clean:
        cmd3.append("--clean")
    cmd3.append(str(target))
    p3 = run_step(cmd3)
    if p3.returncode != 0:
        err_text = (p3.stderr + "\n" + p3.stdout).strip()
        if "No Chromium-based browser" in err_text:
            receipt["gates"]["render"] = "skipped_no_browser"
            receipt["visual_review"] = "skipped_no_browser"
            receipt["ok"] = True
            receipt["errors"].append("Static gates passed, but headless browser not found; visual review skipped.")
            emit(receipt, args.json)
            return 0
        receipt["failed_gate"] = "render"
        receipt["gates"]["render"] = "fail"
        receipt["errors"].append(err_text or "PNG render failed")
        emit(receipt, args.json)
        return 1

    png_path = (out_dir / f"{target.stem}.png").resolve()
    receipt["gates"]["render"] = "pass"
    receipt["png"] = png_path.as_posix()
    receipt["visual_review"] = "pending_inspection"
    receipt["ok"] = True
    emit(receipt, args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
