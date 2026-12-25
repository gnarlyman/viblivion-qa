# AI-437: Told she was going in circles in the middle of a persuasion

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`life_01_034`, decisions 97 to 110. She was winning over a witness. The clicks of the persuasion wheel are the harness's own, but each one
counted as a decision without a gain. At the 23rd she was told that she was going in circles, paid 30 gold, and left the witness and the
quest.

## Fix

- Clicks that the harness makes by itself do not count.
- What a quest says in a box of its own counts as a gain. Until now only a new stage of the active quest did.
- A wheel that has begun is played to its end.

`circles.Gains`, `onward._persuade`. Tests: `tests/test_play_circles.py`, `tests/test_play_onward.py`.
