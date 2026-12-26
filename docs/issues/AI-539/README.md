# AI-539: She carried the Ring of Burden on after nobody wanted it

**AI Play / Inventory** · fixed in code and tests

In `rt_shara_05` Deetsan said of the ring: "Oh, just drop it anywhere." The journal had moved on and asked for something else, but the 150
stayed in the pack. She was at 350 of 350, went to the shop with no room, sold nothing there, bought five hammers and was pinned again.
Only then `drop` left the ring behind.

Fixed: a thing of 30 or more that no quest or errand names, that is not worn and that no shop pays for is shown as `ballast`. `drop`
without an option leaves it, also when she can still walk, and before anything else when she cannot.

Tests: `test_a_heavy_thing_that_nothing_asks_for_any_more_is_left`,
`test_what_is_heavy_and_useless_can_be_dropped_before_she_is_pinned`.
