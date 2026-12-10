#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_wavedrom_svg.py — WaveDrom JSON/JS 对象 -> HTML-SVG 同款 7 色风格静态 SVG 渲染器
支持：
1. signal 模式：0 / 1 / h / l / H / L / x / z / p / P / n / N / = / 2..9 / . / | (以及 r 锯齿计数波)
2. reg 模式：寄存器/数据场位域框图 ({ reg: [{bits, name, attr}, ...] })
3. head.text / foot.text / tick / node / edge 注释与阶段标尺
4. 自适应周期宽度，防止长中文 data 标签被截断或压字

用法：
  python tools/render_wavedrom_svg.py <input.json> <output.svg>
"""

import ast
import html
import json
import re
import sys
from pathlib import Path

# 7-Color HTML-SVG Design System Tokens
PALETTE = {
    "2": ("#EDF3FA", "#7A96BC", "#2F4B6E"),  # 工程蓝
    "=": ("#EDF3FA", "#7A96BC", "#2F4B6E"),
    "3": ("#FFF2CC", "#BF9000", "#8A6100"),  # 信号黄
    "4": ("#EAF4E4", "#5B9A4D", "#3F6F35"),  # 硬件绿
    "5": ("#FDF0E3", "#E07B39", "#B3541E"),  # 驱动橙
    "6": ("#F0EBFA", "#7B5FB5", "#5B3E96"),  # 核心紫
    "7": ("#FCEAEA", "#D9534F", "#A12F2B"),  # 告警红
    "8": ("#EDF3FA", "#7A96BC", "#2F4B6E"),
    "9": ("#EAF4E4", "#5B9A4D", "#3F6F35"),
}


def parse_js_obj(raw: str) -> dict:
    raw = raw.strip()
    # Try strict JSON first
    try:
        return json.loads(raw)
    except Exception:
        pass
    # Strip trailing comments // ...
    lines = []
    for ln in raw.splitlines():
        ln = re.sub(r"//(?=(?:[^'\"]*['\"][^'\"]*['\"])*[^'\"]*$).*$", "", ln)
        lines.append(ln)
    s = "\n".join(lines)
    # Quote unquoted JS object keys safely outside strings
    tokens = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch in ("'", '"'):
            quote = ch
            j = i + 1
            buf = ['"']
            while j < n:
                c = s[j]
                if c == "\\" and j + 1 < n:
                    nxt = s[j + 1]
                    if nxt == "'" and quote == "'":
                        buf.append("'")
                    elif nxt == '"' and quote == '"':
                        buf.append('\\"')
                    else:
                        buf.append("\\" + nxt)
                    j += 2
                    continue
                if c == quote:
                    break
                if c == '"' and quote == "'":
                    buf.append('\\"')
                else:
                    buf.append(c)
                j += 1
            buf.append('"')
            tokens.append("".join(buf))
            i = j + 1
        elif ch.isalpha() or ch == "_":
            j = i
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            ident = s[i:j]
            k = j
            while k < n and s[k] in " \t":
                k += 1
            if k < n and s[k] == ":":
                tokens.append(f'"{ident}"')
            elif ident == "true":
                tokens.append("true")
            elif ident == "false":
                tokens.append("false")
            elif ident == "null":
                tokens.append("null")
            else:
                tokens.append(ident)
            i = j
        else:
            tokens.append(ch)
            i += 1
    fixed = "".join(tokens)
    fixed = re.sub(r",(\s*[}\]])", r"\1", fixed)
    return json.loads(fixed)


def text_display_width(s: str, font_px: float = 13.0) -> float:
    w = 0.0
    for ch in s:
        w += font_px if ord(ch) > 127 else font_px * 0.58
    return w


def expand_wave(wave: str, period: float = 1.0) -> list[str]:
    if not wave:
        return []
    out: list[str] = []
    rep = max(1, int(round(period)))
    for ch in wave:
        out.append(ch)
        if rep > 1:
            out.extend(["."] * (rep - 1))
    return out


def render_signal_svg(spec: dict) -> str:
    signals = [s for s in spec.get("signal", []) if isinstance(s, dict) and s.get("wave")]
    if not signals:
        raise ValueError("No valid signal entries found")

    head_txt = ""
    tick_start = None
    if isinstance(spec.get("head"), dict):
        head_txt = spec["head"].get("text", "")
        tick_start = spec["head"].get("tick")
    foot_txt = ""
    if isinstance(spec.get("foot"), dict):
        foot_txt = spec["foot"].get("text", "")
    edges = spec.get("edge", [])

    expanded = []
    max_len = 0
    for sig in signals:
        arr = expand_wave(sig.get("wave", ""), sig.get("period", 1))
        max_len = max(max_len, len(arr))
        expanded.append((sig, arr))

    # Determine adaptive cell width so longest data label fits cleanly
    max_name_w = max(text_display_width(sig.get("name", ""), 14.0) for sig in signals)
    left_margin = max(140.0, max_name_w + 36.0)

    req_cell_w = 42.0
    for sig, arr in expanded:
        data_list = list(sig.get("data", []))
        di = 0
        idx = 0
        while idx < len(arr):
            ch = arr[idx]
            span = 1
            while idx + span < len(arr) and arr[idx + span] == ".":
                span += 1
            if ch in PALETTE and di < len(data_list):
                lbl = str(data_list[di])
                di += 1
                needed = (text_display_width(lbl, 12.5) + 22.0) / span
                req_cell_w = max(req_cell_w, needed)
            idx += span

    cell_w = min(84.0, max(38.0, req_cell_w))
    grid_w = max_len * cell_w
    right_margin = 40.0
    width = max(720, int(round(left_margin + grid_w + right_margin)))
    if width > 1180 and max_len > 0:
        cell_w = max(24.0, (1180.0 - left_margin - right_margin) / max_len)
        grid_w = max_len * cell_w
        width = int(round(left_margin + grid_w + right_margin))

    top_y = 68.0 if head_txt else 32.0
    if tick_start is not None:
        top_y += 22.0
    row_h = 54.0
    row_gap = 12.0
    wave_h = 34.0
    signals_h = len(signals) * (row_h + row_gap)
    edge_h = 34.0 * len(edges) if edges else 0.0
    foot_h = 48.0 if foot_txt else 0.0
    height = int(round(top_y + signals_h + edge_h + foot_h + 26.0))

    esc = html.escape
    parts: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="Microsoft YaHei, PingFang SC, Noto Sans SC, sans-serif">',
        f'  <rect x="0" y="0" width="{width}" height="{height}" fill="#FFFFFF"/>',
    ]

    if head_txt:
        parts.append(
            f'  <text x="{width / 2:.1f}" y="34" text-anchor="middle" font-size="18" font-weight="bold" fill="#1F3A5F">{esc(head_txt)}</text>'
        )

    # Vertical grid & tick labels
    grid_top = top_y - 6
    grid_bot = top_y + len(signals) * (row_h + row_gap) - row_gap
    for c in range(max_len + 1):
        gx = left_margin + c * cell_w
        parts.append(
            f'  <line x1="{gx:.1f}" y1="{grid_top:.1f}" x2="{gx:.1f}" y2="{grid_bot:.1f}" stroke="#E2E8F0" stroke-width="1" stroke-dasharray="3,3"/>'
        )
        if tick_start is not None and isinstance(tick_start, (int, float)) and c < max_len:
            tval = int(tick_start) + c
            parts.append(
                f'  <text x="{gx + cell_w / 2:.1f}" y="{grid_top - 6:.1f}" text-anchor="middle" font-size="11" fill="#64748B">{tval}</text>'
            )

    node_coords: dict[str, tuple[float, float]] = {}

    for r_idx, (sig, arr) in enumerate(expanded):
        ry = top_y + r_idx * (row_h + row_gap)
        y_top = ry + 10.0
        y_mid = ry + 10.0 + wave_h / 2.0
        y_bot = ry + 10.0 + wave_h

        # Alternating subtle row card background
        parts.append(
            f'  <rect x="16" y="{ry + 2:.1f}" width="{width - 32}" height="{row_h - 4:.1f}" rx="8" fill="#F8FAFC" stroke="#E2E8F0" stroke-width="1"/>'
        )
        parts.append(
            f'  <text x="{left_margin - 14:.1f}" y="{y_mid + 5:.1f}" text-anchor="end" font-size="13.5" font-weight="bold" fill="#2F4B6E">{esc(sig.get("name", ""))}</text>'
        )

        # Record nodes if any
        node_str = sig.get("node", "")
        for ni, nch in enumerate(node_str):
            if nch != "." and ni < max_len:
                node_coords[nch] = (left_margin + ni * cell_w + cell_w * 0.25, y_mid)

        data_list = list(sig.get("data", []))
        di = 0
        i = 0
        while i < len(arr):
            ch = arr[i]
            span = 1
            while i + span < len(arr) and arr[i + span] == ".":
                span += 1
            x0 = left_margin + i * cell_w
            x1 = x0 + span * cell_w
            dx = min(6.0, cell_w * 0.16)

            # Previous state for clean vertical edge
            prev_ch = arr[i - 1] if i > 0 else ch
            if prev_ch == ".":
                # Walk backwards to find active token
                pi = i - 1
                while pi >= 0 and arr[pi] == ".":
                    pi -= 1
                prev_ch = arr[pi] if pi >= 0 else ch

            if ch in ("0", "l", "L"):
                if i > 0 and prev_ch in ("1", "h", "H"):
                    parts.append(f'  <line x1="{x0:.1f}" y1="{y_top:.1f}" x2="{x0:.1f}" y2="{y_bot:.1f}" stroke="#2F4B6E" stroke-width="2"/>')
                parts.append(f'  <line x1="{x0:.1f}" y1="{y_bot:.1f}" x2="{x1:.1f}" y2="{y_bot:.1f}" stroke="#2F4B6E" stroke-width="2"/>')
            elif ch in ("1", "h", "H"):
                if i > 0 and prev_ch in ("0", "l", "L"):
                    parts.append(f'  <line x1="{x0:.1f}" y1="{y_bot:.1f}" x2="{x0:.1f}" y2="{y_top:.1f}" stroke="#2F4B6E" stroke-width="2"/>')
                parts.append(f'  <line x1="{x0:.1f}" y1="{y_top:.1f}" x2="{x1:.1f}" y2="{y_top:.1f}" stroke="#2F4B6E" stroke-width="2"/>')
            elif ch in ("p", "P", "n", "N"):
                rising = ch in ("p", "P")
                pts = []
                for k in range(span):
                    cx0 = x0 + k * cell_w
                    cxm = cx0 + cell_w / 2.0
                    cx1 = cx0 + cell_w
                    ya, yb = (y_bot, y_top) if rising else (y_top, y_bot)
                    pts.extend([
                        f"{cx0:.1f},{ya:.1f}",
                        f"{cx0:.1f},{yb:.1f}",
                        f"{cxm:.1f},{yb:.1f}",
                        f"{cxm:.1f},{ya:.1f}",
                        f"{cx1:.1f},{ya:.1f}",
                    ])
                parts.append(f'  <polyline points="{" ".join(pts)}" fill="none" stroke="#5A6B84" stroke-width="1.8"/>')
                if ch in ("P", "N"):
                    # Clock edge arrow marker in middle of first cycle
                    ax = x0
                    ay = y_mid
                    dir_tri = f"{ax-4:.1f},{ay+4:.1f} {ax:.1f},{ay-4:.1f} {ax+4:.1f},{ay+4:.1f}" if rising else f"{ax-4:.1f},{ay-4:.1f} {ax:.1f},{ay+4:.1f} {ax+4:.1f},{ay-4:.1f}"
                    parts.append(f'  <polygon points="{dir_tri}" fill="#E07B39"/>')
            elif ch == "r":
                # Sawtooth counter ramp
                pts = []
                for k in range(span):
                    cx0 = x0 + k * cell_w
                    cx1 = cx0 + cell_w
                    pts.extend([f"{cx0:.1f},{y_bot:.1f}", f"{cx1:.1f},{y_top:.1f}", f"{cx1:.1f},{y_bot:.1f}"])
                parts.append(f'  <polyline points="{" ".join(pts)}" fill="none" stroke="#5B9A4D" stroke-width="1.8"/>')
            elif ch in ("x", "z"):
                fill_c = "#F1F5F9" if ch == "x" else "#FFFFFF"
                stroke_c = "#94A3B8"
                if ch == "x":
                    poly = f"{x0:.1f},{y_mid:.1f} {x0+dx:.1f},{y_top:.1f} {x1-dx:.1f},{y_top:.1f} {x1:.1f},{y_mid:.1f} {x1-dx:.1f},{y_bot:.1f} {x0+dx:.1f},{y_bot:.1f}"
                    parts.append(f'  <polygon points="{poly}" fill="{fill_c}" stroke="{stroke_c}" stroke-width="1.4" stroke-dasharray="3,2"/>')
                else:
                    parts.append(f'  <line x1="{x0:.1f}" y1="{y_mid:.1f}" x2="{x1:.1f}" y2="{y_mid:.1f}" stroke="{stroke_c}" stroke-width="1.6" stroke-dasharray="5,3"/>')
            elif ch == "|":
                # Gap divider marker
                parts.append(f'  <line x1="{x0:.1f}" y1="{y_top-2:.1f}" x2="{x0:.1f}" y2="{y_bot+2:.1f}" stroke="#2F4B6E" stroke-width="1.6"/>')
                parts.append(f'  <line x1="{x0+cell_w/2:.1f}" y1="{y_top-3:.1f}" x2="{x0+cell_w/2:.1f}" y2="{y_bot+3:.1f}" stroke="#D9534F" stroke-width="2" stroke-dasharray="3,2"/>')
            elif ch in PALETTE:
                fill_c, stroke_c, font_c = PALETTE[ch]
                poly = f"{x0:.1f},{y_mid:.1f} {x0+dx:.1f},{y_top:.1f} {x1-dx:.1f},{y_top:.1f} {x1:.1f},{y_mid:.1f} {x1-dx:.1f},{y_bot:.1f} {x0+dx:.1f},{y_bot:.1f}"
                parts.append(f'  <polygon points="{poly}" fill="{fill_c}" stroke="{stroke_c}" stroke-width="1.6"/>')
                if di < len(data_list):
                    lbl = str(data_list[di])
                    di += 1
                    fsize = 12 if text_display_width(lbl, 12.5) <= (x1 - x0 - 10) else 10.5
                    parts.append(
                        f'  <text x="{(x0 + x1) / 2:.1f}" y="{y_mid + 4:.1f}" text-anchor="middle" font-size="{fsize}" font-weight="bold" fill="{font_c}">{esc(lbl)}</text>'
                    )

            i += span

    # Render node letters and edge annotations below grid
    for nch, (nx, ny) in node_coords.items():
        parts.append(f'  <circle cx="{nx:.1f}" cy="{ny:.1f}" r="8" fill="#FFF2CC" stroke="#BF9000" stroke-width="1.4"/>')
        parts.append(f'  <text x="{nx:.1f}" y="{ny + 4:.1f}" text-anchor="middle" font-size="11" font-weight="bold" fill="#8A6100">{esc(nch)}</text>')

    cur_y = grid_bot + 16.0
    if edges:
        for ed in edges:
            parts.append(
                f'  <rect x="24" y="{cur_y:.1f}" width="{width - 48}" height="26" rx="6" fill="#FFF2CC" stroke="#BF9000" stroke-width="1"/>'
            )
            parts.append(
                f'  <text x="38" y="{cur_y + 17.5:.1f}" text-anchor="start" font-size="12.5" font-weight="bold" fill="#8A6100">时序约束 [{esc(ed)}]</text>'
            )
            cur_y += 32.0

    if foot_txt:
        parts.append(
            f'  <rect x="24" y="{cur_y + 4:.1f}" width="{width - 48}" height="38" rx="8" fill="#F7F9FC" stroke="#AAB8CC" stroke-width="1.4"/>'
        )
        parts.append(
            f'  <text x="{width / 2:.1f}" y="{cur_y + 28:.1f}" text-anchor="middle" font-size="13" fill="#3D4E66">{esc(foot_txt)}</text>'
        )

    parts.append("</svg>")
    return "\n".join(parts)


def render_reg_svg(spec: dict) -> str:
    fields = spec.get("reg", [])
    head_txt = spec.get("head", {}).get("text", "") if isinstance(spec.get("head"), dict) else ""
    total_bits = sum(int(f.get("bits", 1)) for f in fields)
    width = 1040
    height = 240 if head_txt else 200
    esc = html.escape
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="Microsoft YaHei, PingFang SC, Noto Sans SC, sans-serif">',
        f'  <rect x="0" y="0" width="{width}" height="{height}" fill="#FFFFFF"/>',
    ]
    y0 = 68 if head_txt else 32
    if head_txt:
        parts.append(f'  <text x="{width/2:.1f}" y="36" text-anchor="middle" font-size="18" font-weight="bold" fill="#1F3A5F">{esc(head_txt)}</text>')

    usable_w = width - 80
    palette_cycle = ["2", "4", "5", "6", "3"]
    cur_x = 40.0
    bit_offset = 0
    box_h = 84.0
    for idx, fld in enumerate(fields):
        bits = int(fld.get("bits", 1))
        bw = max(56.0, usable_w * (bits / max(1, total_bits)))
        fill_c, stroke_c, font_c = PALETTE[palette_cycle[idx % len(palette_cycle)]]
        parts.append(f'  <text x="{cur_x + 6:.1f}" y="{y0 - 8:.1f}" font-size="12" fill="#64748B">bit {bit_offset}</text>')
        if bits > 1:
            parts.append(f'  <text x="{cur_x + bw - 6:.1f}" y="{y0 - 8:.1f}" text-anchor="end" font-size="12" fill="#64748B">bit {bit_offset + bits - 1}</text>')
        parts.append(f'  <rect x="{cur_x:.1f}" y="{y0:.1f}" width="{bw - 4:.1f}" height="{box_h:.1f}" rx="8" fill="{fill_c}" stroke="{stroke_c}" stroke-width="1.6"/>')
        parts.append(f'  <text x="{cur_x + (bw - 4)/2:.1f}" y="{y0 + 36:.1f}" text-anchor="middle" font-size="14" font-weight="bold" fill="{font_c}">{esc(str(fld.get("name", "")))}</text>')
        attr = fld.get("attr", "")
        if attr:
            parts.append(f'  <text x="{cur_x + (bw - 4)/2:.1f}" y="{y0 + 62:.1f}" text-anchor="middle" font-size="12" fill="#4A5A72">{esc(str(attr))}</text>')
        cur_x += bw
        bit_offset += bits
    parts.append("</svg>")
    return "\n".join(parts)


def main() -> int:
    if len(sys.argv) != 3:
        print("Usage: python tools/render_wavedrom_svg.py <input.json> <output.svg>")
        return 2
    in_path = Path(sys.argv[1])
    out_path = Path(sys.argv[2])
    spec = parse_js_obj(in_path.read_text(encoding="utf-8"))
    if "reg" in spec:
        svg = render_reg_svg(spec)
    else:
        svg = render_signal_svg(spec)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(svg, encoding="utf-8")
    print(f"Rendered {out_path.as_posix()} ({len(svg)} chars)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
