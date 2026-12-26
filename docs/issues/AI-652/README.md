# AI-652: Went on to the gate out of the land she had just reached

**AI Play / Navigation** · fixed in code and tests, not yet seen in the game · found on 2026-12-26 in `rt_life_23`

The plan said "travel Realm of Oblivion": out of the tower, to look for Farwil. When Mazgra came out, the journey was not over. She looked for the "Realm of Oblivion" from there, found the gate with that name, and walked towards it for a minute.

**Fix:** a journey to a named land or room ends when she is in it (`onward.is_here`). A step of a plan to go there counts as done.

Tests: `tests/test_play_onward.py`.
