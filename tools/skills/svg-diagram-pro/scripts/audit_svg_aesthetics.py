#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
audit_svg_aesthetics.py (v2.1) — Universal SVG Geometric Routing & Aesthetics Auditor (svg-diagram-pro)
Checks:
1. True interior line-segment crossings (edge_crossings) across <line>, <polyline>, and <path>
   (supports M/L/H/V/C/S/Q/T/A/Z, transform="translate", skips <defs> & dashed guides)
2. Connector edges slicing through unrelated opaque leaf node cards (edge_card_hits)
3. Connector edges slicing directly through text glyph bands (text_edge_hits)
4. Edge density, tall/skinny aspect ratio (h > 1020 or h/w > 2.0), and low-info drafts
5. Grades ALL SVGs (native SVG, PlantUML, WaveDrom) into Tier A / B / C
6. Supports --strict (exits 1 on crossings/edge-through-card/text-on-edge/h/w > 2.0), --json <out.json>, --json-stdout
"""

from __future__ import annotations

import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def parse_num(s: str | None) -> float | None:
    if not s:
        return None
    m = re.search(r"(-?[0-9]+(?:\.[0-9]+)?)", s)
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


def get_style(el: ET.Element, prop: str) -> str:
    v = el.attrib.get(prop, "")
    if v:
        return v.strip()
    st = el.attrib.get("style", "")
    m = re.search(rf"(?:^|;)\s*{re.escape(prop)}\s*:\s*([^;]+)", st, re.I)
    return m.group(1).strip() if m else ""


def iter_visible_with_offset(el: ET.Element, tx: float = 0.0, ty: float = 0.0):
    tag = el.tag.split("}")[-1]
    if tag in ("defs", "clipPath", "mask", "pattern", "marker", "symbol"):
        return
    dx, dy = parse_translate(el.attrib.get("transform", ""))
    ntx, nty = tx + dx, ty + dy
    yield el, tag, ntx, nty
    for child in el:
        yield from iter_visible_with_offset(child, ntx, nty)


def extract_path_segments(d: str, tx: float = 0.0, ty: float = 0.0) -> list[tuple[float, float, float, float]]:
    """Extract straight/chord line segments from full SVG path syntax (M/L/H/V/C/S/Q/T/A/Z)."""
    tokens = re.findall(r"[MLHVCSQTAZmlhvcsqtaz]|-?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?", d)
    segs: list[tuple[float, float, float, float]] = []
    i = 0
    cmd = ""
    cx = cy = 0.0
    sx = sy = 0.0
    while i < len(tokens):
        if tokens[i].isalpha():
            cmd = tokens[i]
            i += 1
            if cmd in ("Z", "z"):
                if math.hypot(cx - sx, cy - sy) > 2.0:
                    segs.append((cx + tx, cy + ty, sx + tx, sy + ty))
                cx, cy = sx, sy
            continue
        try:
            if cmd == "M":
                cx, cy = float(tokens[i]), float(tokens[i + 1])
                sx, sy = cx, cy
                i += 2
                cmd = "L"
            elif cmd == "m":
                cx += float(tokens[i])
                cy += float(tokens[i + 1])
                sx, sy = cx, cy
                i += 2
                cmd = "l"
            elif cmd == "L":
                nx, ny = float(tokens[i]), float(tokens[i + 1])
                segs.append((cx + tx, cy + ty, nx + tx, ny + ty))
                cx, cy = nx, ny
                i += 2
            elif cmd == "l":
                nx, ny = cx + float(tokens[i]), cy + float(tokens[i + 1])
                segs.append((cx + tx, cy + ty, nx + tx, ny + ty))
                cx, cy = nx, ny
                i += 2
            elif cmd == "H":
                nx = float(tokens[i])
                segs.append((cx + tx, cy + ty, nx + tx, cy + ty))
                cx = nx
                i += 1
            elif cmd == "h":
                nx = cx + float(tokens[i])
                segs.append((cx + tx, cy + ty, nx + tx, cy + ty))
                cx = nx
                i += 1
            elif cmd == "V":
                ny = float(tokens[i])
                segs.append((cx + tx, cy + ty, cx + tx, ny + ty))
                cy = ny
                i += 1
            elif cmd == "v":
                ny = cy + float(tokens[i])
                segs.append((cx + tx, cy + ty, cx + tx, ny + ty))
                cy = ny
                i += 1
            elif cmd == "C":
                nx, ny = float(tokens[i + 4]), float(tokens[i + 5])
                segs.append((cx + tx, cy + ty, nx + tx, ny + ty))
                cx, cy = nx, ny
                i += 6
            elif cmd == "c":
                nx, ny = cx + float(tokens[i + 4]), cy + float(tokens[i + 5])
                segs.append((cx + tx, cy + ty, nx + tx, ny + ty))
                cx, cy = nx, ny
                i += 6
            elif cmd in ("S", "Q"):
                nx, ny = float(tokens[i + 2]), float(tokens[i + 3])
                segs.append((cx + tx, cy + ty, nx + tx, ny + ty))
                cx, cy = nx, ny
                i += 4
            elif cmd in ("s", "q"):
                nx, ny = cx + float(tokens[i + 2]), cy + float(tokens[i + 3])
                segs.append((cx + tx, cy + ty, nx + tx, ny + ty))
                cx, cy = nx, ny
                i += 4
            elif cmd == "T":
                nx, ny = float(tokens[i]), float(tokens[i + 1])
                segs.append((cx + tx, cy + ty, nx + tx, ny + ty))
                cx, cy = nx, ny
                i += 2
            elif cmd == "t":
                nx, ny = cx + float(tokens[i]), cy + float(tokens[i + 1])
                segs.append((cx + tx, cy + ty, nx + tx, ny + ty))
                cx, cy = nx, ny
                i += 2
            elif cmd == "A":
                nx, ny = float(tokens[i + 5]), float(tokens[i + 6])
                segs.append((cx + tx, cy + ty, nx + tx, ny + ty))
                cx, cy = nx, ny
                i += 7
            elif cmd == "a":
                nx, ny = cx + float(tokens[i + 5]), cy + float(tokens[i + 6])
                segs.append((cx + tx, cy + ty, nx + tx, ny + ty))
                cx, cy = nx, ny
                i += 7
            else:
                i += 1
        except (IndexError, ValueError):
            break
    return [s for s in segs if math.hypot(s[2] - s[0], s[3] - s[1]) >= 12.0]


def segments_strictly_cross(a: tuple[float, float, float, float], b: tuple[float, float, float, float], eps: float = 3.0) -> bool:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    if max(ax1, ax2) < min(bx1, bx2) or max(bx1, bx2) < min(ax1, ax2):
        return False
    if max(ay1, ay2) < min(by1, by2) or max(by1, by2) < min(ay1, ay2):
        return False
    for px, py in ((ax1, ay1), (ax2, ay2)):
        for qx, qy in ((bx1, by1), (bx2, by2)):
            if math.hypot(px - qx, py - qy) < eps * 2.5:
                return False
    dx1, dy1 = ax2 - ax1, ay2 - ay1
    dx2, dy2 = bx2 - bx1, by2 - by1
    denom = dx1 * dy2 - dy1 * dx2
    if abs(denom) < 1e-6:
        return False
    t = ((bx1 - ax1) * dy2 - (by1 - ay1) * dx2) / denom
    u = ((bx1 - ax1) * dy1 - (by1 - ay1) * dx1) / denom
    return (0.06 < t < 0.94) and (0.06 < u < 0.94)


def estimate_text_width(text: str, font_size: float) -> float:
    w = 0.0
    for ch in text:
        if ord(ch) > 127:
            w += font_size * 1.0
        else:
            w += font_size * 0.58
    return w


def parse_style_class_font_sizes(root: ET.Element) -> dict[str, float]:
    out: dict[str, float] = {}
    for el in root.iter():
        if el.tag.split("}")[-1] != "style":
            continue
        css = "".join(el.itertext())
        for m in re.finditer(r"\.([A-Za-z0-9_-]+)\s*\{([^}]*)\}", css):
            fm = re.search(r"font-size\s*:\s*([0-9.]+)", m.group(2))
            if fm:
                out[m.group(1)] = float(fm.group(1))
    return out


def resolve_text_font_size(el: ET.Element, class_fs: dict[str, float]) -> float:
    fs = get_style(el, "font-size")
    if fs:
        val = parse_num(fs)
        if val:
            return val
    for cls in el.attrib.get("class", "").split():
        if cls in class_fs:
            return class_fs[cls]
    return 12.0


def segment_intersects_box(
    seg: tuple[float, float, float, float],
    box: tuple[float, float, float, float],
    t_min_bound: float = 0.02,
    t_max_bound: float = 0.98,
) -> bool:
    """Liang-Barsky segment vs axis-aligned box intersection test."""
    x1, y1, x2, y2 = seg
    bx0, by0, bx1, by1 = box
    if bx1 <= bx0 or by1 <= by0:
        return False
    dx = x2 - x1
    dy = y2 - y1
    t0, t1 = t_min_bound, t_max_bound
    for p, q in (
        (-dx, x1 - bx0),
        (dx, bx1 - x1),
        (-dy, y1 - by0),
        (dy, by1 - y1),
    ):
        if abs(p) < 1e-9:
            if q < 0:
                return False
        else:
            r = q / p
            if p < 0:
                if r > t1:
                    return False
                if r > t0:
                    t0 = r
            else:
                if r < t0:
                    return False
                if r < t1:
                    t1 = r
    return t0 < t1


def point_near_box(x: float, y: float, box: tuple[float, float, float, float], tol: float = 8.0) -> bool:
    bx0, by0, bx1, by1 = box
    return (bx0 - tol) <= x <= (bx1 + tol) and (by0 - tol) <= y <= (by1 + tol)


def analyze_svg(svg_path: Path, base_root: Path) -> dict:
    raw = svg_path.read_text(encoding="utf-8", errors="replace")
    parent_up = svg_path.parent.parent
    is_puml = (
        ("<!--SRC=[" in raw)
        or (parent_up / "puml" / f"{svg_path.stem}.puml").exists()
        or svg_path.with_suffix(".puml").exists()
    )
    is_wd = (
        (parent_up / "wavedrom" / f"{svg_path.stem}.json").exists()
        or svg_path.with_suffix(".json").exists()
    )
    src_kind = "plantuml" if is_puml else ("wavedrom" if is_wd else "native_svg")

    try:
        root = ET.fromstring(raw.lstrip("\ufeff"))
    except ET.ParseError as exc:
        print(f"[WARN] Skipping invalid XML {svg_path.as_posix()}: {exc}", file=sys.stderr)
        return {
            "rel": svg_path.name,
            "kind": src_kind,
            "w": 0,
            "h": 0,
            "hw_ratio": 0.0,
            "texts": 0,
            "edges": 0,
            "crossings": 0,
            "edge_card_hits": 0,
            "text_edge_hits": 0,
            "tier": "C",
            "flags": ["invalid_xml"],
        }
    vb = root.attrib.get("viewBox", "")
    m = re.match(r"^\s*([0-9.-]+)[\s,]+([0-9.-]+)[\s,]+([0-9.]+)[\s,]+([0-9.]+)", vb)
    w = float(m.group(3)) if m else (parse_num(root.attrib.get("width")) or 0.0)
    h = float(m.group(4)) if m else (parse_num(root.attrib.get("height")) or 0.0)

    class_fs = parse_style_class_font_sizes(root)
    texts: list[str] = []
    text_boxes: list[tuple[str, float, float, float, float]] = []
    raw_rects: list[tuple[float, float, float, float, float, float, str]] = []
    edge_groups: list[list[tuple[float, float, float, float]]] = []
    marked_edge_segs: list[tuple[float, float, float, float]] = []

    for el, tag, tx, ty in iter_visible_with_offset(root):
        if tag == "text":
            txt = "".join(el.itertext()).strip()
            if not txt:
                continue
            texts.append(txt)
            bx = parse_num(el.attrib.get("x"))
            by = parse_num(el.attrib.get("y"))
            if bx is None and by is None and tx == 0.0 and ty == 0.0:
                continue
            ax = (bx or 0.0) + tx
            ay = (by or 0.0) + ty
            fs = resolve_text_font_size(el, class_fs)
            anchor = el.attrib.get("text-anchor", "start").strip()
            tw = parse_num(el.attrib.get("textLength")) or estimate_text_width(txt, fs)
            if anchor == "middle":
                tx0, tx1 = ax - tw / 2.0, ax + tw / 2.0
            elif anchor == "end":
                tx0, tx1 = ax - tw, ax
            else:
                tx0, tx1 = ax, ax + tw
            ty0, ty1 = ay - fs * 0.85, ay + fs * 0.2
            text_boxes.append((txt, tx0, ty0, tx1, ty1))
        elif tag == "rect":
            rw = parse_num(el.attrib.get("width")) or 0.0
            rh = parse_num(el.attrib.get("height")) or 0.0
            rx = (parse_num(el.attrib.get("x")) or 0.0) + tx
            ry = (parse_num(el.attrib.get("y")) or 0.0) + ty
            fill = get_style(el, "fill").lower()
            stroke = get_style(el, "stroke").lower()
            if rw <= 0 or rh <= 0:
                continue
            if fill in ("", "none", "transparent") and stroke in ("", "none"):
                continue
            if w > 0 and h > 0 and rw >= 0.85 * w and rh >= 0.85 * h:
                continue
            raw_rects.append((rx, ry, rx + rw, ry + rh, rw, rh, fill))
        elif tag == "path":
            fill = get_style(el, "fill").lower()
            stroke = get_style(el, "stroke").lower()
            dash = get_style(el, "stroke-dasharray")
            has_marker = bool(el.attrib.get("marker-end") or el.attrib.get("marker-start"))
            if stroke in ("", "none") or (fill not in ("", "none")):
                continue
            if dash and not has_marker:
                continue
            segs = extract_path_segments(el.attrib.get("d", ""), tx, ty)
            if segs:
                edge_groups.append(segs)
                if has_marker:
                    marked_edge_segs.extend(segs)
        elif tag == "polyline":
            fill = get_style(el, "fill").lower()
            stroke = get_style(el, "stroke").lower()
            dash = get_style(el, "stroke-dasharray")
            has_marker = bool(el.attrib.get("marker-end") or el.attrib.get("marker-start"))
            if stroke in ("", "none") or (fill not in ("", "none")):
                continue
            if dash and not has_marker:
                continue
            nums = [float(v) for v in re.findall(r"-?[0-9]+(?:\.[0-9]+)?", el.attrib.get("points", ""))]
            segs = []
            for k in range(0, len(nums) - 2, 2):
                x1, y1, x2, y2 = nums[k] + tx, nums[k + 1] + ty, nums[k + 2] + tx, nums[k + 3] + ty
                if math.hypot(x2 - x1, y2 - y1) >= 12.0:
                    segs.append((x1, y1, x2, y2))
            if segs:
                edge_groups.append(segs)
                if has_marker:
                    marked_edge_segs.extend(segs)
        elif tag == "line":
            stroke = get_style(el, "stroke").lower()
            dash = get_style(el, "stroke-dasharray")
            has_marker = bool(el.attrib.get("marker-end") or el.attrib.get("marker-start"))
            if stroke in ("", "none"):
                continue
            if dash and not has_marker:
                continue
            x1 = (parse_num(el.attrib.get("x1")) or 0.0) + tx
            y1 = (parse_num(el.attrib.get("y1")) or 0.0) + ty
            x2 = (parse_num(el.attrib.get("x2")) or 0.0) + tx
            y2 = (parse_num(el.attrib.get("y2")) or 0.0) + ty
            if math.hypot(x2 - x1, y2 - y1) < 18.0:
                continue
            edge_groups.append([(x1, y1, x2, y2)])
            if has_marker:
                marked_edge_segs.append((x1, y1, x2, y2))

    # Identify leaf node cards (exclude outer container frames that enclose other cards)
    candidate_cards = [
        (x0, y0, x1, y1)
        for (x0, y0, x1, y1, rw, rh, fill) in raw_rects
        if rw >= 44.0 and rh >= 24.0 and not (rw > 460.0 and rh > 150.0) and fill not in ("", "none", "transparent")
    ]
    leaf_cards: list[tuple[float, float, float, float]] = []
    for idx, c in enumerate(candidate_cards):
        encloses_other = any(
            j != idx
            and c[0] <= o[0] - 2.0
            and c[1] <= o[1] - 2.0
            and c[2] >= o[2] + 2.0
            and c[3] >= o[3] + 2.0
            for j, o in enumerate(candidate_cards)
        )
        if not encloses_other:
            leaf_cards.append(c)

    # Count distinct crossing pairs, edge-through-card hits, and text-on-edge hits (skip WaveDrom)
    crossings = 0
    edge_card_hits = 0
    text_edge_hits = 0
    if src_kind != "wavedrom":
        capped = edge_groups[:200]
        n = len(capped)
        for i in range(n):
            for j in range(i + 1, n):
                hit = False
                for sa in capped[i]:
                    for sb in capped[j]:
                        if segments_strictly_cross(sa, sb):
                            hit = True
                            break
                    if hit:
                        break
                if hit:
                    crossings += 1

        # Edge-through-unrelated-leaf-card detection (only check marked connector arrows in native SVG)
        if src_kind == "native_svg" and marked_edge_segs and leaf_cards:
            seen_ec: set[tuple[int, int]] = set()
            for si, seg in enumerate(marked_edge_segs[:200]):
                x1, y1, x2, y2 = seg
                for ci, card in enumerate(leaf_cards):
                    if point_near_box(x1, y1, card, tol=10.0) or point_near_box(x2, y2, card, tol=10.0):
                        continue
                    inner = (card[0] + 4.0, card[1] + 4.0, card[2] - 4.0, card[3] - 4.0)
                    if segment_intersects_box(seg, inner):
                        seen_ec.add((si, ci))
            edge_card_hits = len(seen_ec)

        # Connector slicing straight through text glyph band (skip texts wrapped in a label pill)
        if src_kind == "native_svg" and marked_edge_segs and text_boxes:
            pill_rects = [
                (x0, y0, x1, y1)
                for (x0, y0, x1, y1, rw, rh, fill) in raw_rects
                if rw <= 320.0 and rh <= 54.0 and fill not in ("", "none", "transparent")
            ]
            seen_te: set[tuple[int, int]] = set()
            for ti, (_, tx0, ty0, tx1, ty1) in enumerate(text_boxes):
                wrapped_by_pill = any(
                    px0 <= tx0 + 3.0 and px1 >= tx1 - 3.0 and py0 <= ty0 + 3.0 and py1 >= ty1 - 3.0
                    for (px0, py0, px1, py1) in pill_rects
                )
                if wrapped_by_pill:
                    continue
                core = (tx0 + 2.0, ty0 + 2.5, tx1 - 2.0, ty1 - 2.5)
                for si, seg in enumerate(marked_edge_segs[:200]):
                    if segment_intersects_box(seg, core):
                        seen_te.add((si, ti))
            text_edge_hits = len(seen_te)

    hw_ratio = (h / w) if w > 0 else 0.0
    score_flags: list[str] = []
    tier = "A"

    # Grade ALL non-WaveDrom SVGs uniformly (both native SVG & PlantUML)
    if src_kind != "wavedrom":
        if crossings >= 2:
            score_flags.append(f"crossings={crossings}")
            tier = "C"
        elif crossings == 1:
            score_flags.append("crossings=1")
            tier = "B"
        if edge_card_hits >= 1:
            score_flags.append(f"edge_thru_card={edge_card_hits}")
            tier = "C"
        if text_edge_hits >= 1:
            score_flags.append(f"text_on_edge={text_edge_hits}")
            tier = "C" if text_edge_hits >= 2 else ("C" if tier == "C" else "B")
        if h > 1100:
            score_flags.append(f"tall={h:.0f}px")
            tier = "C"
        elif h > 1020 and tier == "A":
            score_flags.append(f"tall={h:.0f}px")
            tier = "B"
        if hw_ratio > 2.0:
            score_flags.append(f"skinny(h/w={hw_ratio:.2f})")
            tier = "C" if tier == "C" else "B"
        if len(edge_groups) >= 35 and h > 850:
            score_flags.append(f"dense_edges={len(edge_groups)}")
            tier = "C"
        if len(texts) < 4:
            score_flags.append(f"sparse_texts={len(texts)}")
            if tier == "A":
                tier = "B"

    try:
        rel_str = svg_path.relative_to(base_root).as_posix()
    except ValueError:
        rel_str = svg_path.name

    return {
        "rel": rel_str,
        "kind": src_kind,
        "w": int(round(w)),
        "h": int(round(h)),
        "hw_ratio": round(hw_ratio, 2),
        "texts": len(texts),
        "edges": len(edge_groups),
        "crossings": crossings,
        "edge_card_hits": edge_card_hits,
        "text_edge_hits": text_edge_hits,
        "tier": tier,
        "flags": score_flags,
    }


def main() -> int:
    args = sys.argv[1:]
    json_out = None
    json_stdout = False
    strict = False
    targets: list[Path] = []
    i = 0
    while i < len(args):
        if args[i] == "--json" and i + 1 < len(args):
            json_out = Path(args[i + 1])
            i += 2
        elif args[i] == "--json-stdout":
            json_stdout = True
            i += 1
        elif args[i] == "--strict":
            strict = True
            i += 1
        else:
            targets.append(Path(args[i]))
            i += 1
    if not targets:
        targets = [Path(".")]

    results: list[dict] = []
    for t in targets:
        if t.is_file():
            if t.suffix.lower() != ".svg":
                print(f"[ERROR] Not an SVG file: {t}", file=sys.stderr)
                return 2
            results.append(analyze_svg(t, t.parent))
        elif t.is_dir():
            for s in sorted(t.rglob("*.svg")):
                results.append(analyze_svg(s, t))
        else:
            print(f"[ERROR] Path not found: {t}", file=sys.stderr)
            return 2

    by_tier: dict[str, list[dict]] = {"A": [], "B": [], "C": []}
    for r in results:
        by_tier[r["tier"]].append(r)

    if json_stdout:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        print(f"=== SVG Aesthetic & Geometric Routing Audit ({len(results)} SVGs) ===")
        print(f"  Tier A (Clean):      {len(by_tier['A'])}")
        print(f"  Tier B (Tune):       {len(by_tier['B'])}")
        print(f"  Tier C (Redraw):     {len(by_tier['C'])}")

        if by_tier["C"]:
            print("\n--- Tier C Candidates (sorted by crossings + height) ---")
            for r in sorted(by_tier["C"], key=lambda x: (-x["crossings"], -x["edge_card_hits"], -x["h"])):
                print(
                    f"  [C] {r['rel']} ({r['w']}x{r['h']}, x={r['crossings']}, card={r['edge_card_hits']}, "
                    f"txt={r['text_edge_hits']}, edges={r['edges']}) -> {', '.join(r['flags'])}"
                )

        if by_tier["B"]:
            print("\n--- Tier B Candidates ---")
            for r in sorted(by_tier["B"], key=lambda x: (-x["crossings"], -x["h"])):
                print(
                    f"  [B] {r['rel']} ({r['w']}x{r['h']}, x={r['crossings']}, card={r['edge_card_hits']}, "
                    f"txt={r['text_edge_hits']}, edges={r['edges']}) -> {', '.join(r['flags'])}"
                )

        if len(results) <= 10 and by_tier["A"]:
            for r in by_tier["A"]:
                print(
                    f"  [A] {r['rel']} ({r['w']}x{r['h']}, x={r['crossings']}, card={r['edge_card_hits']}, "
                    f"txt={r['text_edge_hits']}, edges={r['edges']}, hw={r['hw_ratio']})"
                )

    if json_out is not None:
        json_out.parent.mkdir(parents=True, exist_ok=True)
        json_out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    if strict:
        bad = [
            r
            for r in results
            if r["crossings"] >= 1
            or r["edge_card_hits"] >= 1
            or r["text_edge_hits"] >= 1
            or r["hw_ratio"] > 2.0
            or "invalid_xml" in r["flags"]
        ]
        if bad:
            if not json_stdout:
                print(f"[STRICT FAIL] {len(bad)} SVG(s) failed strict geometric/aspect check.")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
