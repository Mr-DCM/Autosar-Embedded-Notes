#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_svg_gallery.py — 基于无头 Edge/Chrome 1:1 复刻 VS Code 渲染引擎，
将全库 _assets/svg/*.svg 渲染为按分区编排的高清带编号缩略图拼图册（Contact Sheets）或单图 PNG。

用法：
  # 生成全库 16 分卷拼图册（默认输出到 .trae/specs/kb-v5-polish-and-fusa/gallery/）
  python tools/render_svg_gallery.py --gallery "嵌入式工程师知识库"

  # 仅生成指定分区的拼图册（例如 01-编程语言 11-功能安全与信息安全）
  python tools/render_svg_gallery.py --gallery "嵌入式工程师知识库" --zones 01-编程语言 11-功能安全与信息安全

  # 将若干指定 SVG 渲染为高清单图 PNG（用于修复后逐张视觉验收）
  python tools/render_svg_gallery.py --single --out-dir <dir> <svg1> <svg2> ...
"""

import argparse
import html
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote

BROWSER_CANDIDATES = [
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
]


def find_browser() -> Path:
    for p in BROWSER_CANDIDATES:
        if p.exists():
            return p
    raise FileNotFoundError("Neither msedge.exe nor chrome.exe found on system.")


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


def screenshot_html(browser: Path, html_path: Path, out_png: Path, width: int, height: int) -> None:
    out_png.parent.mkdir(parents=True, exist_ok=True)
    url = "file:///" + quote(html_path.resolve().as_posix(), safe="/:")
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
            f"--window-size={width},{height + 140}",
            f"--screenshot={out_png.resolve()}",
            url,
        ]
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=60, creationflags=creationflags)
        if res.returncode != 0 or not out_png.exists():
            raise RuntimeError(f"Browser screenshot failed ({res.returncode}): {res.stderr[:300]}")


def render_single_svgs(browser: Path, svg_paths: list[Path], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        for idx, sp in enumerate(svg_paths):
            w, h = parse_svg_dims(sp)
            pad = 24
            cw = min(1800, w + pad * 2)
            ch = min(3200, h + pad * 2 + 28)
            img_url = "file:///" + quote(sp.resolve().as_posix(), safe="/:")
            page = tmp_dir / f"s_{idx}.html"
            page.write_text(
                f"""<!doctype html><html><head><meta charset="utf-8"><style>
                body {{ margin:0; padding:{pad}px; background:#FFFFFF; font-family:"Microsoft YaHei",sans-serif; }}
                .cap {{ font-size:13px; color:#1F3A5F; font-weight:700; margin-bottom:8px; }}
                img {{ display:block; max-width:100%; height:auto; border:1px solid #DCE4EE; }}
                </style></head><body>
                <div class="cap">{html.escape(sp.name)} ({w}x{h})</div>
                <img src="{img_url}">
                </body></html>""",
                encoding="utf-8",
            )
            out_png = out_dir / f"{sp.stem}.png"
            screenshot_html(browser, page, out_png, cw, ch)
            print(f"[PNG] {out_png.as_posix()} ({cw}x{ch})")


def render_zone_gallery(browser: Path, kb_root: Path, out_dir: Path, zones_filter: list[str] | None, per_page: int = 12) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    zones = sorted([d for d in kb_root.iterdir() if d.is_dir() and (d / "_assets" / "svg").is_dir()])
    if zones_filter:
        zones = [z for z in zones if z.name in zones_filter]

    index_lines = ["# SVG 全库分区拼图册索引\n"]
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        for z in zones:
            svgs = sorted((z / "_assets" / "svg").glob("*.svg"))
            if not svgs:
                continue
            pages = math.ceil(len(svgs) / per_page)
            index_lines.append(f"## {z.name} ({len(svgs)} SVGs, {pages} sheet(s))\n")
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
                    img_url = "file:///" + quote(sp.resolve().as_posix(), safe="/:")
                    badge = f"#{num:02d} {sp.stem} ({w}x{h})"
                    cards_html.append(
                        f'<div class="card"><div class="hd">{html.escape(badge)}</div>'
                        f'<div class="bd"><img src="{img_url}"></div></div>'
                    )
                    index_lines.append(f"- `#{num:02d}` `{sp.relative_to(kb_root).as_posix()}` ({w}x{h})")

                page_html = tmp_dir / f"{z.name}_{p_idx+1}.html"
                page_html.write_text(
                    f"""<!doctype html><html><head><meta charset="utf-8"><style>
                    * {{ box-sizing:border-box; }}
                    body {{ margin:0; padding:{pad}px; background:#F1F5F9; font-family:"Microsoft YaHei",sans-serif; }}
                    h1 {{ margin:0 0 12px 0; font-size:20px; color:#1F3A5F; }}
                    .grid {{ display:grid; grid-template-columns:repeat({cols}, {card_w}px); gap:{gap}px; }}
                    .card {{ width:{card_w}px; height:{card_h}px; background:#FFFFFF; border:1.5px solid #CBD5E1; border-radius:8px; display:flex; flex-direction:column; overflow:hidden; }}
                    .hd {{ padding:6px 10px; background:#EDF3FA; border-bottom:1px solid #CBD5E1; font-size:12px; font-weight:700; color:#1F3A5F; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
                    .bd {{ flex:1; display:flex; align-items:center; justify-content:center; padding:8px; overflow:hidden; background:#FFFFFF; }}
                    .bd img {{ max-width:100%; max-height:100%; object-fit:contain; }}
                    </style></head><body>
                    <h1>{html.escape(z.name)} — Sheet {p_idx+1}/{pages} (SVGs {p_idx*per_page+1}~{p_idx*per_page+len(batch)} / {len(svgs)})</h1>
                    <div class="grid">{''.join(cards_html)}</div>
                    </body></html>""",
                    encoding="utf-8",
                )
                out_png = out_dir / f"{z.name}_p{p_idx+1}.png"
                screenshot_html(browser, page_html, out_png, page_w, page_h)
                print(f"[SHEET] {out_png.as_posix()} ({len(batch)} SVGs, {page_w}x{page_h})")
            index_lines.append("")

    (out_dir / "INDEX.md").write_text("\n".join(index_lines), encoding="utf-8")
    print(f"Gallery index written to {(out_dir / 'INDEX.md').as_posix()}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gallery", help="KB root directory to build zone contact sheets")
    ap.add_argument("--zones", nargs="*", help="Optional zone directory names to filter")
    ap.add_argument("--per-page", type=int, default=12, help="SVGs per contact sheet (default 12)")
    ap.add_argument("--single", action="store_true", help="Render individual SVG files to PNG")
    ap.add_argument("--out-dir", default=".trae/specs/kb-v5-polish-and-fusa/gallery", help="Output directory")
    ap.add_argument("files", nargs="*", help="SVG files when using --single")
    args = ap.parse_args()

    browser = find_browser()
    out_dir = Path(args.out_dir)

    if args.single:
        if not args.files:
            print("Provide SVG file paths for --single", file=sys.stderr)
            return 2
        render_single_svgs(browser, [Path(f) for f in args.files], out_dir)
    elif args.gallery:
        render_zone_gallery(browser, Path(args.gallery), out_dir, args.zones, per_page=args.per_page)
    else:
        ap.print_help()
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
