# AI-625: She waited 154 seconds for ghosts that never came round the corner

**AI Play** · fixed, not yet seen in the game · seen in `rt_life_13`

Against a caster Mazgra goes out of its sight and waits behind the corner for it to come to her. In Sancre Tor she did so in seven fights, up to 27 seconds each: 154 of 793 seconds of fighting, at full health. Each ghost stayed 700 to 900 units away.

**Measured:** `rt-play` sessions so far, 57 waits: whoever came did so within 3.8 seconds. 131 older sessions, 144 waits: six came, all within 1.7 seconds.

**Cause:** a wait lasted up to 8 seconds, twice for each enemy. What one ghost had shown did not count for the next.

**Fix:** a wait lasts 3 seconds at most (`AMBUSH_FRAMES`). After three in vain for one kind of creature she hides from none of that kind and goes at it at once (`HIDE_KIND`). One that does come round to her ends this. Each character learns it for itself and keeps it (AI-627).

Test: `tests/test_duel_chase.py` (`test_she_learns_it_once_for_a_kind_and_not_anew_for_each`).
