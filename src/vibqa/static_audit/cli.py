"""CLI for viblivion-qa static-to-runtime vulnerability audit tooling."""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from vibqa.static_audit.ledger import (
    DEFAULT_AUDIT_ROOT,
    DEFAULT_AUDIT_TREE,
    build_audit_units,
    load_jsonl,
    render_coverage_map,
    sync_open_prs,
)
from vibqa.static_audit.stage0 import generate_unit_packet


def _git_head(tree: Path) -> str:
    res = subprocess.run(
        ["git", "-C", str(tree), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    )
    return res.stdout.strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="viblivion static-to-runtime audit tools")
    parser.add_argument("--audit-root", type=Path, default=DEFAULT_AUDIT_ROOT)
    parser.add_argument("--audit-tree", type=Path, default=DEFAULT_AUDIT_TREE)
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("sync-prs", help="Fetch open upstream & fork PRs into open_prs.json")
    sub.add_parser("init-units", help="Partition audit_tree/src into audit_units.jsonl")
    sub.add_parser("render-coverage", help="Render COVERAGE_MAP.md from audit_units.jsonl")

    p_idx = sub.add_parser("index-unit", help="Run Stage-0 indexers for one Audit Unit")
    p_idx.add_argument("unit_id")
    p_idx.add_argument("--blind", action="store_true", help="Omit PR overlap hints for blind calibration")
    p_idx.add_argument("--out", type=Path, required=True, help="Output directory for run artifacts")

    args = parser.parse_args(argv)
    audit_root: Path = args.audit_root
    audit_tree: Path = args.audit_tree
    open_prs_path = audit_root / "open_prs.json"
    units_path = audit_root / "audit_units.jsonl"
    coverage_path = audit_root / "COVERAGE_MAP.md"
    rules_path = audit_root / "playbook_rules.json"

    if args.cmd == "sync-prs":
        data = sync_open_prs(open_prs_path)
        print(
            f"Synced {len(data['upstream'])} upstream PRs, {len(data['fork'])} fork PRs, "
            f"{len(data['file_to_prs'])} mapped files -> {open_prs_path}"
        )
        return 0

    if args.cmd == "init-units":
        open_prs = json.loads(open_prs_path.read_text(encoding="utf-8")) if open_prs_path.exists() else {}
        sha = _git_head(audit_tree)
        units = build_audit_units(audit_tree, open_prs, sha, units_path)
        total_files = sum(int(u["file_count"]) for u in units)
        active = sum(1 for u in units if u["tier"] != "SKIP")
        print(f"Wrote {len(units)} units ({active} active), {total_files} files @ {sha[:7]} -> {units_path}")
        return 0

    if args.cmd == "render-coverage":
        render_coverage_map(units_path, coverage_path)
        print(f"Rendered coverage map -> {coverage_path}")
        return 0

    if args.cmd == "index-unit":
        units = load_jsonl(units_path)
        unit = next((u for u in units if u["unit_id"] == args.unit_id), None)
        if unit is None:
            raise SystemExit(f"Audit unit not found: {args.unit_id}")
        open_prs = json.loads(open_prs_path.read_text(encoding="utf-8")) if open_prs_path.exists() else {}
        bundle = generate_unit_packet(
            audit_tree,
            unit,
            open_prs,
            rules_path,
            args.out,
            blind=bool(args.blind),
        )
        print(
            f"Indexed {args.unit_id}: src={bundle['source_bytes'] / 1024:.1f} KB, "
            f"teardown={bundle['teardown_bytes'] / 1024:.1f} KB, "
            f"total={bundle['total_bytes'] / 1024:.1f} KB (~{bundle['estimated_tokens']:,} tokens), "
            f"anchors={len(bundle['raw_ptr_anchors'])}, heuristics={len(bundle['heuristics'])}"
        )
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
