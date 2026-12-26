# AI-678: "Protect yourself" as a step of the plan does nothing

**AI Play / Planning** · fixed in code and tests · found on 2026-12-26 in `rt_life_29`

`protect` casts a shield spell, and only with an enemy close by. The planner could also put it into a plan, as a preparation. 18 of 26 such steps in all `rt-play` sessions ended "unavailable", most of them with nobody around.

**Fix**, for every character that `rt-play` plays: it is no step of a plan any more. In front of an enemy it is offered as a move, as before.

Tests: `tests/test_rt_play_life.py`.
