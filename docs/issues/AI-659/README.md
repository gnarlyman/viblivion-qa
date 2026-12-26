# AI-659: A shut gate noted as open

**AI Play / Navigation** · fixed in code and tests, not yet seen in the game · found on 2026-12-26 in `rt_life_24`

Mazgra stood before the Iron Gate in Miscarcand (`00014F7B`), on the way to Sel Vanua. A block in a wall opens it (`00014F84`), and the game data say so. She never went to press it, tried to get round the gate for minutes, and then ran from goblins.

The side of a gate she is on was told by the nearest point of the path. Beside this gate the nearest point is one behind it. So a walk that ended in front of the gate had "come through", and the gate was noted as open.

**Fix, for every gate:** the side is told by the gate itself: the line from the points before it to those behind it. Points on the far side do not count for where she is.

**Checked** with the real path data: all six places where she was held up now count as before the gate.

Tests: `tests/test_play_levers.py`.
