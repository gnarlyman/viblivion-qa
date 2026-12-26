# AI-536: Pinned in the well by the Ring of Burden

**AI Play / Inventory** · fixed in code and tests

`rt_shara_04` took the ring (150) from the body in the well and was 81 over what she can carry. `drop` without an option adds up her spare
gear and what she would only sell. That was one short, so she dropped nothing. After brewing it would have been enough, but by then the
action had failed twice and was off the list. She tried the ladder, Falcar, the body and a spar, and the game refused each of them.

Fixed:
- When spare gear is not enough, hammers beyond three go too, then ingredients, and last the tools for brewing. Her own brews count.
- What her brews weigh is a guess, so she looks again once after dropping.
- While she cannot walk, only actions that need no step are offered.
- When it is still not enough, Sonnet hears of it at once.

Tests: `test_what_goes_when_her_spare_gear_is_not_enough_to_walk`,
`test_pinned_by_her_pack_she_is_offered_nothing_that_needs_a_step`, `test_when_dropping_was_not_enough_the_planner_hears_of_it`.
