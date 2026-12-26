# AI-650: A door without a fixed destination ended the session

**AI Play / Harness** · fixed in code and tests · found on 2026-12-26 in `rt_shara_37`

The game draws by lot where some doors in the towers of Oblivion lead. The hint about the way out asked such a door for its destination, and the session ended with `KeyError: 'destination'` as soon as Shara was inside the tower.

**Fix:** `tracker._way_out` leaves out doors whose destination nobody knows. An error that ends a session is now written to `errors.jsonl` with its trace. Before, only its name was kept.

Tests: `tests/test_play_tracker.py` (case `by_lot`).
