"""Carry the remembered history of careers over to a newer code of the checks.

    python tools/carry_history_cache.py <src of the old code> [--before <session>] <node>...

`checkpoints.clean_progress` remembers its results under a key that holds the code of the checks, so a change
there makes each career read all of its history again. Run this with the new code on the path, and only when
the change cannot alter a result: it copies the results of the old key to the new one. `--before`: it alters
those of this session and all later ones, and they are read again.
"""

import json
import os
import shutil
import subprocess
import sys
from itertools import groupby
from pathlib import Path

from vibqa.play import checkpoints as C

ROOT = Path(os.environ.get("VIBQA_SESSIONS_ROOT", "E:/ViblivionQA/ai_sessions"))


def keys(nid: str) -> tuple[Path, dict[str, str]]:
    """Where the results of this node's career are, and the key of each of its saves with this code."""
    groups = [(sid, list(rows)) for sid, rows in groupby(
        C._clean_chain(ROOT, nid), key=lambda saved: saved["session_id"])]
    found: dict[str, str] = {}
    C._prefix_keys(ROOT, groups, found)
    home = C._home(ROOT, nid) if hasattr(C, "_home") else ROOT / "_cache" / "clean_progress"
    return home, found


def main() -> None:
    if sys.argv[1] == "--keys":
        print(json.dumps({nid: [str(home), found] for nid in sys.argv[2:] for home, found in [keys(nid)]}))
        return
    old_src, *nodes = sys.argv[1:]
    before = nodes[1] if nodes[0] == "--before" else None
    nodes = nodes[2:] if before else nodes
    told = subprocess.run([sys.executable, __file__, "--keys", *nodes], check=True, capture_output=True,
                          text=True, env={**os.environ, "PYTHONPATH": old_src}).stdout
    for nid, (old_home, old) in json.loads(told).items():
        home, new = keys(nid)
        if before:
            first = next((n for n, saved in enumerate(old) if saved.startswith(f"{before}_t")), None)
            if first is None:
                sys.exit(f"{before} is no session of {nid}")
            old = dict(list(old.items())[:first])
        home.mkdir(parents=True, exist_ok=True)
        done = []
        for saved, key in list(old.items())[-C.REMEMBERED:]:  # in their order: the newest are kept
            source, target = Path(old_home) / f"{key}.pkl", home / f"{new[saved]}.pkl"
            if source.is_file() and not target.is_file():
                shutil.copyfile(source, target)
                done.append(saved)
        print(f"{nid}: {len(done)} carried over, the last one is {done[-1] if done else None}")


if __name__ == "__main__":
    main()
