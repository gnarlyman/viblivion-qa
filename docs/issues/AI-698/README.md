# AI-698: The floor of the Oblivion towers was missing from the map

**AI Play / Navigation** · fixed in code and tests · found on 2026-12-26 in `rt_shara_47`

In a fight Shara fell off a walkway of the Anguish Keep, first onto a ledge, then into the pit at the bottom. Eight walks from there got stuck, and the session ended as stalled.

**Cause:** the map of solid things had no floor around the pit. A part of a mesh that moves is left out, and that was decided by whether it has a controller. The rings of floor in these towers do have one: they turn round the shaft by an eighth of a circle in two minutes. The walls have one that does nothing at all.

**Fix**, for every character: what counts is how fast the part moves. Below 0.02 radians or units a second it stands still. That brings back 13 meshes, among them the two rings of floor (112 pieces each) and the inner walls (99), and changes nothing else.

From both places where she was stuck the search now finds the way to the lower doors.

Test: `tests/test_play_meshes.py`.
