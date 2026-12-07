"""Screenshot WebUI pages in headless Chromium (Playwright) and report browser errors.

Setup (once): `uv sync` (Playwright is a dev dependency), then
`.\\.venv\\Scripts\\python.exe -m playwright install chromium`.

Usage:
    .\\.venv\\Scripts\\python.exe tools\\ui_check.py --base http://127.0.0.1:8765 --out <dir> \\
        live perf "perf?scenario=s_menus_tour" [--select .live-fps] [--width 1500 --height 1100]

Each page argument is the part after '#'. Writes <out>/ui_<page>.png and <out>/ui_report.json
(page title, matched elements' text, console errors). Exits 1 if the browser logged an error.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pages", nargs="+", help="WebUI routes, e.g. live perf 'perf?scenario=s_x'")
    ap.add_argument("--base", default="http://127.0.0.1:8765")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--select", action="append", default=[], help="CSS selector whose text to report")
    ap.add_argument("--wait-ms", type=int, default=3000, help="Settle time after load (live data, SSE)")
    ap.add_argument("--width", type=int, default=1500)
    ap.add_argument("--height", type=int, default=1100)
    ap.add_argument("--full-page", action="store_true")
    args = ap.parse_args(argv)

    args.out.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    report: dict[str, dict] = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": args.width, "height": args.height})
        page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        for route in args.pages:
            name = re.sub(r"[^A-Za-z0-9_-]+", "_", route).strip("_")
            try:
                page.goto(f"{args.base.rstrip('/')}/#{route}", wait_until="networkidle", timeout=60_000)
            except Exception as exc:  # noqa: BLE001 - report and continue with the next page
                errors.append(f"goto {route}: {exc}")
            page.wait_for_timeout(args.wait_ms)
            info = {
                "title": page.locator(".page-title").first.inner_text()
                if page.locator(".page-title").count()
                else "",
                "selected": {sel: page.locator(sel).all_inner_texts() for sel in args.select},
            }
            shot = args.out / f"ui_{name}.png"
            page.screenshot(path=str(shot), full_page=args.full_page)
            info["screenshot"] = str(shot)
            report[route] = info
        browser.close()
    (args.out / "ui_report.json").write_text(
        json.dumps({"pages": report, "errors": errors}, indent=2), encoding="utf-8"
    )
    for route, info in report.items():
        sel = info["selected"] or ""
        print(f"{route}: title={info['title']!r} {sel} -> {info['screenshot']}")
    for e in errors:
        print("ERROR", e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
