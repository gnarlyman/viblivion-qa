"""Rebuild the opaque-HUD template used by the strict HUD pixel gate (H-77).

Reads the Retail shots of the latest successful Retail run of every scenario and writes
src/vibqa/compare/data/hud_template_<W>x<H>.png (RGB = Retail HUD color, alpha = gated pixel).
A pixel is kept when one color (within --tol) appears in at least --min-frac of all shots, then
the mask is eroded by --erode pixels to drop the translucent widget edges.

Usage:
    .\\.venv\\Scripts\\python.exe tools\\build_hud_template.py [--config vibqa.toml] \\
        [--width 640 --height 480] [--min-frac 0.5] [--tol 2] [--erode 1] [--out <png>]

Rebuild it when the scenario set changes a lot or the capture resolution changes, and check
the printed per-region pixel counts and a few gate results before committing.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from vibqa.compare.exemptions import default_hud_regions
from vibqa.compare.hud_template import build_hud_template, hud_rect_mask, hud_template_path
from vibqa.config import load_config


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=None)
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--height", type=int, default=480)
    ap.add_argument("--min-frac", type=float, default=0.5)
    ap.add_argument("--tol", type=int, default=2)
    ap.add_argument("--erode", type=int, default=1)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)

    cfg = load_config(args.config)
    con = sqlite3.connect(cfg.db_path)
    run_ids = [
        int(r[0])
        for r in con.execute(
            "SELECT MAX(id) FROM runs WHERE engine_kind='retail' AND status='ok' GROUP BY scenario_name"
        )
    ]
    images: list[np.ndarray] = []
    for rid in run_ids:
        for (rel,) in con.execute(
            "SELECT rel_path FROM artifacts WHERE run_id=? AND kind='shot_png'", (rid,)
        ):
            p = cfg.artifacts_root / rel
            try:
                with Image.open(p) as im:
                    if im.size != (args.width, args.height):
                        continue
                    images.append(np.asarray(im.convert("RGB"), dtype=np.uint8))
            except OSError:
                continue
    if not images:
        print(f"no {args.width}x{args.height} Retail shots found", file=sys.stderr)
        return 1

    regions = default_hud_regions(args.width, args.height)
    tmpl = build_hud_template(images, regions, match_tol=args.tol, min_frac=args.min_frac, erode=args.erode)
    out = args.out or hud_template_path(args.width, args.height)
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(tmpl.to_rgba(), mode="RGBA").save(out, format="PNG", optimize=True)
    print(f"{len(run_ids)} Retail runs, {len(images)} shots -> {out}")
    for r in regions:
        n = int(np.count_nonzero(hud_rect_mask(args.width, args.height, [r]) & tmpl.mask))
        print(f"  {r['id']:<20} {n:5d} px")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
