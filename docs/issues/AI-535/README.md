# AI-535: The wear of her gear was unknown in most saves

**AI Play / Saves** · fixed in code and tests

The goal "Worn gear in good repair" stood open as `?/85`, so "repair" was offered again and again. Each time it took 20 to 25 seconds of
clicks and found everything at 90 percent or better (`rt_shara_02`, `03` and `04`).

The condition comes from the last save. Two bits in the player's record were not known to the reader: `0x8000` (people whose opinion of
her changed) and `0x40000` (a trespass). Any character that has lived a while has them, so the reader refused 277 of the last 400 saves.
Broken gear was unknown there too, also for `situation-v1`.

Both kinds of data are written after the inventory, which starts at 905 in every save that could be checked. The pack read from a save of
`rt_shara_04` was the pack in the game, 132 of 132 kinds.

Fixed:
- Both bits are accepted. All of the last 400 saves can be read.
- When an action says that there is nothing to do, that settles the step of the plan, and the action leaves the list for a while.

Tests: `test_the_gear_of_a_character_with_a_history_can_be_read`, `test_what_there_is_nothing_of_to_do_is_settled_after_one_look`.
