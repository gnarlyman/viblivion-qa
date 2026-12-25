# AI-518: "unsafe" and "all is well" without the reason

**AI Play / Hints** · fixed in `src/vibqa/play/care.py`, `src/vibqa/play/chores.py`

- **Resting in water:** `wait_hour` answered "unsafe" while she was swimming, and also with an enemy near. `onward_try_053` (113)
  had to guess which. It now says that nobody can rest in water.
- **A broken enchanted weapon:** the katana Northwind broke in a fight. `repair` with hammers does not list enchanted pieces below
  Armorer 50, and said "Everything you wear is at 90 percent or better" (`shara_after_069`, 106). It now names what stays broken and
  that a smith mends it.

Tests: `tests/test_play_bed.py`, `tests/test_play_chores.py`.
