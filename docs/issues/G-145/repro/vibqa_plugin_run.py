"""Run `python -m vibqa ...` with an extra plugin, without touching the game install or the QA repo.

If X64_DATA_MIRROR is set, the sandbox's Data junction points at that folder (a mirror of the game's Data made of
links, plus the test plugin) instead of the game's Data, and X64_PLUGIN is added to the sandbox Plugins.txt.
"""
import os
import sys
from pathlib import Path

import vibqa.runners.viblivion_runner as vr

_orig = vr.create_junction


def _create_junction(link, target):
    mirror = os.environ.get("X64_DATA_MIRROR")
    if mirror and Path(link).name == "Data":
        target = Path(mirror)
        plugin = os.environ.get("X64_PLUGIN")
        if plugin:
            plist = Path(link).parent / "Plugins.txt"
            with open(plist, "a", encoding="ascii") as f:
                f.write("\n" + plugin + "\n")
        print("x64audit: Data ->", target, "plugin", plugin, file=sys.stderr)
    return _orig(link, target)


vr.create_junction = _create_junction

from vibqa.cli import main  # noqa: E402

sys.exit(main())
