# A switch that wants an item counted as used, and the shut gate before her as open

**Class:** Harness / AI Play. Owner: `play/levers.py`.

**Seen:** 2026-12-29 20:03 to 20:40, `batch1_neutral_127` and `_128`, Xedilian (`0001033A`), quest "A Better Mousetrap", stage 30. Veyra carried the second Focus Crystal and passed the Judgment Nexus `00011EE3` it belongs in several times. She ran into the Metal Gate `00011E67` nine times and looked for "another, unused Nexus".

**Causes:**
1. At turn 10711 a walk used the Nexus before she had the crystal. The game does nothing then (`player.getitemcount SE03FocusCrystal > 0`). The harness noted the gate as open and the Nexus as `used`, and the planner believed it.
2. Getting stuck before that gate did not correct it. A gate was only found shut when it lies on the known way to the goal, and the way to the teleport pad ends off the paths.
3. The gate closes the path point on either side of it. Whoever stands between the two was "beyond" it for both sides, so no switch was in reach. Over all gates of the game with several points, 182 of 268 spots next to the bars had no side.

**Fix:**
- The lever map reads from the script what a switch wants. Three switches of the game do so, all in Xedilian. Without it nothing is noted, the row says `needs` and `carried`, and the walk says that the item has to be found first.
- A gate that she is stuck before and looks at is shut, whatever was known.
- Between the points of a gate, the place of the bars tells the side: 229 of 268 spots are right now, 81 before.

**Check:** `tests/test_play_levers.py`; the recorded stop of turn 16842 now gives "gate shut, Nexus in reach, crystal carried".

Fixed in #226. The recorded stop now gives: gate shut, Nexus in reach, crystal carried.

Seen live in `batch1_neutral_133` turn 1736: she carried the third Focus Crystal to its Judgment Nexus and used it ("I've placed the third and final Focus Crystal into its Judgment Nexus").
