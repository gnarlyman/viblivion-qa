# AI-154 · Following a moving person under the turn gate

_Formerly H-348._

**Harness / QA Runner · fixed locally.** The unassisted escort in `L5_terra_58` took 44 decisions to reach the farm journal update. A stationary lookup cannot advance an escort. A walk to the actor's old position can leave the driver crowding or losing them.

The driver can name a live actor to `follow`. The walker updates the route and keeps the chosen stance, pauses near the leader and reports how far each moved. A stop, an unconfirmed actor, danger, a menu or the time bound returns control. No conversation, door activation, change of stance or combat is implicit. Regression controls in `tests/test_play_v3.py` cover the explicit action, holding distance and stops for lost or unsafe targets.

Both pilots began at `L5_terra_55_t01144` (`90699b21ba26`) on build 135. `L5_terra_64` reached the [farm update](farm.png) in 16 decisions, including 13 follows. Summed driver time through the preceding actions fell from 194 s to 72 s. This measures one pair of arrivals, not overall elapsed time or survival. The new pilot died later in the encounter.

In `L5_terra_63` [on the street](street.png), decision 16 covered 1,079 units in 712 simulation frames while the leader covered 1,269. The gap ended at 333. The leader disappeared at the chapel door at decision 17 and was reacquired inside at 21. The pilot remained standing, so this does not demonstrate Sneak practice.
