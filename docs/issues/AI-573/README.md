# AI-573: She went back twelve times to a gate that nothing there opens

**AI Play** · fixed in code and tests, routes checked against the game data

In Xedilian a Metal Gate bars the last Teleportation Pad until the quest ends. The route to the second Judgment Nexus began with that pad. `rt_life_01` met the gate, was
told that no switch for it is known, and was sent there again by every new search: twelve times, with two and a half minutes of walking.

What changed:

- **Doors behind a gate she has found shut** are left out of routes and of the list of moves, unless a switch for it is in reach.
- **Search results behind such a gate** say so and are not offered.
- **When the journal moves on**, a gate without a switch counts as unknown again, since the quest may have opened it.
- **The way on was a button that drops the floor** to the level below. There are 18 such buttons in the game. They now say what they do, and the route finder uses them as a
  way down without a way back.
- **What lies on another level that no known way reaches** is marked so. Within 28 m it is still offered, because the path data has small gaps. `rt_life_02` had walked at two
  pads and a Grummite on such levels for 75 seconds.

Tests: `tests/test_play_levers.py`, `tests/test_rt_play_life.py`.
