# AI-468: Running is refused although it works

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`life_01_036`, decisions 297 to 302. Two walks without a scratch left the goblins 354 to 1,006 units behind. The next three walks were
refused: "Running is not working: 6 of your last 10 escapes or heals failed".

## Cause

The rule (AI-317) looks at the last ten attempts and the health lost over them. It did not look at the last one. Refused attempts counted as
attempts too.

## Fix

- Two seconds on the move without a wound end the refusal. The next wound during a walk brings it back.
- A refused attempt tells nothing and is not counted.

`progress.py`. Tests: `tests/test_play_progress.py`. Replayed with the recording: decisions 299 to 302 are allowed, and 303, where they had
caught up, is not.
