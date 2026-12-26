# AI-693: Stood before the Great Sigil Stone and left again

**AI Play / Moves** · fixed in code and tests · found on 2026-12-26 in `rt_life_41`

Mazgra had the Great Sigil Stone at the crosshair, seven metres away, and two enemies were coming. The list of moves said "Walk to Great Sigil Stone". She chose it, had "arrived" at once, chose it again, and then turned and fell off the platform. A minute and a half later she was back, with no enemy near. Then "Activate Great Sigil Stone" was on the list, and she took it.

**Causes:** the harness uses a thing by itself once she has walked up to it, but not with enemies near. And the move that uses it falls off the list when a fight needs the room.

**Fix**, for every character:

- What works at one press (a stone, a switch, an altar) is used as soon as she has walked up to it, whoever is about.
- The move for a thing right before her says "Use it now" and not "Walk to it".

Not yet seen in the game.

Tests: `tests/test_play_onward.py`, `tests/test_rt_play_life.py`.
