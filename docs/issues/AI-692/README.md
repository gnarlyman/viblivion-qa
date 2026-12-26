# AI-692: Started again with only seconds left on the clock

**AI Play / Session** · fixed in code and tests · found on 2026-12-26 in `rt_life_37` to `rt_life_40`

The Great Gate leaves 15 minutes. They ran out while Mazgra was at the War Gate: "Martin has been slain". The next life began from the newest save, two minutes before that. She got as far as the hall of the Great Sigil Stone and was seconds short. The two lives after it began from even newer saves.

**Fix**, for every character and both drivers: when the game is lost while she lives, the next life begins from the first save of that session, which has the most time left. After a second loss of this kind it begins from one before that. She is told that time ran out, not that she died there and should leave the place.

**Also:** a session started with a number that was already used took the old result for its own, and went on from there. It now says so and starts nothing.

Tests: `tests/test_play_career.py`, `tests/test_rt_play_life.py`.
