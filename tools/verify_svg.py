#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verify_svg.py (v2) — SVG 自动化质检脚本（覆盖转换规范 + v5 视觉语义防呆门禁）
检查项：
1. XML 合法性（xml.etree.ElementTree）
2. 零错误文本（Syntax Error / Graphviz / Welcome to PlantUML / Cannot decode）
3. 中文 <text> 标签解码零 U+FFFD 乱码
4. 宽高与长宽比检查（width > 1200px 或 height > 1250px 或 height/width > 2.8 触发告警，项目手册 454 原图跳过）
5. 包围盒碰撞检测（门禁 #7）：link_* 标签不压 elem_* 方框、不同 link_* 标签互不重叠
6. [v2 新增] 非画布隐形纯白元素检测（拦截 fill=#FFFFFF 且 stroke=none/#FFFFFF 的非画布/非时序分割线元素，如白底隐身 fork 条）
7. [v2 新增] <text> 越界裁切检测（超出 viewBox 左右边界 > 4px 判定 FAIL）
8. --check-orphans 模式：全库扫描所有孤儿 SVG、剩余非模板 PlantUML/WaveDrom 围栏，以及伴随 .puml 反模式（detach/kill、空 then/else 分支）
"""

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ERROR_MARKERS = ("Syntax Error", "Graphviz", "Welcome to PlantUML", "Cannot decode")


def parse_px(val: str | None) -> float | None:
    if not val:
        return None
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)", val)
    return float(m.group(1)) if m else None


def rects_overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float], tol: float = 1.0) -> bool:
    return (a[0] + tol < b[2]) and (a[2] - tol > b[0]) and (a[1] + tol < b[3]) and (a[3] - tol > b[1])


def estimate_text_width(txt: str, fs: float) -> float:
    w = 0.0
    for ch in txt:
        w += fs * (1.0 if ord(ch) > 127 else 0.56)
    return w


def parse_viewbox(root: ET.Element) -> tuple[float, float, float, float] | None:
    vb = root.attrib.get("viewBox")
    if not vb:
        return None
    parts = [float(p) for p in re.split(r"[\s,]+", vb.strip()) if p]
    if len(parts) == 4:
        return parts[0], parts[1], parts[2], parts[3]
    return None


def get_style_prop(el: ET.Element, prop: str) -> str:
    val = el.attrib.get(prop, "")
    if val:
        return val.strip()
    style = el.attrib.get("style", "")
    m = re.search(rf"(?:^|;)\s*{re.escape(prop)}\s*:\s*([^;]+)", style, re.I)
    return m.group(1).strip() if m else ""


def check_svg(svg_path: Path, quiet: bool = False) -> tuple[bool, list[str], list[str]]:
    issues: list[str] = []
    warnings: list[str] = []

    raw = svg_path.read_text(encoding="utf-8", errors="replace")
    for marker in ERROR_MARKERS:
        if marker in raw:
            issues.append(f"Contains error marker: {marker}")

    try:
        tree = ET.parse(svg_path)
    except Exception as e:
        issues.append(f"Invalid XML: {e}")
        return False, issues, warnings

    root = tree.getroot()
    texts = ["".join(el.itertext()) for el in root.iter() if el.tag.endswith("text")]
    if any("\ufffd" in t for t in texts):
        issues.append("Contains U+FFFD replacement character in <text>")

    vb = parse_viewbox(root)
    w = parse_px(root.attrib.get("width")) or (vb[2] if vb else None)
    h = parse_px(root.attrib.get("height")) or (vb[3] if vb else None)
    is_handbook_asset = "AUTOSAR-CP项目手册/assets/" in svg_path.as_posix()

    if not is_handbook_asset:
        if w and w > 1200:
            warnings.append(f"Width {w:.0f}px > 1200px (consider wrapping/vertical layout)")
        if h and h > 1250:
            warnings.append(f"Height {h:.0f}px > 1250px (too tall; consider compact/horizontal/grouped layout)")
        if w and h and w > 0 and (h / w) > 2.8:
            warnings.append(f"Extreme tall ratio h/w={h/w:.2f} ({w:.0f}x{h:.0f} > 2.8)")

    # v2 Check 6: Invisible non-canvas white shapes (e.g. white fork/join bar on white canvas)
    if not is_handbook_asset:
        for el in root.iter():
            tag = el.tag.split("}")[-1]
            if tag not in ("rect", "polygon", "ellipse", "circle"):
                continue
            fill = get_style_prop(el, "fill").upper()
            stroke = get_style_prop(el, "stroke").upper()
            if fill not in ("#FFFFFF", "WHITE"):
                continue
            if stroke not in ("", "NONE", "#FFFFFF", "WHITE"):
                continue
            if tag == "rect":
                rx = parse_px(el.attrib.get("x")) or 0.0
                ry = parse_px(el.attrib.get("y")) or 0.0
                rw = parse_px(el.attrib.get("width")) or 0.0
                rh = parse_px(el.attrib.get("height")) or 0.0
                # Skip full-canvas white background rect
                if rx <= 1.0 and ry <= 1.0 and w and h and rw >= w - 2 and rh >= h - 2:
                    continue
                # Skip PlantUML sequence divider spacer (height == 3 spanning width)
                if abs(rh - 3.0) < 0.2 and w and rw >= w * 0.5:
                    continue
                # Flag thin white fork/join bars or other invisible white rects
                if rh <= 10.0 and rw >= 30.0:
                    issues.append(f"Invisible white bar rect ({rw:.0f}x{rh:.0f} at y={ry:.0f}): likely white fork/join bar")
                    break

    # v2 Check 7: Text clipped outside viewBox horizontal bounds
    if vb and not is_handbook_asset:
        vx, vy, vw, vh = vb
        for el in root.iter():
            if not el.tag.endswith("text"):
                continue
            # Skip rotated vertical axis labels (transform="rotate(...)")
            if "rotate(" in el.attrib.get("transform", ""):
                continue
            ltxt = "".join(el.itertext()).strip()
            if not ltxt:
                continue
            x = parse_px(el.attrib.get("x"))
            if x is None:
                continue
            fs = parse_px(el.attrib.get("font-size")) or 13.0
            tl = parse_px(el.attrib.get("textLength"))
            tw = tl if (tl and tl > 0) else estimate_text_width(ltxt, fs)
            anchor = el.attrib.get("text-anchor", "start").strip()
            if anchor == "middle":
                x0, x1 = x - tw / 2.0, x + tw / 2.0
            elif anchor == "end":
                x0, x1 = x - tw, x
            else:
                x0, x1 = x, x + tw
            if x0 < vx - 4.0 or x1 > vx + vw + 4.0:
                issues.append(f"Text clips viewBox: '{ltxt[:24]}' [{x0:.1f}, {x1:.1f}] vs [0, {vw:.1f}]")
                break

    # Existing Check 5: Bounding-box collision for PlantUML elem_* vs link_*
    boxes: list[tuple[str, tuple[float, float, float, float]]] = []
    labels: list[tuple[str, str, tuple[float, float, float, float]]] = []

    for g in root.iter():
        gid = g.attrib.get("id", "")
        if gid.startswith("elem_"):
            for child in g:
                if child.tag.endswith("rect") and all(k in child.attrib for k in ("x", "y", "width", "height")):
                    x = float(child.attrib["x"])
                    y = float(child.attrib["y"])
                    bw = float(child.attrib["width"])
                    bh = float(child.attrib["height"])
                    boxes.append((gid, (x, y, x + bw, y + bh)))
                elif child.tag.endswith("polygon") and "points" in child.attrib:
                    pts = [float(v) for v in re.split(r"[\s,]+", child.attrib["points"].strip()) if v]
                    if len(pts) >= 4:
                        xs, ys = pts[0::2], pts[1::2]
                        boxes.append((gid, (min(xs), min(ys), max(xs), max(ys))))
        elif gid.startswith("link_"):
            for child in g:
                if child.tag.endswith("text") and "textLength" in child.attrib:
                    x = float(child.attrib["x"])
                    y = float(child.attrib["y"])
                    tw = float(child.attrib["textLength"])
                    fs = float(child.attrib.get("font-size", "12"))
                    ltxt = "".join(child.itertext()).strip()
                    labels.append((gid, ltxt, (x, y - fs, x + tw, y + 2.0)))

    for lid, ltxt, lb in labels:
        for bid, bb in boxes:
            if rects_overlap(lb, bb, tol=1.0):
                issues.append(f"Overlap [label vs box]: {lid} '{ltxt}' overlaps {bid}")

    for i in range(len(labels)):
        lid1, t1, b1 = labels[i]
        for j in range(i + 1, len(labels)):
            lid2, t2, b2 = labels[j]
            if lid1 != lid2 and rects_overlap(b1, b2, tol=1.0):
                issues.append(f"Overlap [label vs label]: {lid1} '{t1}' overlaps {lid2} '{t2}'")

    dim_str = f"{w:.0f}x{h:.0f}" if (w and h) else "unknown"
    status = "PASS" if not issues else "FAIL"
    if not quiet or issues or warnings:
        print(f"[{status}] {svg_path.as_posix()} | {svg_path.stat().st_size} B | {dim_str} | texts={len(texts)} | boxes={len(boxes)} | link_labels={len(labels)}")
        for wn in warnings:
            print(f"  WARN: {wn}")
        for iss in issues:
            print(f"  FAIL: {iss}")

    return len(issues) == 0, issues, warnings


def check_orphans_and_fences(kb_root: Path) -> bool:
    ref_svgs: set[Path] = set()
    ref_pngs: set[Path] = set()
    rem_puml = 0
    rem_wd = 0

    for md in sorted(kb_root.rglob("*.md")):
        txt = md.read_text(encoding="utf-8")
        rel = md.relative_to(kb_root).as_posix()
        if rel != "00-总览/图表规范与模板.md":
            in_fence = False
            for ln in txt.splitlines():
                if re.match(r"^\s*`{3,}", ln):
                    if not in_fence:
                        if re.match(r"^\s*`{3,}\s*plantuml\b", ln, re.I):
                            rem_puml += 1
                        elif re.match(r"^\s*`{3,}\s*wavedrom\b", ln, re.I):
                            rem_wd += 1
                    in_fence = not in_fence
                    continue
                if in_fence:
                    continue
                for m in re.finditer(r"\]\(([^)]+\.svg)\)", ln, re.I):
                    ref_svgs.add((md.parent / m.group(1)).resolve())
                for m in re.finditer(r"\]\(([^)]+\.png)\)", ln, re.I):
                    ref_pngs.add((md.parent / m.group(1)).resolve())
        else:
            for m in re.finditer(r"\]\(([^)]+\.svg)\)", txt, re.I):
                ref_svgs.add((md.parent / m.group(1)).resolve())
            for m in re.finditer(r"\]\(([^)]+\.png)\)", txt, re.I):
                ref_pngs.add((md.parent / m.group(1)).resolve())

    all_svgs = sorted(kb_root.rglob("*.svg"))
    orphan_svgs = [s.relative_to(kb_root).as_posix() for s in all_svgs if s.resolve() not in ref_svgs]

    all_asset_pngs = sorted(kb_root.rglob("_assets/png/*.png"))
    orphan_pngs = [p.relative_to(kb_root).as_posix() for p in all_asset_pngs if p.resolve() not in ref_pngs]

    # v2: Check companion .puml anti-patterns (detach/kill, empty then/else branches) and orphan .puml
    puml_antipatterns: list[str] = []
    orphan_pumls: list[str] = []
    for puml in sorted(kb_root.rglob("_assets/puml/*.puml")):
        expected_svg = puml.parent.parent / "svg" / f"{puml.stem}.svg"
        rel_p = puml.relative_to(kb_root).as_posix()
        if not expected_svg.exists():
            orphan_pumls.append(rel_p)
            continue
        pt = puml.read_text(encoding="utf-8", errors="ignore")
        if re.search(r"^\s*(detach|kill)\b", pt, re.M):
            puml_antipatterns.append(f"detach/kill in {rel_p}")
        if re.search(r"(then\s*\([^)]*\)\s*\r?\n\s*else\b|else\s*\([^)]*\)\s*\r?\n\s*endif\b)", pt):
            puml_antipatterns.append(f"empty then/else branch in {rel_p}")

    print(
        f"Orphan check: total SVGs={len(all_svgs)} | orphan SVGs={len(orphan_svgs)} | "
        f"total _assets PNGs={len(all_asset_pngs)} | orphan PNGs={len(orphan_pngs)} | "
        f"orphan PUMLs={len(orphan_pumls)} | remaining non-template PlantUML={rem_puml} | "
        f"WaveDrom={rem_wd} | puml_antipatterns={len(puml_antipatterns)}"
    )
    for o in orphan_svgs[:30]:
        print(f"  ORPHAN SVG: {o}")
    for o in orphan_pngs[:30]:
        print(f"  ORPHAN PNG: {o}")
    for o in orphan_pumls[:30]:
        print(f"  ORPHAN PUML: {o}")
    for a in puml_antipatterns[:30]:
        print(f"  PUML ANTIPATTERN: {a}")

    return (
        len(orphan_svgs) == 0
        and len(orphan_pngs) == 0
        and len(orphan_pumls) == 0
        and rem_puml == 0
        and rem_wd == 0
        and len(puml_antipatterns) == 0
    )


def main() -> int:
    args = sys.argv[1:]
    check_orphans = False
    if "--check-orphans" in args:
        check_orphans = True
        args = [a for a in args if a != "--check-orphans"]
    quiet = False
    if "--quiet" in args:
        quiet = True
        args = [a for a in args if a != "--quiet"]

    if not args:
        print("Usage: python tools/verify_svg.py [--check-orphans] [--quiet] <svg_file_or_dir> [...]")
        return 2

    targets: list[Path] = []
    kb_dirs: list[Path] = []
    for arg in args:
        p = Path(arg)
        if p.is_dir():
            kb_dirs.append(p)
            targets.extend(sorted(p.rglob("*.svg")))
        elif p.is_file():
            targets.append(p)
        else:
            print(f"[FAIL] Path not found: {arg}")
            return 2

    all_ok = True
    warn_cnt = 0
    for t in targets:
        ok, _, warns = check_svg(t, quiet=quiet)
        if not ok:
            all_ok = False
        warn_cnt += len(warns)

    if quiet:
        print(f"Checked {len(targets)} SVGs: ok={all_ok}, warnings={warn_cnt}")

    if check_orphans and kb_dirs:
        if not check_orphans_and_fences(kb_dirs[0]):
            all_ok = False

    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
