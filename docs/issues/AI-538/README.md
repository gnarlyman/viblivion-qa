# AI-538: Dropping twenty things took almost three minutes

**AI Play / Menus** · fixed in code and tests

In `rt_shara_05` she was 81 over with the Ring of Burden and needed 312 steps in her pack to walk again: 170 seconds.

- Her pack, the magic menu and the map all report themselves as menu `1`. That was missing from the menus that go by four times as fast
  (AI-531), so each click took 0.73 seconds and not 0.18.
- For each thing the list went back to the top first and then down again.
- After her spare gear she threw away 25 kinds of plants, one by one, before a second, worse calcinator for brewing that weighs more than
  ten of them.

Fixed: menu `1` goes by fast, things are dropped in the order of the list, and what weighs less than 1 in all comes last.

Tests: `test_her_pack_and_a_shop_go_by_fast_but_not_a_talk_nor_with_an_enemy_near`,
`test_what_goes_when_her_spare_gear_is_not_enough_to_walk`.
