# AI-704: Minutes of walks in a pit that nothing leads out of

**AI Play / Navigation** · fixed in code and tests · found on 2026-12-26 in `rt_shara_47`, `rt_shara_49` and `rt_shara_51`

The pit of the Anguish Keep has a rim 72 units above a ring that is itself 84 above the floor. Nobody gets out. The harness noticed only after many failed walks from the same place ([AI-656](../AI-656/README.md)).

**Fix**, for every character: after two failed walks the harness searches every floor she can reach from where she stands. If the search ends, and there is no door and no path in the hole, the place counts as closed. The session then ends as stalled at once and goes on from a save before the fall.

It only does this indoors. In `rt_shara_45` she walked up a slope outdoors that is steeper than the map allows.

**Checked** with the recorded failed walks of 12 sessions: all 18 in this pit are recognised, and none indoors anywhere else.

**Open:** she can swim in a lava basin that is wider than the search looks (`rt_life_44`). Such a place is not recognised as closed.

Tests: `tests/test_play_edges.py`.
