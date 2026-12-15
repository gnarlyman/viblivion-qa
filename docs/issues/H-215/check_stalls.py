"""Replay only the new repeated-speech check. Never writes to session storage."""

import json
import sys
from pathlib import Path

from vibqa.play.progress import Progress


def check(folder: Path) -> tuple[int | None, int | None]:
    progress = Progress()
    first = None
    with (folder / "turns.jsonl").open("rb") as stream:
        for row in map(json.loads, stream):
            if row["actor"] != "model" or not row.get("model_obs_after"):
                continue
            progress.observe(row)
            if "sidestep" in (progress.alert or ""):
                if first is None:
                    first = row["model_turn"]
                if progress.stalled:
                    return first, row["model_turn"]
    return first, None


if __name__ == "__main__":
    root = Path(sys.argv[1])
    expected = {"NG_crumb_02": (35, 47), "NG_crumb_03": (28, 40)}
    for name in ("NG_full_03", "NG_open_01", "NG_open_02", "NG_open_03", "NG_open_04",
                 "NG_crumb_01", "NG_crumb_02", "NG_crumb_03", "NG_crumb_control01"):
        result = check(root / name)
        print(name, result)
        if result != expected.get(name, (None, None)):
            raise SystemExit(f"unexpected alert or stall for {name}")
