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
import time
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
    ap.add_argument(
        "--timing",
        action="store_true",
        help="Cold-load each page in a fresh browser context and record load timings to ui_timing.json",
    )
    ap.add_argument("--idle-timeout", type=float, default=60.0, help="--timing: max seconds to wait for idle")
    args = ap.parse_args(argv)

    args.out.mkdir(parents=True, exist_ok=True)
    if args.timing:
        return _timing(args)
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
                page.goto(f"{args.base.rstrip('/')}/#{route}", wait_until="load", timeout=60_000)
                try:
                    # Live pages (AI Sessions polls 4x/s) never go network-idle: that is not a failure.
                    page.wait_for_load_state("networkidle", timeout=10_000)
                except Exception:  # noqa: BLE001
                    pass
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


def _timing(args: argparse.Namespace) -> int:
    """Per page: DOMContentLoaded, time until the view's spinner is gone (usable), network idle,
    and every request's duration and transfer size. Each page starts with an empty cache."""
    errors: list[str] = []
    pages: dict[str, dict] = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for route in args.pages:
            name = re.sub(r"[^A-Za-z0-9_-]+", "_", route).strip("_")
            ctx = browser.new_context(viewport={"width": args.width, "height": args.height})
            page = ctx.new_page()
            reqs: list[dict] = []
            page.on(
                "console",
                lambda m, route=route: (
                    errors.append(f"{route} console: {m.text}") if m.type == "error" else None
                ),
            )
            page.on("pageerror", lambda e, route=route: errors.append(f"{route} pageerror: {e}"))

            def _done(req, reqs=reqs) -> None:
                t = req.timing
                try:
                    size = req.sizes()["responseBodySize"]
                except Exception:  # noqa: BLE001
                    size = -1
                reqs.append(
                    {
                        "url": req.url.split("//", 1)[-1].split("/", 1)[-1],
                        "method": req.method,
                        "ms": round(t["responseEnd"]) if t.get("responseEnd", -1) >= 0 else None,
                        "ttfb_ms": round(t["responseStart"] - t["requestStart"])
                        if t.get("responseStart", -1) >= 0 and t.get("requestStart", -1) >= 0
                        else None,
                        "transfer_kb": round(size / 1024, 1) if size >= 0 else None,
                    }
                )

            # The SSE stream (/api/events) never finishes, so Playwright's "networkidle" never fires:
            # count in-flight requests ourselves, ignoring the stream.
            inflight: set = set()
            last_change = [time.perf_counter()]

            def _start(req, inflight=inflight, last_change=last_change) -> None:
                if not req.url.endswith("/api/events"):
                    inflight.add(req)
                    last_change[0] = time.perf_counter()

            def _end(req, inflight=inflight, last_change=last_change) -> None:
                if req in inflight:
                    inflight.discard(req)
                    last_change[0] = time.perf_counter()

            page.on("request", _start)
            page.on("requestfinished", _done)
            page.on("requestfinished", _end)
            page.on("requestfailed", _end)
            start = time.perf_counter()
            entry: dict = {}
            try:
                page.goto(f"{args.base.rstrip('/')}/#{route}", wait_until="domcontentloaded", timeout=120_000)
                entry["dom_ms"] = round((time.perf_counter() - start) * 1000)
                page.wait_for_function(
                    "() => { const a = document.getElementById('app');"
                    " return a && a.querySelector('.view-root')"
                    " && !a.querySelector('.page-loading, .cmp-spinner'); }",
                    timeout=120_000,
                    polling=20,
                )
                entry["usable_ms"] = round((time.perf_counter() - start) * 1000)
                deadline = time.perf_counter() + args.idle_timeout
                idle = False
                while time.perf_counter() < deadline:
                    page.wait_for_timeout(50)
                    if not inflight and time.perf_counter() - last_change[0] >= 0.5:
                        idle = True
                        break
                # None: still busy when --idle-timeout ran out.
                entry["networkidle_ms"] = round((last_change[0] - start) * 1000) if idle else None
                entry["inflight_at_end"] = len(inflight)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{route}: {exc}")
            page.wait_for_timeout(300)
            api = [r for r in reqs if r["url"].startswith("api/") and r["url"] != "api/events"]
            entry["api_requests"] = sorted(api, key=lambda r: -(r["ms"] or 0))
            entry["static_requests"] = [r for r in reqs if not r["url"].startswith("api/")]
            entry["api_transfer_kb"] = round(sum(r["transfer_kb"] or 0 for r in api), 1)
            entry["request_count"] = len(reqs)
            page.screenshot(path=str(args.out / f"ui_timing_{name}.png"))
            pages[route] = entry
            print(
                f"{route}: dom={entry.get('dom_ms')}ms usable={entry.get('usable_ms')}ms "
                f"idle={entry.get('networkidle_ms')}ms api={len(api)} req {entry['api_transfer_kb']}KB",
                flush=True,
            )
            for r in entry["api_requests"][:6]:
                print(f"    {r['ms']:>6} ms ttfb={r['ttfb_ms']} {r['transfer_kb']} KB  {r['url']}")
            ctx.close()
        browser.close()
    out = {"pages": pages, "errors": errors}
    (args.out / "ui_timing.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    for e in errors:
        print("ERROR", e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
