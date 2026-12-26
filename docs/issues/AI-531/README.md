# AI-531: Shops and the pack took more time than the world

**AI Play / Menus** · fixed, checked in the game

The world stands still in these menus, and the harness clicked at the speed of the real clock. In `rt_shara_02` that was 103 of 138 seconds
played. One visit to a merchant took 100 seconds. The decision model also sold things by hand, one unsure click after the other, and let the
katana Witsplinter go.

Fixed:
- In the pack, a container, a shop, a quantity and a message the game's clock runs four times as fast, unless an enemy is near.
- In a shop only the whole-shop actions `sell` and `buy` are offered, and goods that the plan names.

Tests: `test_her_pack_and_a_shop_go_by_fast_but_not_a_talk_nor_with_an_enemy_near`,
`test_a_shop_is_left_to_sell_and_buy_but_for_what_the_plan_names`.
