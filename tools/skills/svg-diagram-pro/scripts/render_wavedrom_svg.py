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
  python render_wavedrom_svg.py <input.json> <output.svg>
"""

from __future__ import annotations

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


def parse_data_items(raw_data) -> list[str]:
    if isinstance(raw_data, str):
        return raw_data.split()
    if isinstance(raw_data, (list, tuple)):
        return [str(x) for x in raw_data]
    return []


def flatten_signals(items: list) -> list[dict]:
    out: list[dict] = []
    for item in items:
        if isinstance(item, dict) and item.get("wave"):
            out.append(item)
        elif isinstance(item, list):
            prefix = item[0] if (item and isinstance(item[0], str)) else ""
            for sub in flatten_signals(item[1:] if prefix else item):
                if prefix and not sub.get("name", "").startswith(prefix):
                    s_copy = dict(sub)
                    s_copy["name"] = f"{prefix}:{sub.get('name', '')}"
                    out.append(s_copy)
                else:
                    out.append(sub)
    return out


def render_signal_svg(spec: dict) -> str:
    signals = flatten_signals(spec.get("signal", []))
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
        data_list = parse_data_items(sig.get("data", []))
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
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="Microsoft YaHei, PingFang SC, Noto Sans CJK SC, Segoe UI, sans-serif">',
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

        # Record nodes if any (scale by signal period)
        node_str = sig.get("node", "")
        sig_period = max(1, int(sig.get("period", 1)))
        for ni, nch in enumerate(node_str):
            slot = ni * sig_period
            if nch != "." and slot < max_len:
                node_coords[nch] = (left_margin + slot * cell_w + cell_w * 0.25, y_mid)

        data_list = parse_data_items(sig.get("data", []))
        di = 0
        i = 0
        prev_end_y: float | None = None
        while i < len(arr):
            ch = arr[i]
            span = 1
            while i + span < len(arr) and arr[i + span] == ".":
                span += 1
            x0 = left_margin + i * cell_w
            x1 = x0 + span * cell_w
            dx = min(6.0, cell_w * 0.16)

            if ch == "0":
                if prev_end_y is not None and abs(prev_end_y - y_bot) > 0.5:
                    parts.append(f'  <line x1="{x0:.1f}" y1="{prev_end_y:.1f}" x2="{x0:.1f}" y2="{y_bot:.1f}" stroke="#2F4B6E" stroke-width="2"/>')
                parts.append(f'  <line x1="{x0:.1f}" y1="{y_bot:.1f}" x2="{x1:.1f}" y2="{y_bot:.1f}" stroke="#2F4B6E" stroke-width="2"/>')
                prev_end_y = y_bot
            elif ch == "1":
                if prev_end_y is not None and abs(prev_end_y - y_top) > 0.5:
                    parts.append(f'  <line x1="{x0:.1f}" y1="{prev_end_y:.1f}" x2="{x0:.1f}" y2="{y_top:.1f}" stroke="#2F4B6E" stroke-width="2"/>')
                parts.append(f'  <line x1="{x0:.1f}" y1="{y_top:.1f}" x2="{x1:.1f}" y2="{y_top:.1f}" stroke="#2F4B6E" stroke-width="2"/>')
                prev_end_y = y_top
            elif ch in ("h", "H"):
                # High pulse starting at y_bot and returning to y_bot
                if prev_end_y is not None and abs(prev_end_y - y_bot) > 0.5:
                    parts.append(f'  <line x1="{x0:.1f}" y1="{prev_end_y:.1f}" x2="{x0:.1f}" y2="{y_bot:.1f}" stroke="#5B9A4D" stroke-width="2"/>')
                rx1 = x0 + cell_w * 0.18
                rx2 = x0 + cell_w * 0.52
                parts.append(
                    f'  <polyline points="{x0:.1f},{y_bot:.1f} {rx1:.1f},{y_top:.1f} {rx2:.1f},{y_top:.1f} {rx2:.1f},{y_bot:.1f} {x1:.1f},{y_bot:.1f}" fill="none" stroke="#5B9A4D" stroke-width="2"/>'
                )
                if ch == "H":
                    ax = (x0 + rx1) / 2.0
                    ay = y_mid
                    parts.append(f'  <polygon points="{ax-3.5:.1f},{ay+3.5:.1f} {ax:.1f},{ay-3.5:.1f} {ax+3.5:.1f},{ay+3.5:.1f}" fill="#3F6F35"/>')
                prev_end_y = y_bot
            elif ch in ("l", "L"):
                # Low pulse starting at y_top and returning to y_top
                if prev_end_y is not None and abs(prev_end_y - y_top) > 0.5:
                    parts.append(f'  <line x1="{x0:.1f}" y1="{prev_end_y:.1f}" x2="{x0:.1f}" y2="{y_top:.1f}" stroke="#2F4B6E" stroke-width="2"/>')
                rx1 = x0 + cell_w * 0.18
                rx2 = x0 + cell_w * 0.52
                parts.append(
                    f'  <polyline points="{x0:.1f},{y_top:.1f} {rx1:.1f},{y_bot:.1f} {rx2:.1f},{y_bot:.1f} {rx2:.1f},{y_top:.1f} {x1:.1f},{y_top:.1f}" fill="none" stroke="#2F4B6E" stroke-width="2"/>'
                )
                if ch == "L":
                    ax = (x0 + rx1) / 2.0
                    ay = y_mid
                    parts.append(f'  <polygon points="{ax-3.5:.1f},{ay-3.5:.1f} {ax:.1f},{ay+3.5:.1f} {ax+3.5:.1f},{ay-3.5:.1f}" fill="#1F3A5F"/>')
                prev_end_y = y_top
            elif ch in ("p", "P", "n", "N"):
                rising = ch in ("p", "P")
                ya, yb = (y_bot, y_top) if rising else (y_top, y_bot)
                if prev_end_y is not None and abs(prev_end_y - ya) > 0.5:
                    parts.append(f'  <line x1="{x0:.1f}" y1="{prev_end_y:.1f}" x2="{x0:.1f}" y2="{ya:.1f}" stroke="#5A6B84" stroke-width="1.8"/>')
                pts = []
                for k in range(span):
                    cx0 = x0 + k * cell_w
                    cxm = cx0 + cell_w / 2.0
                    cx1 = cx0 + cell_w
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
                prev_end_y = ya
            elif ch == "r":
                # Sawtooth counter ramp
                pts = []
                for k in range(span):
                    cx0 = x0 + k * cell_w
                    cx1 = cx0 + cell_w
                    pts.extend([f"{cx0:.1f},{y_bot:.1f}", f"{cx1:.1f},{y_top:.1f}", f"{cx1:.1f},{y_bot:.1f}"])
                parts.append(f'  <polyline points="{" ".join(pts)}" fill="none" stroke="#5B9A4D" stroke-width="1.8"/>')
                prev_end_y = y_bot
            elif ch in ("x", "z"):
                prev_end_y = None
                fill_c = "#F1F5F9" if ch == "x" else "#FFFFFF"
                stroke_c = "#94A3B8"
                if ch == "x":
                    poly = f"{x0:.1f},{y_mid:.1f} {x0+dx:.1f},{y_top:.1f} {x1-dx:.1f},{y_top:.1f} {x1:.1f},{y_mid:.1f} {x1-dx:.1f},{y_bot:.1f} {x0+dx:.1f},{y_bot:.1f}"
                    parts.append(f'  <polygon points="{poly}" fill="{fill_c}" stroke="{stroke_c}" stroke-width="1.4" stroke-dasharray="3,2"/>')
                else:
                    parts.append(f'  <line x1="{x0:.1f}" y1="{y_mid:.1f}" x2="{x1:.1f}" y2="{y_mid:.1f}" stroke="{stroke_c}" stroke-width="1.6" stroke-dasharray="5,3"/>')
            elif ch == "|":
                # Gap divider marker
                prev_end_y = None
                parts.append(f'  <line x1="{x0:.1f}" y1="{y_top-2:.1f}" x2="{x0:.1f}" y2="{y_bot+2:.1f}" stroke="#2F4B6E" stroke-width="1.6"/>')
                parts.append(f'  <line x1="{x0+cell_w/2:.1f}" y1="{y_top-3:.1f}" x2="{x0+cell_w/2:.1f}" y2="{y_bot+3:.1f}" stroke="#D9534F" stroke-width="2" stroke-dasharray="3,2"/>')
            elif ch in PALETTE:
                prev_end_y = None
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
    raw_fields = spec.get("reg", [])
    if not raw_fields:
        raise ValueError("No valid 'reg' bitfield entries found")
    cfg = spec.get("config", {}) if isinstance(spec.get("config"), dict) else {}
    head_txt = spec.get("head", {}).get("text", "") if isinstance(spec.get("head"), dict) else ""
    foot_txt = spec.get("foot", {}).get("text", "") if isinstance(spec.get("foot"), dict) else ""
    total_bits = max(int(cfg.get("bits", 0)), sum(int(f.get("bits", 1)) for f in raw_fields))
    lanes = max(1, int(cfg.get("lanes", 2 if total_bits >= 24 else 1)))
    bits_per_lane = max(1, (total_bits + lanes - 1) // lanes)
    msb_left = bool(cfg.get("msb_left", True))

    # Split fields cleanly into lanes by bit boundaries
    lane_fields: list[list[tuple[int, int, dict]]] = [[] for _ in range(lanes)]
    bit_pos = 0
    for fld in raw_fields:
        rem = int(fld.get("bits", 1))
        while rem > 0:
            ln_idx = min(lanes - 1, bit_pos // bits_per_lane)
            lane_end = (ln_idx + 1) * bits_per_lane
            take = min(rem, lane_end - bit_pos)
            lane_fields[ln_idx].append((bit_pos, take, fld))
            bit_pos += take
            rem -= take

    width = min(1100, max(960, int(cfg.get("hspace", 1040))))
    pad_x = 36.0
    usable_w = width - pad_x * 2
    box_h = 74.0
    lane_step = 114.0
    top_y = 76.0 if head_txt else 38.0
    foot_h = 56.0 if foot_txt else 16.0
    height = int(top_y + lanes * lane_step + foot_h)

    esc = html.escape
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="Microsoft YaHei, PingFang SC, Noto Sans CJK SC, Segoe UI, sans-serif">',
        f'  <rect x="0" y="0" width="{width}" height="{height}" fill="#FFFFFF"/>',
    ]
    if head_txt:
        parts.append(f'  <text x="{width/2:.1f}" y="36" text-anchor="middle" font-size="18" font-weight="bold" fill="#1F3A5F">{esc(head_txt)}</text>')

    palette_cycle = ["2", "4", "5", "6", "3"]
    reserved_style = ("#F7F9FC", "#AAB8CC", "#64748B")

    ordered_lanes = list(reversed(lane_fields)) if msb_left else lane_fields
    for ln_idx, raw_items in enumerate(ordered_lanes):
        if not raw_items:
            continue
        items = list(reversed(raw_items)) if msb_left else raw_items
        y0 = top_y + ln_idx * lane_step
        lane_bits = sum(t for _, t, _ in items)
        raw_ws = []
        for _, bits, fld in items:
            name_s = str(fld.get("name", ""))
            min_need = max(56.0, text_display_width(name_s, 11.0) + 18.0)
            prop_w = usable_w * (bits / max(1, lane_bits))
            raw_ws.append(max(prop_w, min(min_need, usable_w * 0.28)))
        scale_k = usable_w / max(1.0, sum(raw_ws))
        norm_ws = [w * scale_k for w in raw_ws]

        cur_x = pad_x
        for idx, ((b_start, bits, fld), bw) in enumerate(zip(items, norm_ws)):
            t_key = str(fld.get("type", ""))
            if t_key == "1":
                fill_c, stroke_c, font_c = reserved_style
            elif t_key in PALETTE:
                fill_c, stroke_c, font_c = PALETTE[t_key]
            else:
                fill_c, stroke_c, font_c = PALETTE[palette_cycle[(ln_idx * 5 + idx) % len(palette_cycle)]]

            rect_w = max(24.0, bw - 5.0)
            cx = cur_x + rect_w / 2.0
            b_hi = b_start + bits - 1
            if bits == 1 or rect_w < 68.0:
                blbl = f"{b_start}" if bits == 1 else (f"{b_hi}..{b_start}" if msb_left else f"{b_start}..{b_hi}")
                parts.append(f'  <text x="{cx:.1f}" y="{y0 - 8:.1f}" text-anchor="middle" font-size="11" fill="#64748B">{blbl}</text>')
            else:
                left_b, right_b = (b_hi, b_start) if msb_left else (b_start, b_hi)
                parts.append(f'  <text x="{cur_x + 5:.1f}" y="{y0 - 8:.1f}" text-anchor="start" font-size="11" fill="#64748B">{left_b}</text>')
                parts.append(f'  <text x="{cur_x + rect_w - 5:.1f}" y="{y0 - 8:.1f}" text-anchor="end" font-size="11" fill="#64748B">{right_b}</text>')

            parts.append(f'  <rect x="{cur_x:.1f}" y="{y0:.1f}" width="{rect_w:.1f}" height="{box_h:.1f}" rx="8" fill="{fill_c}" stroke="{stroke_c}" stroke-width="1.5"/>')

            name_s = str(fld.get("name", ""))
            fs = 13.0
            while fs > 9.5 and text_display_width(name_s, fs) > rect_w - 10.0:
                fs -= 0.5
            attr_s = str(fld.get("attr", ""))
            ty_name = y0 + (32.0 if attr_s else 42.0)
            parts.append(f'  <text x="{cx:.1f}" y="{ty_name:.1f}" text-anchor="middle" font-size="{fs:.1f}" font-weight="bold" fill="{font_c}">{esc(name_s)}</text>')
            if attr_s:
                afs = 11.0
                while afs > 9.0 and text_display_width(attr_s, afs) > rect_w - 10.0:
                    afs -= 0.5
                parts.append(f'  <text x="{cx:.1f}" y="{y0 + 56.0:.1f}" text-anchor="middle" font-size="{afs:.1f}" fill="#4A5A72">{esc(attr_s)}</text>')
            cur_x += bw

    if foot_txt:
        fy = top_y + lanes * lane_step - 8.0
        parts.append(f'  <rect x="{pad_x:.1f}" y="{fy:.1f}" width="{usable_w:.1f}" height="38" rx="8" fill="#EDF3FA" stroke="#7A96BC" stroke-width="1.2"/>')
        parts.append(f'  <text x="{width/2:.1f}" y="{fy + 23.5:.1f}" text-anchor="middle" font-size="12" fill="#2F4B6E">{esc(foot_txt)}</text>')

    parts.append("</svg>")
    return "\n".join(parts)


def main() -> int:
    if len(sys.argv) != 3:
        print("Usage: python render_wavedrom_svg.py <input.json> <output.svg>")
        return 2
    in_path = Path(sys.argv[1])
    out_path = Path(sys.argv[2])
    if not in_path.is_file():
        print(f"[ERROR] Input file not found: {in_path}", file=sys.stderr)
        return 2
    spec = parse_js_obj(in_path.read_text(encoding="utf-8-sig"))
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
