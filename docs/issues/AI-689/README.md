# AI-689: Looked for a way round only after she was stuck

**AI Play / Navigation** · fixed, seen working in `rt_life_41` · found on 2026-12-26

The map of solid things was asked only when a walk was already blocked. By then she had slid along the obstacle, often to an edge.

The user: "specific fixes aren't as good as general ones, couldn't our tooling find a better, less problematic path?"

**Fix**, for every character: `travel` and `go_to` look at the next stretch of up to 650 units before she walks it. If something stands in it, she goes round. This takes 0.06 to 0.1 seconds per look. Such points have to be reached within 45 units, so that she does not cut the corner.

`rt_life_41` went through the War Gate and up the stairs of the World Breaker on the first try. Four runs before it had got stuck there.

Tests: `tests/test_play_solid.py`.
