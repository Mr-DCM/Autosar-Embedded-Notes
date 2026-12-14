#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verify_svg.py (v3.2) — Universal SVG Quality & Visual-Semantic Gate (svg-diagram-pro)
Checks:
1. Valid UTF-8 without BOM & valid XML (xml.etree.ElementTree)
2. Zero PlantUML/Graphviz error markers
3. Zero U+FFFD replacement characters in <text>
4. Canvas size & aspect ratio guard (w <= 1200, h <= 1250, h/w <= 2.8)
5. PlantUML elem_* vs link_* bounding-box collision check
6. Invisible non-canvas white bar detection (e.g. white fork/join bars)
7. <text> clipping outside viewBox horizontal/vertical bounds (transform-aware, <defs>-safe)
8. [Native SVG] CSS class + inline font-size resolution -> detect text overflowing enclosing <rect>
9. [Native SVG] Text-vs-text bounding-box collision check (transform & multi-line <tspan> aware)
10. --check-orphans: Scan directories for unreferenced SVGs, orphan PUMLs, non-template fences, PUML antipatterns
11. Formula, physics dimension & subscript audit (--strict-math promotes typography warnings to FAIL)
"""

from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ERROR_MARKERS = ("Syntax Error", "Graphviz", "Welcome to PlantUML", "Cannot decode")
UTF8_BOM = b"\xef\xbb\xbf"


def parse_px(val: str | None) -> float | None:
    if not val:
        return None
    m = re.search(r"(-?[0-9]+(?:\.[0-9]+)?)", val)
    return float(m.group(1)) if m else None


def parse_translate(transform: str) -> tuple[float, float]:
    if not transform:
        return 0.0, 0.0
    dx, dy = 0.0, 0.0
    for m in re.finditer(r"translate\(\s*(-?[0-9.]+)(?:[\s,]+(-?[0-9.]+))?\s*\)", transform):
        dx += float(m.group(1))
        if m.group(2) is not None:
            dy += float(m.group(2))
    return dx, dy


def rects_overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float], tol: float = 1.0) -> bool:
    return (a[0] + tol < b[2]) and (a[2] - tol > b[0]) and (a[1] + tol < b[3]) and (a[3] - tol > b[1])


def estimate_text_width(txt: str, fs: float) -> float:
    w = 0.0
    for ch in txt:
        w += fs * (1.0 if ord(ch) > 127 else 0.58)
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


def parse_css_font_sizes(root: ET.Element) -> dict[str, float]:
    class_fs: dict[str, float] = {}
    for el in root.iter():
        if el.tag.endswith("style"):
            css = "".join(el.itertext())
            for m in re.finditer(r"\.([A-Za-z0-9_-]+)\s*\{([^}]*)\}", css):
                cls_name, body = m.group(1), m.group(2)
                mf = re.search(r"font-size\s*:\s*([0-9]+(?:\.[0-9]+)?)", body, re.I)
                if mf:
                    class_fs[cls_name] = float(mf.group(1))
    return class_fs


def resolve_font_size(el: ET.Element, class_fs: dict[str, float]) -> float:
    inline = get_style_prop(el, "font-size")
    if inline:
        v = parse_px(inline)
        if v and v > 0:
            return v
    for cls in el.attrib.get("class", "").split():
        if cls in class_fs:
            return class_fs[cls]
    return 12.5


def iter_visible_with_offset(
    el: ET.Element, tx: float = 0.0, ty: float = 0.0, rotated: bool = False
):
    tag = el.tag.split("}")[-1]
    if tag in ("defs", "clipPath", "mask", "pattern", "marker", "symbol"):
        return
    tr = el.attrib.get("transform", "")
    dx, dy = parse_translate(tr)
    is_rot = rotated or ("rotate(" in tr)
    ntx, nty = tx + dx, ty + dy
    yield el, tag, ntx, nty, is_rot
    for child in el:
        yield from iter_visible_with_offset(child, ntx, nty, is_rot)


def parse_length_px(val: str | None, base_fs: float) -> float | None:
    if not val:
        return None
    s = val.strip()
    m = re.match(r"^\s*(-?[0-9]+(?:\.[0-9]+)?)\s*(em|px)?", s)
    if not m:
        return None
    num = float(m.group(1))
    return num * base_fs if m.group(2) == "em" else num


def extract_text_lines(
    el: ET.Element, tx: float, ty: float, class_fs: dict[str, float]
) -> list[tuple[str, float, float, float, str, float | None]]:
    """Return list of (text, abs_x, abs_y, font_size, anchor, textLength) splitting positioned <tspan> lines."""
    base_x = parse_px(el.attrib.get("x"))
    base_y = parse_px(el.attrib.get("y"))
    base_fs = resolve_font_size(el, class_fs)
    base_anchor = el.attrib.get("text-anchor", "start").strip()
    base_tl = parse_px(el.attrib.get("textLength"))

    tspans = [c for c in el if c.tag.split("}")[-1] == "tspan"]
    has_line_breaks = any(
        ("y" in c.attrib) or ("dy" in c.attrib) or ("x" in c.attrib) for c in tspans
    )
    if not has_line_breaks:
        txt = "".join(el.itertext()).strip()
        if txt and ((base_x is not None and base_y is not None) or tx != 0.0 or ty != 0.0):
            return [
                (
                    txt,
                    (base_x if base_x is not None else 0.0) + tx,
                    (base_y if base_y is not None else 0.0) + ty,
                    base_fs,
                    base_anchor,
                    base_tl,
                )
            ]
        return []

    lines: list[tuple[str, float, float, float, str, float | None]] = []
    cur_x = (base_x if base_x is not None else 0.0)
    cur_y = (base_y if base_y is not None else 0.0)
    if el.text and el.text.strip():
        lines.append((el.text.strip(), cur_x + tx, cur_y + ty, base_fs, base_anchor, None))
    for c in tspans:
        cfs = resolve_font_size(c, class_fs) if (get_style_prop(c, "font-size") or c.attrib.get("class")) else base_fs
        cx_a = parse_px(c.attrib.get("x"))
        cy_a = parse_px(c.attrib.get("y"))
        dy_a = parse_length_px(c.attrib.get("dy"), cfs)
        if cx_a is not None:
            cur_x = cx_a
        if cy_a is not None:
            cur_y = cy_a
        elif dy_a is not None:
            cur_y += dy_a
        txt = "".join(c.itertext()).strip()
        if txt:
            lines.append((txt, cur_x + tx, cur_y + ty, cfs, base_anchor, parse_px(c.attrib.get("textLength"))))
    return lines


FLAT_SUBSCRIPT_RE = re.compile(
    r"(?<![A-Za-z0-9_])(Z0|Lg|Tj|Ta|θja|θjc|fsw|t_on|t_off|Vout|Vin|Iout|ΔIL|Cin|Cout|ψf|Iq|Te)(?![A-Za-z0-9_])"
)
MATH_SHIFT_RE = re.compile(r"[ωA-Za-z]\s*(>>|<<)\s*[A-Za-z]")
TILDE_NUM_UNIT_RE = re.compile(
    r"(?<![A-Za-z0-9_])~\s*\d+(?:\.\d+)?\s*(?:V|A|W|Ω|m|s|Hz|℃|mV|mA|kHz|MHz|nF|uF|μF|nH|uH|μH)\b"
)


def _flat_text_without_subscripts(el: ET.Element) -> str:
    """Collect text inside <text> excluding characters already placed inside <tspan baseline-shift='sub'>."""
    parts = [el.text or ""]
    for c in el:
        ctag = c.tag.split("}")[-1]
        if ctag == "tspan" and c.attrib.get("baseline-shift", "").strip() == "sub":
            parts.append(c.tail or "")
        else:
            parts.append("".join(c.itertext()))
            parts.append(c.tail or "")
    return "".join(parts)


def audit_math_and_subscripts(root: ET.Element, strict_math: bool = False) -> tuple[list[str], list[str]]:
    """Check 11: Catch physical/dimensional errors, redundant tilde operators, and flat physical subscripts."""
    issues: list[str] = []
    warnings: list[str] = []
    flat_tokens: list[str] = []
    shift_hits: list[str] = []
    tilde_hits: list[str] = []

    for el, tag, _, _, _ in iter_visible_with_offset(root):
        if tag != "text":
            continue
        full_txt = "".join(el.itertext()).strip()
        if not full_txt:
            continue

        # 11A. Physical/dimensional law guard: magnetic flux Φ ∝ A·I vs induced EMF dΦ/dt ∝ A·di/dt
        if re.search(r"磁通量[^，。\n]*di/dt", full_txt) or re.search(r"(?<![dΔ/])Φ\s*[=∝][^，。\n]*di/dt", full_txt):
            issues.append(
                f"Physics/dimensional error (Φ ∝ A·I, use dΦ/dt ∝ A·di/dt): '{full_txt[:42]}'"
            )

        # 11B. Redundant comparator + tilde operator (e.g. '≤ ~40 m')
        if re.search(r"[≤≥<>≈]\s*~|~\s*[≤≥≈]", full_txt):
            issues.append(f"Redundant comparator/tilde operator (use single '≤' or '≈'): '{full_txt[:42]}'")

        # 11C. Math typography & subscript checks (skip code/register snippets with hex or function parens)
        if "0x" not in full_txt and "()" not in full_txt:
            flat_txt = _flat_text_without_subscripts(el)
            for m in FLAT_SUBSCRIPT_RE.finditer(flat_txt):
                tok = m.group(1)
                if tok not in flat_tokens:
                    flat_tokens.append(tok)
            if MATH_SHIFT_RE.search(full_txt):
                shift_hits.append(full_txt[:36])
            if TILDE_NUM_UNIT_RE.search(full_txt):
                tilde_hits.append(full_txt[:36])

    target = issues if strict_math else warnings
    if flat_tokens:
        target.append(
            f"Flat physical subscript(s) {flat_tokens[:8]} — prefer <tspan baseline-shift=\"sub\" font-size=\"8.5\">"
        )
    if shift_hits:
        target.append(f"Use Unicode '≫'/'≪' instead of ASCII '>>'/'<<' in math comparisons: '{shift_hits[0]}'")
    if tilde_hits:
        target.append(f"Use '≈' instead of ASCII '~' for approximate values: '{tilde_hits[0]}'")

    return issues, warnings


def check_svg(
    svg_path: Path, quiet: bool = False, skip_size_patterns: list[str] | None = None, strict_math: bool = False
) -> tuple[bool, list[str], list[str]]:
    issues: list[str] = []
    warnings: list[str] = []

    raw_bytes = svg_path.read_bytes()
    if raw_bytes.startswith(UTF8_BOM):
        issues.append("File has UTF-8 BOM (must be UTF-8 without BOM)")
    raw = raw_bytes.decode("utf-8", errors="replace")

    for marker in ERROR_MARKERS:
        if marker in raw:
            issues.append(f"Contains error marker: {marker}")

    try:
        root = ET.fromstring(raw.lstrip("\ufeff"))
    except Exception as e:
        issues.append(f"Invalid XML: {e}")
        return False, issues, warnings

    texts = ["".join(el.itertext()) for el in root.iter() if el.tag.endswith("text")]
    if any("\ufffd" in t for t in texts):
        issues.append("Contains U+FFFD replacement character in <text>")

    vb = parse_viewbox(root)
    w = parse_px(root.attrib.get("width")) or (vb[2] if vb else None)
    h = parse_px(root.attrib.get("height")) or (vb[3] if vb else None)
    posix_path = svg_path.as_posix()
    skip_size = any(pat in posix_path for pat in (skip_size_patterns or []))

    if not skip_size:
        if w and w > 1200:
            warnings.append(f"Width {w:.0f}px > 1200px (consider wrapping/vertical layout)")
        if h and h > 1250:
            warnings.append(f"Height {h:.0f}px > 1250px (too tall; consider compact/horizontal/grouped layout)")
        if w and h and w > 0 and (h / w) > 2.8:
            warnings.append(f"Extreme tall ratio h/w={h/w:.2f} ({w:.0f}x{h:.0f} > 2.8)")

    # Check 6: Invisible non-canvas white bars
    if not skip_size:
        for el, tag, tx, ty, _ in iter_visible_with_offset(root):
            if tag != "rect":
                continue
            fill = get_style_prop(el, "fill").upper()
            stroke = get_style_prop(el, "stroke").upper()
            if fill not in ("#FFFFFF", "WHITE") or stroke not in ("", "NONE", "#FFFFFF", "WHITE"):
                continue
            rx = (parse_px(el.attrib.get("x")) or 0.0) + tx
            ry = (parse_px(el.attrib.get("y")) or 0.0) + ty
            rw = parse_px(el.attrib.get("width")) or 0.0
            rh = parse_px(el.attrib.get("height")) or 0.0
            if rx <= 1.0 and ry <= 1.0 and w and h and rw >= w - 2 and rh >= h - 2:
                continue
            if abs(rh - 3.0) < 0.2 and w and rw >= w * 0.5:
                continue
            if rh <= 10.0 and rw >= 30.0:
                issues.append(f"Invisible white bar rect ({rw:.0f}x{rh:.0f} at y={ry:.0f}): likely white fork/join bar")
                break

    class_fs = parse_css_font_sizes(root)

    # Check 7: Transform-aware & <tspan>-aware viewBox clipping + collect native text boxes
    native_text_boxes: list[tuple[str, float, float, float, float, float, float]] = []
    if vb and not skip_size:
        vx, vy, vw, vh = vb
        for el, tag, tx, ty, is_rot in iter_visible_with_offset(root):
            if tag != "text" or is_rot:
                continue
            for ltxt, ax, ay, fs, anchor, tl in extract_text_lines(el, tx, ty, class_fs):
                tw = tl if (tl and tl > 0) else estimate_text_width(ltxt, fs)
                if anchor == "middle":
                    x0, x1 = ax - tw / 2.0, ax + tw / 2.0
                elif anchor == "end":
                    x0, x1 = ax - tw, ax
                else:
                    x0, x1 = ax, ax + tw
                y0, y1 = ay - fs * 0.82, ay + fs * 0.16
                if x0 < vx - 4.0 or x1 > vx + vw + 4.0:
                    issues.append(
                        f"Text clips viewBox X: '{ltxt[:24]}' [{x0:.1f}, {x1:.1f}] vs [{vx:.1f}, {vx + vw:.1f}]"
                    )
                if y0 < vy - 4.0 or y1 > vy + vh + 4.0:
                    issues.append(
                        f"Text clips viewBox Y: '{ltxt[:24]}' [{y0:.1f}, {y1:.1f}] vs [{vy:.1f}, {vy + vh:.1f}]"
                    )
                native_text_boxes.append((ltxt, ax, ay, x0, y0, x1, y1))

    # Check 5: PlantUML elem_* vs link_* collision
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

    # Check 8 & 9: Native SVG text-overflow-card & text-vs-text overlap (transform-aware & <defs>-safe)
    is_plantuml = ("<!--SRC=[" in raw) or bool(boxes) or bool(labels)
    if (not is_plantuml) and (not skip_size) and vb and native_text_boxes:
        _, _, vw, vh = vb
        card_rects: list[tuple[float, float, float, float, float]] = []
        for el, tag, tx, ty, is_rot in iter_visible_with_offset(root):
            if tag != "rect" or is_rot:
                continue
            rx = parse_px(el.attrib.get("x"))
            ry = parse_px(el.attrib.get("y"))
            rw = parse_px(el.attrib.get("width"))
            rh = parse_px(el.attrib.get("height"))
            if rx is None or ry is None or rw is None or rh is None:
                continue
            if rw >= vw - 4 and rh >= vh - 4:
                continue
            if rw < 30 or rh < 14:
                continue
            if rw >= vw * 0.85 and rh >= vh * 0.50:
                continue
            arx, ary = rx + tx, ry + ty
            card_rects.append((arx, ary, arx + rw, ary + rh, rw * rh))

        for ltxt, tx, ty, x0, y0, x1, y1 in native_text_boxes:
            enclosing = [r for r in card_rects if (r[0] + 1 <= tx <= r[2] - 1) and (r[1] + 2 <= ty <= r[3] - 1)]
            if not enclosing:
                continue
            smallest = min(enclosing, key=lambda r: r[4])
            ov = max(smallest[0] - x0, x1 - smallest[2])
            if ov > 10.0:
                issues.append(
                    f"Native text overflows card by {ov:.0f}px: '{ltxt[:26]}' vs rect[{smallest[0]:.0f}..{smallest[2]:.0f}]"
                )
            elif ov > 2.5:
                warnings.append(
                    f"Native text tight/edges card by {ov:.0f}px: '{ltxt[:26]}' vs rect[{smallest[0]:.0f}..{smallest[2]:.0f}]"
                )

        for i in range(len(native_text_boxes)):
            t1, _, _, ax0, ay0, ax1, ay1 = native_text_boxes[i]
            for j in range(i + 1, len(native_text_boxes)):
                t2, _, _, bx0, by0, bx1, by1 = native_text_boxes[j]
                ox = min(ax1, bx1) - max(ax0, bx0)
                oy = min(ay1, by1) - max(ay0, by0)
                if ox > 3.0 and oy > 3.0:
                    issues.append(f"Native text overlap ({ox:.0f}x{oy:.0f}px): '{t1[:20]}' vs '{t2[:20]}'")
                    break

    # Check 11: Formula, physics dimension & subscript audit (native/custom SVGs)
    if not boxes and not labels:
        m_issues, m_warns = audit_math_and_subscripts(root, strict_math=strict_math)
        issues.extend(m_issues)
        warnings.extend(m_warns)

    dim_str = f"{w:.0f}x{h:.0f}" if (w and h) else "unknown"
    status = "PASS" if not issues else "FAIL"
    if not quiet or issues or warnings:
        print(
            f"[{status}] {svg_path.as_posix()} | {svg_path.stat().st_size} B | {dim_str} | "
            f"texts={len(texts)} | boxes={len(boxes)} | link_labels={len(labels)}"
        )
        for wn in warnings:
            print(f"  WARN: {wn}")
        for iss in issues:
            print(f"  FAIL: {iss}")

    return len(issues) == 0, issues, warnings


def check_orphans_and_fences(root_dir: Path, skip_fence_patterns: list[str] | None = None) -> bool:
    ref_svgs: set[Path] = set()
    rem_puml = 0
    rem_wd = 0

    for md in sorted(root_dir.rglob("*.md")):
        txt = md.read_text(encoding="utf-8", errors="replace")
        rel = md.relative_to(root_dir).as_posix()
        skip_fence = any(pat in rel for pat in (skip_fence_patterns or []))
        if not skip_fence:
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
        else:
            for m in re.finditer(r"\]\(([^)]+\.svg)\)", txt, re.I):
                ref_svgs.add((md.parent / m.group(1)).resolve())

    all_svgs = sorted(root_dir.rglob("*.svg"))
    orphan_svgs = [s.relative_to(root_dir).as_posix() for s in all_svgs if s.resolve() not in ref_svgs]

    puml_antipatterns: list[str] = []
    orphan_pumls: list[str] = []
    for puml in sorted(root_dir.rglob("*.puml")):
        expected_svg = (
            (puml.parent.parent / "svg" / f"{puml.stem}.svg")
            if puml.parent.name == "puml"
            else puml.with_suffix(".svg")
        )
        rel_p = puml.relative_to(root_dir).as_posix()
        if not expected_svg.exists():
            orphan_pumls.append(rel_p)
            continue
        pt = puml.read_text(encoding="utf-8", errors="replace")
        if re.search(r"^\s*(detach|kill)\b", pt, re.M):
            puml_antipatterns.append(f"detach/kill in {rel_p}")
        if re.search(r"(then\s*\([^)]*\)\s*\r?\n\s*else\b|else\s*\([^)]*\)\s*\r?\n\s*endif\b)", pt):
            puml_antipatterns.append(f"empty then/else branch in {rel_p}")

    print(
        f"Orphan check ({root_dir.name}): total SVGs={len(all_svgs)} | orphan SVGs={len(orphan_svgs)} | "
        f"orphan PUMLs={len(orphan_pumls)} | remaining non-template PlantUML={rem_puml} | "
        f"WaveDrom={rem_wd} | puml_antipatterns={len(puml_antipatterns)}"
    )
    for o in orphan_svgs[:30]:
        print(f"  ORPHAN SVG: {o}")
    for o in orphan_pumls[:30]:
        print(f"  ORPHAN PUML: {o}")
    for a in puml_antipatterns[:30]:
        print(f"  PUML ANTIPATTERN: {a}")

    return (
        len(orphan_svgs) == 0
        and len(orphan_pumls) == 0
        and rem_puml == 0
        and rem_wd == 0
        and len(puml_antipatterns) == 0
    )


def main() -> int:
    raw_args = sys.argv[1:]
    check_orphans = False
    quiet = False
    strict_math = False
    skip_size_patterns: list[str] = []
    skip_fence_patterns: list[str] = []
    args: list[str] = []
    i = 0
    while i < len(raw_args):
        a = raw_args[i]
        if a == "--check-orphans":
            check_orphans = True
        elif a == "--quiet":
            quiet = True
        elif a == "--strict-math":
            strict_math = True
        elif a == "--skip-size" and i + 1 < len(raw_args):
            skip_size_patterns.append(raw_args[i + 1])
            i += 1
        elif a == "--skip-fence" and i + 1 < len(raw_args):
            skip_fence_patterns.append(raw_args[i + 1])
            i += 1
        else:
            args.append(a)
        i += 1

    if not args:
        print(
            "Usage: python verify_svg.py [--check-orphans] [--quiet] [--strict-math] "
            "[--skip-size <substr>] [--skip-fence <substr>] <svg_file_or_dir> [...]"
        )
        return 2

    targets: list[Path] = []
    scan_dirs: list[Path] = []
    for arg in args:
        p = Path(arg)
        if p.is_dir():
            scan_dirs.append(p)
            targets.extend(sorted(p.rglob("*.svg")))
        elif p.is_file():
            targets.append(p)
        else:
            print(f"[FAIL] Path not found: {arg}")
            return 2

    all_ok = True
    warn_cnt = 0
    for t in targets:
        ok, _, warns = check_svg(t, quiet=quiet, skip_size_patterns=skip_size_patterns, strict_math=strict_math)
        if not ok:
            all_ok = False
        warn_cnt += len(warns)

    if quiet:
        print(f"Checked {len(targets)} SVGs: ok={all_ok}, warnings={warn_cnt}")

    if check_orphans:
        for d in scan_dirs:
            if not check_orphans_and_fences(d, skip_fence_patterns=skip_fence_patterns):
                all_ok = False

    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
