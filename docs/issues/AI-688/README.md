# AI-688: Things that were missing from the map of solid objects

**AI Play / Navigation** · fixed, seen working in `rt_life_41` · found on 2026-12-26 in `rt_life_36`

Mazgra was stuck beside a stair that the map did not show, slid along it, turned back and fell off the edge. Three things were missing:

- **Models with moving parts.** The reader knew the solid parts of a model, but not the blocks for its movement, which come before them in the file. 683 of the models placed in the game could not be read, such as the War Gate and the stairs of the World Breaker. Now all but five are. Parts that move are left out.
- **Doors that lead to another place.** They are solid now. Doors that swing open are not.
- **The treads of a stair.** The front of each step took away the floor of the tread behind it.

**Checked** on 700 path links of Tamriel and 1,344 indoors: 696 and 1,249 of them are clear on the map (indoors 1,186 before), and 4 indoors have no way (31 before).

Tests: `tests/test_play_meshes.py`, `tests/test_play_solid.py`.
