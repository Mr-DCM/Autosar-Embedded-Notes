#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
doctor.py — Environment & self-contained packaging health check for svg-diagram-pro (v1.3.0).
Checks Python version, skill VERSION/hygiene, Route A/B/C/D toolchains, and headless browser.
Usage:
  python doctor.py [--json]
"""
from __future__ import annotations

import ast
import json
import os
import shutil
import sys
from pathlib import Path


def find_browser() -> str | None:
    env_b = os.environ.get("SVG_GALLERY_BROWSER")
    if env_b and Path(env_b).is_file():
        return env_b
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
    ]
    for c in candidates:
        if Path(c).is_file():
            return c
    for name in ("msedge", "google-chrome", "chromium", "chromium-browser", "chrome"):
        hit = shutil.which(name)
        if hit:
            return hit
    return None


def find_plantuml_jar() -> str | None:
    env_jar = os.environ.get("PLANTUML_JAR")
    if env_jar and Path(env_jar).is_file():
        return env_jar
    for base in (Path.home() / ".vscode" / "extensions", Path.home() / ".cursor" / "extensions"):
        if base.is_dir():
            for hit in sorted(base.glob("jebbs.plantuml-*/plantuml.jar"), reverse=True):
                if hit.is_file():
                    return hit.as_posix()
    return None


def main() -> int:
    as_json = "--json" in sys.argv[1:]
    skill_root = Path(__file__).resolve().parent.parent
    version_file = skill_root / "VERSION"
    version = version_file.read_text(encoding="utf-8").strip() if version_file.is_file() else "unknown"

    checks: list[dict] = []

    def add(name: str, status: str, detail: str) -> None:
        checks.append({"check": name, "status": status, "detail": detail})

    # 1. Python version
    py_ok = sys.version_info >= (3, 9)
    add("python", "OK" if py_ok else "FAIL", f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro} (requires >=3.9)")

    # 2. Skill hygiene (LF, no BOM, no encryption header, no __pycache__)
    hygiene_bad: list[str] = []
    files = sorted(p for p in skill_root.rglob("*") if p.is_file())
    for p in files:
        if "__pycache__" in p.parts:
            hygiene_bad.append(f"pycache:{p.relative_to(skill_root).as_posix()}")
            continue
        raw = p.read_bytes()
        rel = p.relative_to(skill_root).as_posix()
        if raw.startswith(b"%TSD-Header-"):
            hygiene_bad.append(f"encrypted:{rel}")
        if raw.startswith(b"\xef\xbb\xbf"):
            hygiene_bad.append(f"bom:{rel}")
        if b"\r\n" in raw:
            hygiene_bad.append(f"crlf:{rel}")
    add("packaging_hygiene", "OK" if not hygiene_bad else "FAIL", f"v{version}, {len(files)} files" + ("" if not hygiene_bad else f", issues={hygiene_bad}"))

    # 3. Core scripts AST validity (Route A & Route C)
    script_errors: list[str] = []
    for sp in sorted((skill_root / "scripts").glob("*.py")):
        try:
            ast.parse(sp.read_text(encoding="utf-8"), filename=sp.name)
        except Exception as exc:
            script_errors.append(f"{sp.name}: {exc}")
    add("scripts_syntax", "OK" if not script_errors else "FAIL", "all scripts valid" if not script_errors else "; ".join(script_errors))

    # 4. Route B: PlantUML toolchain (optional)
    java_bin = shutil.which("java")
    jar = find_plantuml_jar()
    puml_cli = shutil.which("plantuml")
    dot_bin = shutil.which("dot") or (r"C:\Program Files\Graphviz\bin\dot.exe" if Path(r"C:\Program Files\Graphviz\bin\dot.exe").is_file() else None)
    theme_ok = (skill_root / "resources" / "puml-theme-studio.iuml").is_file()
    if (java_bin and jar) or puml_cli:
        add("route_b_plantuml", "OK", f"engine={jar or puml_cli}, dot={dot_bin or 'missing'}, theme={'ok' if theme_ok else 'missing'}")
    else:
        add("route_b_plantuml", "WARN", "plantuml.jar/CLI or java not found (Route A & C unaffected)")

    # 5. Headless browser for PNG preview, 2x Retina export, and Route D hybrid PNG
    browser = find_browser()
    add("headless_browser", "OK" if browser else "WARN", browser or "Edge/Chrome/Chromium not found (static SVG QA still works)")

    # 6. Route D hybrid 3D overlay assets
    rd_script = (skill_root / "scripts" / "compose_hybrid_png.py").is_file()
    rd_doc = (skill_root / "references" / "hybrid-3d-overlay.md").is_file()
    add(
        "route_d_hybrid",
        "OK" if (rd_script and rd_doc and browser) else ("WARN" if (rd_script and rd_doc) else "FAIL"),
        f"composer={'ok' if rd_script else 'missing'}, doc={'ok' if rd_doc else 'missing'}, browser={'ok' if browser else 'missing'}",
    )

    hard_fail = any(c["status"] == "FAIL" for c in checks)
    payload = {
        "skill": "svg-diagram-pro",
        "version": version,
        "root": skill_root.as_posix(),
        "ready": not hard_fail,
        "checks": checks,
    }
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"svg-diagram-pro doctor (v{version}) — {skill_root.as_posix()}")
        for c in checks:
            print(f"  [{c['status']:4s}] {c['check']}: {c['detail']}")
        print("Status:", "READY" if not hard_fail else "NEEDS_FIX")
    return 1 if hard_fail else 0


if __name__ == "__main__":
    sys.exit(main())
