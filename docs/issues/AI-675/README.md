# AI-675: Stepped on the plate that opens the way out, and did not know

**AI Play / Navigation** · fixed in code and tests · found on 2026-12-26 in `rt_life_29`

Who takes the Great Welkynd Stone in Morimath is locked in by two gates. The way out leads through the chamber of the King of Miscarcand: a plate in the floor opens three walls, one after the other, and his key opens the gate behind them.

Mazgra had killed the King and had the key. Then two things went wrong:

- She stepped on the plate in passing, on her way to a chest. Nobody noted what it had opened, so the last wall counted as shut.
- The harness knew the plate and set out for it twice. It walked straight at the first point of the path, against a wall, and gave up after six steps: "No lever for it is known here."

She looked for another way for about 20 minutes, until a walk happened to lead over the plate again.

**Fix**, for every character and both drivers:

- A plate she walks over opens all its gates, wherever she was going. It does so once, until the place is new again after three days.
- The walk to a plate is a normal walk, which knows walls and corners.

Not yet seen in the game.

Tests: `tests/test_play_gates.py`.
