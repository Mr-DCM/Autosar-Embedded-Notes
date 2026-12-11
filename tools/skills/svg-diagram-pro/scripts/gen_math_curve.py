#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gen_math_curve.py — Exact SVG <path> generator for engineering math curves (svg-diagram-pro v1.3.0).
Zero external dependencies (Python stdlib `math` only). Eliminates hand-approximated phase/slope errors
for FOC 3-phase / 90°-quadrature sine waves, RC charge/discharge exponentials, and 1st-order Bode plots.

Presets:
  3phase        3 symmetrical 120°-shifted sine waves (U/V/W, orange/blue/green)
  quadrature    2 strict 90°-orthogonal waves: cos(x) & sin(x) (α/β, blue/green)
  rc_charge     1 - exp(-t/tau) step response (x in [0, 5], y in [0, 1])
  rc_discharge  exp(-t/tau) decay curve (x in [0, 5], y in [0, 1])
  bode_1st      1st-order low-pass gain in dB: -10*log10(1 + (10^x)^2) (x=log10(f/fc) in [-2, 2], y in [-40, 5])

Custom expression:
  python gen_math_curve.py --expr "sin(2*pi*x)" --box 80,140,360,160 --domain 0,1 --range -1.2,1.2

Usage:
  python gen_math_curve.py --preset quadrature --box 80,140,360,160 [--samples 120] [--stroke-width 2.2]
"""
from __future__ import annotations

import argparse
import math
import sys

SAFE_MATH = {
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "exp": math.exp,
    "log": math.log,
    "log10": math.log10,
    "sqrt": math.sqrt,
    "abs": abs,
    "pow": pow,
    "pi": math.pi,
    "e": math.e,
}


def parse_floats(spec: str, expected: int, name: str) -> list[float]:
    parts = [p.strip() for p in spec.split(",") if p.strip()]
    if len(parts) != expected:
        raise ValueError(f"--{name} expects {expected} comma-separated numbers, got: {spec}")
    return [float(p) for p in parts]


def sample_path_d(
    fn,
    x0: float,
    y0: float,
    w: float,
    h: float,
    xmin: float,
    xmax: float,
    ymin: float,
    ymax: float,
    samples: int,
) -> str:
    pts: list[str] = []
    dx = (xmax - xmin) / max(1, samples - 1)
    yr = (ymax - ymin) if abs(ymax - ymin) > 1e-12 else 1.0
    for i in range(samples):
        xv = xmin + i * dx
        yv = float(fn(xv))
        sx = x0 + (xv - xmin) / (xmax - xmin) * w
        sy = y0 + h - (yv - ymin) / yr * h
        cmd = "M" if i == 0 else "L"
        pts.append(f"{cmd} {sx:.2f} {sy:.2f}")
    return " ".join(pts)


def normalize_negative_value_args(argv: list[str]) -> list[str]:
    """Allow `--range -1,1` or `--domain -2,2` without argparse mistaking negative numbers for flags."""
    out: list[str] = []
    i = 0
    while i < len(argv):
        tok = argv[i]
        if tok in ("--domain", "--range", "--box") and i + 1 < len(argv) and argv[i + 1].startswith("-"):
            out.append(f"{tok}={argv[i + 1]}")
            i += 2
        else:
            out.append(tok)
            i += 1
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate mathematically exact SVG <path> curves for engineering diagrams.")
    ap.add_argument("--preset", choices=["3phase", "quadrature", "rc_charge", "rc_discharge", "bode_1st"], help="Built-in curve preset")
    ap.add_argument("--expr", help="Custom Python math expression of `x` (e.g. 'sin(2*pi*x)')")
    ap.add_argument("--box", default="80,140,360,160", help="SVG plot box 'x0,y0,width,height' (default 80,140,360,160)")
    ap.add_argument("--domain", help="X domain 'xmin,xmax' (optional override for presets)")
    ap.add_argument("--range", dest="yrange", help="Y range 'ymin,ymax' (optional override for presets)")
    ap.add_argument("--samples", type=int, default=120, help="Number of sample points (default 120)")
    ap.add_argument("--stroke", default="#2F4B6E", help="Stroke color for --expr mode (default #2F4B6E)")
    ap.add_argument("--stroke-width", type=float, default=2.2, help="Stroke width (default 2.2)")
    args = ap.parse_args(normalize_negative_value_args(sys.argv[1:]))

    if not args.preset and not args.expr:
        ap.error("Provide either --preset or --expr")

    try:
        x0, y0, w, h = parse_floats(args.box, 4, "box")
        if w <= 0 or h <= 0:
            raise ValueError("box width and height must be positive")
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2

    curves: list[tuple[str, str, object]] = []
    if args.preset == "3phase":
        xmin, xmax = (0.0, 2.0 * math.pi)
        ymin, ymax = (-1.15, 1.15)
        curves = [
            ("U-phase (0 deg)", "#E07B39", lambda x: math.sin(x)),
            ("V-phase (-120 deg)", "#2F4B6E", lambda x: math.sin(x - 2.0 * math.pi / 3.0)),
            ("W-phase (-240 deg)", "#5B9A4D", lambda x: math.sin(x - 4.0 * math.pi / 3.0)),
        ]
    elif args.preset == "quadrature":
        xmin, xmax = (0.0, 2.0 * math.pi)
        ymin, ymax = (-1.15, 1.15)
        curves = [
            ("alpha = cos(wt) (0 deg)", "#2F4B6E", lambda x: math.cos(x)),
            ("beta = sin(wt) (90 deg lag)", "#5B9A4D", lambda x: math.sin(x)),
        ]
    elif args.preset == "rc_charge":
        xmin, xmax = (0.0, 5.0)
        ymin, ymax = (0.0, 1.05)
        curves = [("RC charge 1 - exp(-t/tau)", "#2F4B6E", lambda x: 1.0 - math.exp(-x))]
    elif args.preset == "rc_discharge":
        xmin, xmax = (0.0, 5.0)
        ymin, ymax = (0.0, 1.05)
        curves = [("RC discharge exp(-t/tau)", "#E07B39", lambda x: math.exp(-x))]
    elif args.preset == "bode_1st":
        xmin, xmax = (-2.0, 2.0)
        ymin, ymax = (-42.0, 4.0)
        curves = [("1st-order LPF gain (dB)", "#2F4B6E", lambda x: -10.0 * math.log10(1.0 + (10.0 ** x) ** 2))]
    else:
        xmin, xmax = (0.0, 1.0)
        ymin, ymax = (-1.2, 1.2)
        code = compile(args.expr, "<expr>", "eval")
        curves = [(args.expr, args.stroke, lambda x, _c=code: eval(_c, {"__builtins__": {}}, {**SAFE_MATH, "x": x}))]

    if args.domain:
        xmin, xmax = parse_floats(args.domain, 2, "domain")
    if args.yrange:
        ymin, ymax = parse_floats(args.yrange, 2, "range")

    for label, color, fn in curves:
        d = sample_path_d(fn, x0, y0, w, h, xmin, xmax, ymin, ymax, max(16, args.samples))
        print(f"<!-- {label} -->")
        print(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{args.stroke_width:g}" stroke-linecap="round" stroke-linejoin="round"/>')
    return 0


if __name__ == "__main__":
    sys.exit(main())
