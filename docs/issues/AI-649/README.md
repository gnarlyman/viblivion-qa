# AI-649: Off the path, she headed for the nearest point of it, reachable or not

**AI Play / Navigation** · fixed in code and tests, not yet seen in the game · found on 2026-12-26 in `rt_life_22`

After a fight, a fall or a search, a character is often away from the mapped paths. The next walk began at the point of the path that is nearest on the map. That point may be behind a rock or on a ledge overhead.

**Fix, for every character and place:**

- Off the path, `footing.astray` first checks on the surface map (AI-648) whether she can walk straight to it.
- When she cannot, she goes to the point of the paths that she can reach with the least effort, counting what is left to her goal from there.
- When she is held up on that way, she looks again and takes another one, three times at most.
- The map is kept while she is near its middle.
- Each look is logged in `footings.jsonl`: where she stood, the way, what held her up and how long it took. `rt_shara_37` missed a jump, and nothing told where it was meant to go.

Tests: `tests/test_play_solid.py`.
