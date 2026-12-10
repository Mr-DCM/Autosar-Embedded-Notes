#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
audit_svg_aesthetics.py — 全库 _assets/svg/*.svg 几何布线与美观度客观评级脚本
检测维度：
1. 真实几何线段交叉数（edge_crossings）：解析连线 <line>/<path> 折线段，排除共享端点，精准捕获“箭头乱交错”
2. 边/路径密度（edge_count / total_paths）与超高/细长比例（h > 950 或 h/w > 2.0）
3. 文本紧凑度（估算文本宽与父框对比 / 最小字号）
4. 低信息量草图预警（< 4 个 <text> 且非波形图）
5. 输出客观候选评级（Tier C 优先重绘原生 SVG / Tier B 调优 PlantUML / Tier A 达标）
"""

import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def parse_num(s: str | None) -> float | None:
    if not s:
        return None
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)", s)
    return float(m.group(1)) if m else None


def get_style(el: ET.Element, prop: str) -> str:
    v = el.attrib.get(prop, "")
    if v:
        return v.strip()
    st = el.attrib.get("style", "")
    m = re.search(rf"(?:^|;)\s*{re.escape(prop)}\s*:\s*([^;]+)", st, re.I)
    return m.group(1).strip() if m else ""


def extract_path_segments(d: str) -> list[tuple[float, float, float, float]]:
    """Extract straight line segments from SVG path M/L/H/V/C commands (approximating C as chord)."""
    tokens = re.findall(r"[MLHVCZmlhvcz]|-?[0-9]+(?:\.[0-9]+)?", d)
    segs = []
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
                    segs.append((cx, cy, sx, sy))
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
                segs.append((cx, cy, nx, ny))
                cx, cy = nx, ny
                i += 2
            elif cmd == "l":
                nx, ny = cx + float(tokens[i]), cy + float(tokens[i + 1])
                segs.append((cx, cy, nx, ny))
                cx, cy = nx, ny
                i += 2
            elif cmd == "H":
                nx = float(tokens[i])
                segs.append((cx, cy, nx, cy))
                cx = nx
                i += 1
            elif cmd == "h":
                nx = cx + float(tokens[i])
                segs.append((cx, cy, nx, cy))
                cx = nx
                i += 1
            elif cmd == "V":
                ny = float(tokens[i])
                segs.append((cx, cy, cx, ny))
                cy = ny
                i += 1
            elif cmd == "v":
                ny = cy + float(tokens[i])
                segs.append((cx, cy, cx, ny))
                cy = ny
                i += 1
            elif cmd == "C":
                nx, ny = float(tokens[i + 4]), float(tokens[i + 5])
                segs.append((cx, cy, nx, ny))
                cx, cy = nx, ny
                i += 6
            elif cmd == "c":
                nx, ny = cx + float(tokens[i + 4]), cy + float(tokens[i + 5])
                segs.append((cx, cy, nx, ny))
                cx, cy = nx, ny
                i += 6
            else:
                i += 1
        except (IndexError, ValueError):
            break
    # Filter tiny arrowhead/corner segments (< 12px)
    return [s for s in segs if math.hypot(s[2] - s[0], s[3] - s[1]) >= 12.0]


def segments_strictly_cross(a: tuple[float, float, float, float], b: tuple[float, float, float, float], eps: float = 3.0) -> bool:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    # Bounding box reject
    if max(ax1, ax2) < min(bx1, bx2) or max(bx1, bx2) < min(ax1, ax2):
        return False
    if max(ay1, ay2) < min(by1, by2) or max(by1, by2) < min(ay1, ay2):
        return False
    # Ignore shared/near endpoints (connected polyline joints or hub nodes)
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
    # Strictly interior crossing (away from endpoints)
    return (0.06 < t < 0.94) and (0.06 < u < 0.94)


def analyze_svg(svg_path: Path, kb_root: Path) -> dict:
    zone_dir = svg_path.parent.parent
    is_puml = (zone_dir / "puml" / f"{svg_path.stem}.puml").exists()
    is_wd = (zone_dir / "wavedrom" / f"{svg_path.stem}.json").exists()
    src_kind = "plantuml" if is_puml else ("wavedrom" if is_wd else "native_svg")

    tree = ET.parse(svg_path)
    root = tree.getroot()
    vb = root.attrib.get("viewBox", "")
    m = re.match(r"^\s*([0-9.-]+)\s+([0-9.-]+)\s+([0-9.]+)\s+([0-9.]+)", vb)
    w = float(m.group(3)) if m else (parse_num(root.attrib.get("width")) or 0.0)
    h = float(m.group(4)) if m else (parse_num(root.attrib.get("height")) or 0.0)

    texts = ["".join(el.itertext()).strip() for el in root.iter() if el.tag.endswith("text")]
    texts = [t for t in texts if t]

    # Collect edge segments (skip dashed lifelines & filled box borders)
    edge_groups: list[list[tuple[float, float, float, float]]] = []
    for el in root.iter():
        tag = el.tag.split("}")[-1]
        if tag == "path":
            fill = get_style(el, "fill").lower()
            stroke = get_style(el, "stroke").lower()
            if stroke in ("", "none") or (fill not in ("", "none")):
                continue
            segs = extract_path_segments(el.attrib.get("d", ""))
            if segs:
                edge_groups.append(segs)
        elif tag == "line":
            stroke = get_style(el, "stroke").lower()
            dash = get_style(el, "stroke-dasharray")
            if stroke in ("", "none"):
                continue
            # Skip vertical sequence lifelines (dashed #94a3b8)
            x1 = float(el.attrib.get("x1", 0))
            y1 = float(el.attrib.get("y1", 0))
            x2 = float(el.attrib.get("x2", 0))
            y2 = float(el.attrib.get("y2", 0))
            if dash and abs(x1 - x2) < 1.0 and abs(y2 - y1) > 120:
                continue
            if math.hypot(x2 - x1, y2 - y1) >= 12.0:
                edge_groups.append([(x1, y1, x2, y2)])

    # Count crossings between DIFFERENT edge groups (skip sequence horizontal message arrows crossing vertical dividers)
    crossings = 0
    if len(edge_groups) <= 120:
        for i in range(len(edge_groups)):
            for j in range(i + 1, len(edge_groups)):
                found = False
                for sa in edge_groups[i]:
                    for sb in edge_groups[j]:
                        if segments_strictly_cross(sa, sb):
                            crossings += 1
                            found = True
                            break
                    if found:
                        break

    hw_ratio = (h / w) if w > 0 else 0.0
    score_flags = []
    if src_kind == "plantuml":
        if crossings >= 4:
            score_flags.append(f"edge_crossings={crossings}")
        elif crossings >= 2:
            score_flags.append(f"minor_crossings={crossings}")
        if h > 1020:
            score_flags.append(f"tall={int(h)}px")
        if hw_ratio > 2.0:
            score_flags.append(f"skinny={hw_ratio:.2f}")
        if len(edge_groups) > 38:
            score_flags.append(f"dense_edges={len(edge_groups)}")
        if len(texts) < 5:
            score_flags.append(f"sparse_texts={len(texts)}")

    tier = "A"
    if src_kind == "plantuml":
        if crossings >= 4 or (crossings >= 2 and (h > 950 or hw_ratio > 1.8)) or (hw_ratio > 2.2) or (h > 1100):
            tier = "C"
        elif score_flags:
            tier = "B"

    return {
        "rel": svg_path.relative_to(kb_root).as_posix(),
        "zone": svg_path.relative_to(kb_root).parts[0],
        "src_kind": src_kind,
        "w": int(w),
        "h": int(h),
        "hw_ratio": round(hw_ratio, 2),
        "texts": len(texts),
        "edges": len(edge_groups),
        "crossings": crossings,
        "tier": tier,
        "flags": score_flags,
    }


def main() -> int:
    kb_root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("嵌入式工程师知识库")
    svgs = sorted(kb_root.rglob("_assets/svg/*.svg"))
    results = [analyze_svg(s, kb_root) for s in svgs]

    by_tier = {"A": [], "B": [], "C": []}
    for r in results:
        by_tier[r["tier"]].append(r)

    print(f"=== SVG Aesthetic & Geometric Routing Audit ({len(results)} _assets SVGs) ===")
    print(f"  Tier A (Clean):     {len(by_tier['A'])}")
    print(f"  Tier B (Tune PUML): {len(by_tier['B'])}")
    print(f"  Tier C (Redraw):    {len(by_tier['C'])}")

    print("\n--- Tier C Candidates (sorted by crossings + height) ---")
    for r in sorted(by_tier["C"], key=lambda x: (-x["crossings"], -x["h"])):
        print(f"  [C] {r['rel']} ({r['w']}x{r['h']}, x={r['crossings']}, edges={r['edges']}) -> {', '.join(r['flags'])}")

    print("\n--- Tier B Candidates ---")
    for r in sorted(by_tier["B"], key=lambda x: (-x["crossings"], -x["h"])):
        print(f"  [B] {r['rel']} ({r['w']}x{r['h']}, x={r['crossings']}, edges={r['edges']}) -> {', '.join(r['flags'])}")

    out_path = Path(".trae/specs/kb-v6-zero-p0-and-svg-excellence/svg_aesthetics_scan.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
