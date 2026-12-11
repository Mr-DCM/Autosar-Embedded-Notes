#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
compose_hybrid_png.py — Route D Hybrid 3D-Base + Deterministic SVG Overlay Composer (svg-diagram-pro v1.2.0).

Embeds a local raster base image (.jpg/.png/.webp — from AI 3D cutaway, CAD, datasheet, or oscilloscope)
as a self-contained base64 data URI inside a deterministic SVG overlay template, optionally validates the
SVG overlay with verify_svg.py, and renders a crisp borderless 2x Retina PNG via render_svg_gallery.py.

Safety:
  - Auto-detects true image MIME from magic bytes (never blindly trusts file extensions).
  - Detects corporate encryption header (%TSD-Header-) BEFORE processing and exits cleanly with code 3
    without attempting decryption or emitting broken image output.

Usage:
  python compose_hybrid_png.py --base <base.jpg|png|webp> --overlay <overlay.svg> --out <output.png>
                               [--scale 2] [--keep-svg <self_contained.svg>] [--verify]
"""
from __future__ import annotations

import argparse
import base64
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PLACEHOLDER = "{{BASE_IMAGE_DATA_URI}}"


def detect_image_mime(raw: bytes) -> str | None:
    if raw.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    return None


def inject_data_uri(svg_text: str, data_uri: str) -> tuple[str, bool]:
    # Replace strictly inside <image ... href="..."> so explanatory <text> mentioning the token is never touched
    ph_pat = re.compile(
        r'(<image\b[^>]*?\b(?:xlink:)?href=")' + re.escape(PLACEHOLDER) + r'(")',
        re.IGNORECASE,
    )
    new_text, count = ph_pat.subn(lambda m: f"{m.group(1)}{data_uri}{m.group(2)}", svg_text, count=1)
    if count > 0:
        return new_text, True
    # Fallback: replace first <image ... href="..."> attribute
    pattern = re.compile(r'(<image\b[^>]*?\b(?:xlink:)?href=")([^"]*)(")', re.IGNORECASE)
    new_text, count = pattern.subn(lambda m: f"{m.group(1)}{data_uri}{m.group(3)}", svg_text, count=1)
    return new_text, count > 0


def run_tool(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)


def main() -> int:
    ap = argparse.ArgumentParser(description="Compose 3D/raster base image + deterministic SVG overlay into Retina PNG.")
    ap.add_argument("--base", required=True, help="Path to raster base image (.jpg/.png/.webp)")
    ap.add_argument("--overlay", required=True, help="Path to SVG overlay file (containing {{BASE_IMAGE_DATA_URI}} or <image href=...>)")
    ap.add_argument("--out", required=True, help="Output PNG file path")
    ap.add_argument("--scale", type=float, default=2.0, help="Device scale factor for PNG export (default 2.0)")
    ap.add_argument("--keep-svg", help="Optional path to save the self-contained composed SVG source")
    ap.add_argument("--verify", action="store_true", help="Run verify_svg.py on the composed SVG before PNG export")
    args = ap.parse_args()

    base_path = Path(args.base)
    overlay_path = Path(args.overlay)
    out_path = Path(args.out)
    scripts_dir = Path(__file__).resolve().parent

    if not base_path.is_file():
        print(f"[ERROR] Base image not found: {base_path}", file=sys.stderr)
        return 2
    if not overlay_path.is_file():
        print(f"[ERROR] Overlay SVG not found: {overlay_path}", file=sys.stderr)
        return 2

    raw_base = base_path.read_bytes()
    if raw_base.startswith(b"%TSD-Header-"):
        print(
            f"[ENCRYPTED] Base image has corporate encryption header (%TSD-Header-): {base_path.as_posix()}\n"
            "Stop and let the user handle decryption per corporate policy before retrying.",
            file=sys.stderr,
        )
        return 3

    mime = detect_image_mime(raw_base)
    if not mime:
        print(
            f"[ERROR] Unsupported or corrupted base image magic bytes ({raw_base[:12].hex()}): {base_path}",
            file=sys.stderr,
        )
        return 2

    raw_overlay = overlay_path.read_bytes()
    if raw_overlay.startswith(b"%TSD-Header-"):
        print(
            f"[ENCRYPTED] Overlay SVG has corporate encryption header (%TSD-Header-): {overlay_path.as_posix()}",
            file=sys.stderr,
        )
        return 3
    if raw_overlay.startswith(b"\xef\xbb\xbf"):
        print(f"[ERROR] Overlay SVG has UTF-8 BOM (must be UTF-8 without BOM): {overlay_path}", file=sys.stderr)
        return 1

    svg_text = raw_overlay.decode("utf-8", errors="replace")
    b64 = base64.b64encode(raw_base).decode("ascii")
    data_uri = f"data:{mime};base64,{b64}"
    composed_svg, replaced = inject_data_uri(svg_text, data_uri)
    if not replaced:
        print(
            f"[ERROR] Neither '{PLACEHOLDER}' nor an <image href=\"...\"> element was found in {overlay_path}",
            file=sys.stderr,
        )
        return 2

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        work_svg = tmp_dir / f"{out_path.stem}.svg"
        work_svg.write_text(composed_svg, encoding="utf-8")

        if args.verify:
            p_ver = run_tool([sys.executable, str(scripts_dir / "verify_svg.py"), str(work_svg)])
            if p_ver.returncode != 0:
                print(p_ver.stdout.strip(), file=sys.stderr)
                if p_ver.stderr.strip():
                    print(p_ver.stderr.strip(), file=sys.stderr)
                return 1

        if args.keep_svg:
            keep_path = Path(args.keep_svg)
            keep_path.parent.mkdir(parents=True, exist_ok=True)
            keep_path.write_text(composed_svg, encoding="utf-8")

        render_dir = tmp_dir / "png_out"
        p_ren = run_tool(
            [
                sys.executable,
                str(scripts_dir / "render_svg_gallery.py"),
                "--single",
                "--clean",
                "--scale",
                str(args.scale),
                "--out-dir",
                str(render_dir),
                str(work_svg),
            ]
        )
        if p_ren.returncode != 0:
            print((p_ren.stderr or p_ren.stdout).strip(), file=sys.stderr)
            return p_ren.returncode

        produced = render_dir / f"{work_svg.stem}.png"
        if not produced.is_file():
            print(f"[ERROR] Expected PNG not produced: {produced}", file=sys.stderr)
            return 1

        out_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(produced, out_path)
        print(
            f"[HYBRID-PNG] {out_path.as_posix()} ({out_path.stat().st_size} B, base={mime}, scale={args.scale:g}x)"
        )
        return 0


if __name__ == "__main__":
    sys.exit(main())
