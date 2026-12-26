# AI-654: "Sleep now" behind an Oblivion Gate

**AI Play / Leveling** · fixed in code and tests, not yet seen in the game · found on 2026-12-26 in `rt_shara_38`

Shara gained a level inside the gate. Her goal became "Level up: sleep now", and she left for the portal to find a bed. There is no bed behind a gate, and the tower fills up again.

**Fix:** behind a gate the goal says "sleep once this gate is closed" and waits. No bed is offered there.

Tests: `tests/test_play_planes.py`.
