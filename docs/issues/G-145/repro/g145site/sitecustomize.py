"""G-145 staging hook (scratch only, never in the harness).

When G145_EXTRA_SAVE is set, every time the harness stages a sandbox's weye.ess it also copies that save
into the same Saves folder (under its own file name). Loaded through PYTHONPATH, so it also applies to
vibqa child processes (sweep pools). Data and Plugins.txt are untouched: the plugin is absent, which is
the case under test.
"""
import os
import shutil
from pathlib import Path

_extra = os.environ.get("G145_EXTRA_SAVE")
if _extra:
    _orig_copy2 = shutil.copy2

    def _copy2(src, dst, *args, **kwargs):
        result = _orig_copy2(src, dst, *args, **kwargs)
        try:
            d = Path(dst)
            if d.name.lower() == "weye.ess":
                extra_dst = d.parent / Path(_extra).name
                _orig_copy2(_extra, extra_dst)
                # Older than weye.ess, so the menu's Continue still loads weye.ess.
                old = d.stat().st_mtime - 86400
                os.utime(extra_dst, (old, old))
        except Exception as exc:  # noqa: BLE001
            print("g145site: copy failed:", exc)
        return result

    shutil.copy2 = _copy2
