# AI-347: items below the fold of a container could not be taken

- **Domain:** AI Play Issue (`AI-*`), menu reading + skills (`v3.menu_of` scroll options, `skills.menu_select` clipped rows).
- **Session:** DeepSeek `20261219_220709_4b24`, build 323, Bloodcrust Cavern. `stop_reason: stalled` at model turn 166.

## What happened

- After killing a Vampire Knight, DeepSeek looted its body. It took Iron Boots, then chose option 6 "Steel Helmet" six times (t160-t165); each time the result was `outside_list` with 0 steps.
- The helmet row sat behind the list footer (`_clipped`). For a clipped row, `menu_select` switches to the row's category tab. The menu was already on Armor and clothing, so that tab was not among the buttons, and `menu_select` gave up.
- There was no "Scroll down" option either. Scroll options were built only for the inventory (`top_menu` 1002) and for barter, though a plain container has the same `cont_scroll_bar`.

## Fix (harness)

- `v3.menu_of`: plain containers get Scroll up / Scroll down (with "More below · <items>") like a shop. Replayed on the recorded t164 sample, the menu now offers `Scroll down · More below · Steel Helmet`.
- `skills.menu_select`: for a clipped row whose tab is not offered (the list already shows it), it scrolls down and then picks the row.
- Test: `tests/test_play_menu_gear.py::test_a_plain_container_offers_scrolling_too`.
