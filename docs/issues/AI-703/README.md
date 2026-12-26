# AI-703: Steps in a fight led over an edge

**AI Play / Navigation** · fixed in code and tests · found on 2026-12-26 in `rt_shara_49`, `rt_shara_51` and `rt_life_44`

In four sessions in a row Shara fell off the walkway of the Anguish Keep, 800 to 1,000 units, and then into the pit at the bottom. In `rt_shara_49` it walked backwards for 25 steps while it aimed a staff. In `rt_life_44` Mazgra went after a mage and walked off the walkway of the Forbidden Grotto into the lava.

**Cause:** only the duel had a guard against falls, and it guessed the edges from the paths. A staff, a retreat or a step aside had none. `rt_shara_51` fell because of the route search: it planned a drop of 470 units onto the rail around the pit.

**Fix**, for every character and every kind of step (`play/edges.py`):

- The shapes of the place tell where the floor ends. No key is pressed that leads over an edge. Keys along the edge stay pressed.
- In a fight an edge is any drop higher than a jump (90 units). On a walk it is only a drop that hurts (500), because the way may lead down a ledge.
- Jumps and the steps on a looked-up way are left alone.
- Where a path runs there is ground, even if its shape is not on the map.
- The map around her is made beside the game. A step waits 0.05 seconds for it at most.
- Every key that was dropped is written to `edges.jsonl` in the session.

In the route search (`play/solid.py`):

- No jump leads through something that is too high in between, such as a rail.
- No planned drop ends on a narrow ledge beside a deeper hole.

**Checked** with 74,000 recorded steps from 12 sessions: it stepped in 102 times and caught 19 real falls. Seven times it held up a walk that had ended without a fall. It costs 3 to 5 ms a step.

**Seen in the game:** in `rt_life_45` the edge stopped a key 53 times on the walkway where `rt_life_44` had fallen. Mazgra got across and won the fight.

Tests: `tests/test_play_edges.py`.
