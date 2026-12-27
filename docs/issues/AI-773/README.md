# AI-773: A session ended with an error at the locked door of somebody who is home "all other hours"

**Type:** AI Play / Navigation. **Status:** fixed in code and tests. PR [#70](https://github.com/gnarlyman/viblivion-qa/pull/70). Found on 2026-12-26 in `batch1_good_005`.

**Seen:** `ValueError: invalid literal for int() with base 10: 'ho'`. The career started the next session by itself and went on.

**Cause:** At a locked door she is told when the person behind it comes out. The time was cut from the end of the person's hours ("00:00-06:00"). Some have no such time in the game's data, and the harness writes "all other hours" for them.

**Fix, for every character:** They come out when the next place of their day begins. When there is no other place, she is told that waiting does not help (`vision.day_of`).

**Tests:** `tests/test_play_onward.py`.
