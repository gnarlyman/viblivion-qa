# AI-685: The paths of a plane are in pieces, and the route jumped between them

**AI Play / Navigation** · fixed, seen working in `rt_life_34` and `rt_life_41` · found on 2026-12-26

In a plane of Oblivion the game's paths are many separate pieces: islands, ledges, both sides of a gate. The route search joined pieces that came close to each other, also where a wall or a drop lies between. Mazgra was sent into walls and over edges.

**Fix**, for every character and plane: `play/crossings.py` looks at each place where two pieces come close, on the map of solid things, and keeps only those she can walk, jump or drop. It does so once per game installation (about four and a half minutes) and keeps the result.

**Checked:** the chain of doors to the Great Sigil Stone is right from every part of the plane, and `rt_life_41` walked it.

Tests: `tests/test_play_crossings.py`, `tests/test_play_gates.py`.
