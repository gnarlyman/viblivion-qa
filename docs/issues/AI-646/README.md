# AI-646: Secret castle walls were not known as doors

**AI Play / Navigation** · fixed in code and tests, not yet seen in the game · found on 2026-12-26 in `rt_shara_35`

In Anvil Castle, Shara ran against a wall that a "Movable Pillar" opens, and then waited 22 seconds in place.

**Cause:** the wall is an activator without a name. The script of the pillar moves it by its editor ID. `levers.py` knew only gates that are linked to their switch in the placed object. The path data leaves out the link where the wall stands, and `_join_gaps` put it back without knowing why it was missing.

**Fix, for every such wall:** `levers.load` finds objects that a named switch moves by editor ID and that stand between two parts of the paths. The way through is then known as shut until the switch has been used, so she goes to the switch first. There are seven: four in Anvil Castle, two in Castle Leyawiin and one in Castle Bravil. Two of them, one in Leyawiin and the one in Bravil, have no path points beside them.

**Open:** the 22 seconds of waiting after a walk that got stuck.

Tests: `tests/test_play_levers.py`.
