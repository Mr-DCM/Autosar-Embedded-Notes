#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_svg_gallery.py — Cross-platform Headless Chromium/Edge SVG-to-PNG renderer (svg-diagram-pro).
Supports:
  1. Single-file PNG export for visual QA or clean Retina presentation export (--clean --scale 2):
     python render_svg_gallery.py --single [--clean] [--scale 2] --out-dir <dir> <a.svg> [b.svg ...]
  2. Directory contact-sheet gallery (groups by subdirectory if _assets/svg/ exists, else flat directory):
     python render_svg_gallery.py --gallery <dir> [--groups ...] [--per-page 12] --out-dir <dir>
"""

from __future__ import annotations

import argparse
import html
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BROWSER_CANDIDATES = [
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
    Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
    Path("/usr/bin/google-chrome"),
    Path("/usr/bin/chromium"),
    Path("/usr/bin/chromium-browser"),
]

CJK_FONT_STACK = '"Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "Segoe UI", sans-serif'


def find_browser() -> Path:
    for p in BROWSER_CANDIDATES:
        if p.exists():
            return p
    for name in ("chrome", "google-chrome", "chromium", "chromium-browser", "msedge"):
        found = shutil.which(name)
        if found:
            return Path(found)
    raise FileNotFoundError("No Chromium/Chrome/Edge browser found on system.")


def parse_svg_dims(svg_path: Path) -> tuple[int, int]:
    raw = svg_path.read_text(encoding="utf-8", errors="ignore")
    m = re.search(r'viewBox="([0-9.-]+)\s+([0-9.-]+)\s+([0-9.]+)\s+([0-9.]+)"', raw)
    if m:
        return max(100, int(math.ceil(float(m.group(3))))), max(60, int(math.ceil(float(m.group(4)))))
    mw = re.search(r'\bwidth="([0-9.]+)', raw)
    mh = re.search(r'\bheight="([0-9.]+)', raw)
    w = int(math.ceil(float(mw.group(1)))) if mw else 900
    h = int(math.ceil(float(mh.group(1)))) if mh else 600
    return max(100, w), max(60, h)


def screenshot_html(
    browser: Path, html_path: Path, out_png: Path, width: int, height: int, scale: float = 1.0, extra_h: int = 140
) -> None:
    out_png.parent.mkdir(parents=True, exist_ok=True)
    url = html_path.resolve().as_uri()
    is_edge = "msedge" in browser.name.lower()
    with tempfile.TemporaryDirectory(prefix="svg_render_prof_") as prof_dir:
        cmd = [
            str(browser),
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            "--allow-file-access-from-files",
            f"--user-data-dir={prof_dir}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-sync",
            "--disable-background-networking",
            "--disable-extensions",
            "--disable-component-update",
            "--disable-default-apps",
            "--mute-audio",
            "--inprivate" if is_edge else "--incognito",
            "--disable-features=msEdgeAccountConsistency,msImplicitSignIn,SigninIntercept",
            f"--force-device-scale-factor={scale:g}",
            f"--window-size={width},{height + extra_h}",
            f"--screenshot={out_png.resolve()}",
            url,
        ]
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            creationflags=creationflags,
        )
        if res.returncode != 0 or not out_png.exists():
            raise RuntimeError(f"Browser screenshot failed ({res.returncode}): {res.stderr[:300]}")


def render_single_svgs(
    browser: Path, svg_paths: list[Path], out_dir: Path, clean: bool = False, scale: float = 1.0
) -> int:
    for sp in svg_paths:
        if not sp.is_file():
            print(f"[ERROR] SVG file not found: {sp}", file=sys.stderr)
            return 2

    out_dir.mkdir(parents=True, exist_ok=True)
    seen_stems: dict[str, int] = {}
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        for idx, sp in enumerate(svg_paths):
            w, h = parse_svg_dims(sp)
            img_url = sp.resolve().as_uri()
            page = tmp_dir / f"s_{idx}.html"
            count = seen_stems.get(sp.stem, 0)
            seen_stems[sp.stem] = count + 1
            out_name = f"{sp.stem}.png" if count == 0 else f"{sp.stem}_{count + 1}.png"
            out_png = out_dir / out_name

            if clean:
                cw, ch = w, h
                page.write_text(
                    f"""<!doctype html><html><head><meta charset="utf-8"><style>
                    html, body {{ margin:0; padding:0; width:{w}px; height:{h}px; overflow:hidden; background:#FFFFFF; }}
                    img {{ display:block; width:{w}px; height:{h}px; }}
                    </style></head><body><img src="{img_url}"></body></html>""",
                    encoding="utf-8",
                )
                screenshot_html(browser, page, out_png, cw, ch, scale=scale, extra_h=0)
                print(f"[PNG-CLEAN] {out_png.as_posix()} ({int(cw*scale)}x{int(ch*scale)} @ {scale:g}x)")
            else:
                pad = 24
                cw = min(1800, w + pad * 2)
                ch = min(3200, h + pad * 2 + 28)
                page.write_text(
                    f"""<!doctype html><html><head><meta charset="utf-8"><style>
                    body {{ margin:0; padding:{pad}px; background:#FFFFFF; font-family:{CJK_FONT_STACK}; }}
                    .cap {{ font-size:13px; color:#1F3A5F; font-weight:700; margin-bottom:8px; }}
                    img {{ display:block; max-width:100%; height:auto; border:1px solid #DCE4EE; }}
                    </style></head><body>
                    <div class="cap">{html.escape(sp.name)} ({w}x{h})</div>
                    <img src="{img_url}">
                    </body></html>""",
                    encoding="utf-8",
                )
                screenshot_html(browser, page, out_png, cw, ch, scale=scale)
                print(f"[PNG] {out_png.as_posix()} ({int(cw*scale)}x{int(ch*scale)} @ {scale:g}x)")
    return 0


def render_directory_gallery(
    browser: Path, root_dir: Path, out_dir: Path, group_filter: list[str] | None, per_page: int = 12
) -> int:
    if not root_dir.is_dir():
        print(f"[ERROR] Gallery directory not found: {root_dir}", file=sys.stderr)
        return 2

    out_dir.mkdir(parents=True, exist_ok=True)
    asset_groups = sorted([d for d in root_dir.iterdir() if d.is_dir() and (d / "_assets" / "svg").is_dir()])
    generic_groups = sorted(
        [d for d in root_dir.iterdir() if d.is_dir() and any(d.rglob("*.svg"))]
    )
    if group_filter:
        matched: list[tuple[str, list[Path]]] = []
        for g in generic_groups:
            if g.name in group_filter:
                svg_dir = g / "_assets" / "svg"
                svgs = sorted(svg_dir.glob("*.svg")) if svg_dir.is_dir() else sorted(g.rglob("*.svg"))
                matched.append((g.name, svgs))
        if not matched:
            print(f"[ERROR] No subdirectory matched filter: {group_filter}", file=sys.stderr)
            return 1
        groups = matched
    elif asset_groups:
        groups = [(g.name, sorted((g / "_assets" / "svg").glob("*.svg"))) for g in asset_groups]
    else:
        groups = [(root_dir.name or "gallery", sorted(root_dir.rglob("*.svg")))]

    index_lines = ["# SVG Gallery Index\n"]
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        for g_name, svgs in groups:
            if not svgs:
                continue
            pages = math.ceil(len(svgs) / per_page)
            index_lines.append(f"## {g_name} ({len(svgs)} SVGs, {pages} sheet(s))\n")
            for p_idx in range(pages):
                batch = svgs[p_idx * per_page : (p_idx + 1) * per_page]
                cols = 3
                rows = math.ceil(len(batch) / cols)
                card_w, card_h = 560, 420
                gap = 16
                pad = 20
                page_w = pad * 2 + cols * card_w + (cols - 1) * gap
                page_h = pad * 2 + 44 + rows * card_h + (rows - 1) * gap

                cards_html = []
                for j, sp in enumerate(batch):
                    num = p_idx * per_page + j + 1
                    w, h = parse_svg_dims(sp)
                    img_url = sp.resolve().as_uri()
                    badge = f"#{num:02d} {sp.stem} ({w}x{h})"
                    cards_html.append(
                        f'<div class="card"><div class="hd">{html.escape(badge)}</div>'
                        f'<div class="bd"><img src="{img_url}"></div></div>'
                    )
                    index_lines.append(f"- `#{num:02d}` `{sp.relative_to(root_dir).as_posix()}` ({w}x{h})")

                page_html = tmp_dir / f"{g_name}_{p_idx+1}.html"
                page_html.write_text(
                    f"""<!doctype html><html><head><meta charset="utf-8"><style>
                    * {{ box-sizing:border-box; }}
                    body {{ margin:0; padding:{pad}px; background:#F1F5F9; font-family:{CJK_FONT_STACK}; }}
                    h1 {{ margin:0 0 12px 0; font-size:20px; color:#1F3A5F; }}
                    .grid {{ display:grid; grid-template-columns:repeat({cols}, {card_w}px); gap:{gap}px; }}
                    .card {{ width:{card_w}px; height:{card_h}px; background:#FFFFFF; border:1.5px solid #CBD5E1; border-radius:8px; display:flex; flex-direction:column; overflow:hidden; }}
                    .hd {{ padding:6px 10px; background:#EDF3FA; border-bottom:1px solid #CBD5E1; font-size:12px; font-weight:700; color:#1F3A5F; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
                    .bd {{ flex:1; display:flex; align-items:center; justify-content:center; padding:8px; overflow:hidden; background:#FFFFFF; }}
                    .bd img {{ max-width:100%; max-height:100%; object-fit:contain; }}
                    </style></head><body>
                    <h1>{html.escape(g_name)} — Sheet {p_idx+1}/{pages} (SVGs {p_idx*per_page+1}~{p_idx*per_page+len(batch)} / {len(svgs)})</h1>
                    <div class="grid">{''.join(cards_html)}</div>
                    </body></html>""",
                    encoding="utf-8",
                )
                out_png = out_dir / f"{g_name}_p{p_idx+1}.png"
                screenshot_html(browser, page_html, out_png, page_w, page_h)
                print(f"[SHEET] {out_png.as_posix()} ({len(batch)} SVGs, {page_w}x{page_h})")
            index_lines.append("")

    (out_dir / "INDEX.md").write_text("\n".join(index_lines), encoding="utf-8")
    print(f"Gallery index written to {(out_dir / 'INDEX.md').as_posix()}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Render SVG files to PNG or gallery contact sheets.")
    ap.add_argument("--gallery", help="Root directory to build SVG contact sheets")
    ap.add_argument("--zones", "--groups", dest="groups", nargs="*", help="Optional subdirectory names to filter")
    ap.add_argument("--per-page", type=int, default=12, help="SVGs per contact sheet (default 12)")
    ap.add_argument("--single", action="store_true", help="Render individual SVG files to PNG")
    ap.add_argument("--clean", action="store_true", help="Clean borderless PNG export (for PPT/Word/Docs) in --single mode")
    ap.add_argument("--scale", type=float, default=1.0, help="Device scale factor (e.g. 2 for Retina PNG) in --single mode")
    ap.add_argument("--out-dir", default="./svg_preview", help="Output directory")
    ap.add_argument("files", nargs="*", help="SVG files when using --single")
    args = ap.parse_args()

    try:
        browser = find_browser()
    except FileNotFoundError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2
    out_dir = Path(args.out_dir)

    if args.single:
        if not args.files:
            print("Provide SVG file paths for --single", file=sys.stderr)
            return 2
        return render_single_svgs(browser, [Path(f) for f in args.files], out_dir, clean=args.clean, scale=args.scale)
    if args.gallery:
        return render_directory_gallery(browser, Path(args.gallery), out_dir, args.groups, per_page=args.per_page)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
