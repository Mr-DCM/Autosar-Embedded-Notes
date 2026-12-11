#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_puml_svg.py — Universal offline PlantUML -> 7-color studio SVG renderer (svg-diagram-pro).
Auto-discovers plantuml.jar (or plantuml CLI) and auto-injects resources/puml-theme-studio.iuml
unless --no-theme is passed or the source already declares a theme.

Usage:
  python render_puml_svg.py <input.puml> <output.svg> [--no-theme] [--jar <plantuml.jar>]
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def find_plantuml_jar(explicit: str | None) -> Path | None:
    if explicit:
        p = Path(explicit)
        return p if p.is_file() else None
    env_jar = os.environ.get("PLANTUML_JAR")
    if env_jar and Path(env_jar).is_file():
        return Path(env_jar)
    home = Path.home()
    candidates = [
        home / ".vscode" / "extensions",
        home / ".vscode-insiders" / "extensions",
        home / ".cursor" / "extensions",
        Path("/usr/share/plantuml"),
        Path("/opt/homebrew/Cellar/plantuml"),
    ]
    for base in candidates:
        if base.is_dir():
            hits = sorted(base.rglob("plantuml*.jar"), reverse=True)
            for h in hits:
                if h.is_file() and "sources" not in h.name.lower():
                    return h
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description="Render PlantUML to 7-color studio SVG offline.")
    ap.add_argument("input_puml", help="Source .puml file")
    ap.add_argument("output_svg", help="Destination .svg file")
    ap.add_argument("--no-theme", action="store_true", help="Do not auto-inject puml-theme-studio.iuml")
    ap.add_argument("--jar", default=None, help="Explicit path to plantuml.jar")
    args = ap.parse_args()

    src = Path(args.input_puml).resolve()
    dst = Path(args.output_svg).resolve()
    if not src.is_file():
        print(f"[ERROR] Input file not found: {src}", file=sys.stderr)
        return 2

    jar = find_plantuml_jar(args.jar)
    cli_bin = None if jar else shutil.which("plantuml")
    if not jar and not cli_bin:
        print(
            "[ERROR] Neither plantuml.jar nor `plantuml` CLI found. Set PLANTUML_JAR or pass --jar <path>.",
            file=sys.stderr,
        )
        return 2

    theme = (Path(__file__).resolve().parent.parent / "resources" / "puml-theme-studio.iuml").resolve()
    raw = src.read_text(encoding="utf-8-sig", errors="replace")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        work_puml = tmp_dir / f"{dst.stem}.puml"
        already_themed = ("puml-theme-" in raw) or ("!theme " in raw)
        if (not args.no_theme) and theme.is_file() and (not already_themed):
            lines = raw.splitlines(keepends=True)
            out_lines = []
            injected = False
            for ln in lines:
                out_lines.append(ln)
                if (not injected) and ln.strip().lower().startswith("@startuml"):
                    out_lines.append(f"!include {theme.as_posix()}\n")
                    injected = True
            if not injected:
                out_lines.insert(0, f"!include {theme.as_posix()}\n")
            work_puml.write_text("".join(out_lines), encoding="utf-8")
        else:
            work_puml.write_text(raw, encoding="utf-8")

        dst.parent.mkdir(parents=True, exist_ok=True)
        if jar:
            cmd = [
                "java",
                "-Djava.awt.headless=true",
                f"-Dplantuml.include.path={src.parent.as_posix()}",
                "-jar",
                str(jar),
                "-tsvg",
                "-charset",
                "UTF-8",
                "-o",
                str(tmp_dir),
                str(work_puml),
            ]
            runner = jar.name
        else:
            cmd = [
                cli_bin,
                "-tsvg",
                "-charset",
                "UTF-8",
                "-o",
                str(tmp_dir),
                str(work_puml),
            ]
            runner = "plantuml"

        try:
            res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        except FileNotFoundError:
            print("[ERROR] `java` executable not found on PATH.", file=sys.stderr)
            return 2

        rendered = tmp_dir / f"{dst.stem}.svg"
        if not rendered.is_file():
            # Handle @startuml custom_name where PlantUML names output after custom_name
            svgs = sorted(tmp_dir.glob("*.svg"))
            rendered = svgs[0] if svgs else rendered
        if res.returncode != 0 or not rendered.is_file():
            print(f"[ERROR] PlantUML failed (code={res.returncode}): {res.stderr.strip()}", file=sys.stderr)
            return 1
        shutil.copyfile(rendered, dst)

    print(f"[SVG] {dst.as_posix()} ({dst.stat().st_size} B) via {runner}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
