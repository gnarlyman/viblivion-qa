"""Check the incremental effect of EDGE_GUARD on recorded movements, without running the game."""

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from vibqa.config import load_config
from vibqa.play import duel, navgrid
from vibqa.play.session import sessions_root

MOVE = {"forward", "back", "left", "right"}


def movement(path: Path, grid_index, unrestricted: bool, cutoff: int | None):
    with (path / "duel_trace.jsonl").open("rb") as stream:
        trace = {r["seq"]: r for r in map(json.loads, stream) if "seq" in r}
    with (path / "turns.jsonl").open("rb") as stream:
        for line in stream:
            if b"duel_" not in line[:320] or b"key_down" not in line[:1800]:
                continue
            step = json.loads(line)
            seq = step.get("seq")
            if seq not in trace or (cutoff is not None and seq > cutoff):
                continue
            obs = step["before"]
            cell = duel.P.parse_hex_id(obs["cell_id"])
            if not unrestricted and cell not in duel.EDGE_CELLS:
                continue
            sent = {k for k in MOVE if f"key_down 0x{duel.P.KEY_DIK[k]:02X}" in step["compiled"]}
            if not sent - {"forward"}:
                continue
            grid = grid_index.for_cell(cell)
            p, yaw = obs["pos"], duel.P.yaw_deg_of(obs)
            # Project the same existing guards on every group, including the earlier runs.
            earlier = (
                (duel._ledges(grid, p, yaw) - {"forward"})
                | duel._shaft_keys(obs, p, yaw)
                | duel._rim_keys(obs, p, yaw)
            )
            keys = sent - earlier
            if not keys:
                continue
            denied = keys & duel._edge_keys(grid, p, yaw)
            r = trace[seq]
            second = any(
                e.get("hostile")
                and not e.get("dead")
                and e.get("pos")
                and not e["ref"].endswith(r["opp"])
                and math.dist(p, e["pos"]) <= 300
                for e in obs.get("nearby", [])
            )
            # The combined check is a geometric comparison, not a simulated key press.
            combined = None
            if len(keys) == 2 and grid is not None:
                dx = int("right" in keys) - int("left" in keys)
                dy = int("forward" in keys) - int("back" in keys)
                heading = yaw + math.degrees(math.atan2(dx, dy))
                combined = "back" in duel._edge_keys(grid, p, heading + 180)
            yield seq, cell, r["k"], keys, denied, second and r["d"] <= 300, combined


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--unrestricted", action="store_true", help="Also evaluate cells outside EDGE_CELLS")
    parser.add_argument(
        "--initial", action="store_true", help="Use the original c81 and c82 movement cutoffs"
    )
    args = parser.parse_args()
    cfg = load_config()
    root = sessions_root(cfg)
    grids = navgrid.load(cfg.game_dir / "Data/Oblivion.esm", root / "_cache")
    stats = Counter()
    by_cell = Counter()
    by_kind = Counter()
    cutoffs = {81: 8827, 82: 8899} if args.initial else {}
    for n in range(58, 83):
        hits = defaultdict(list)
        path = root / f"sig_c{n}"
        for seq, cell, kind, keys, denied, multi, combined in movement(
            path, grids, args.unrestricted, cutoffs.get(n)
        ):
            stats["sample"] += 1
            stats["close_pair"] += multi
            if combined is not None:
                stats["diagonal"] += 1
                stats["combined_pass_key_refused"] += bool(denied) and not combined
                stats["combined_fail_keys_pass"] += not denied and combined
            if not denied:
                continue
            hits[f"{cell:05X}"].append(seq)
            by_cell[f"{cell:05X}"] += 1
            by_kind[kind] += 1
            stats["refused"] += 1
            stats["all_movement_removed"] += denied == keys
            stats["close_pair_refused"] += multi
            stats["close_pair_all_removed"] += multi and denied == keys
        if hits:
            print(n, dict(hits))
    print("cells", by_cell)
    print("kinds", by_kind)
    print("totals", dict(stats))


if __name__ == "__main__":
    main()
