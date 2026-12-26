# AI-576: She stopped before an open gate and looked down again and again

**AI Play / rt-play** · fixed in code and tests, not yet seen in the game · seen in `rt_life_03`

An open gate in an Ayleid ruin sinks into the floor. She had been told to bring the gate under her crosshair on arrival,
so she looked down, left, right and up, found nothing, went back and tried the same again.

- Nobody aims at a gate any more: she has arrived when she stands at it.
- A gate she has walked through is noted as open.

Tests: `tests/test_play_levers.py`.
