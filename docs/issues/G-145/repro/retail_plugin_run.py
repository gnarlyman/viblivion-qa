"""Run `python -m vibqa ...` (capture-retail or run-viblivion) with x64ArrowTarget.esp loaded.

Same trick as vibqa_plugin_run.py, for both engines: if X64_DATA_MIRROR is set, the sandbox's Data junction
points at that folder (a mirror of the game's Data made of links and copies, plus the test plugin) instead of
the game's Data, and X64_PLUGIN is appended to the sandbox Plugins.txt. The game install, My Games and the QA
repo are untouched.
"""
import os
import sys
from pathlib import Path

import vibqa.runners.retail_oracle as ro
import vibqa.runners.viblivion_runner as vr


def _wrap(orig):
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
        return orig(link, target)

    return _create_junction


ro.create_junction = _wrap(ro.create_junction)
vr.create_junction = _wrap(vr.create_junction)

from vibqa.cli import main  # noqa: E402

sys.exit(main())
