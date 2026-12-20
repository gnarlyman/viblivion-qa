# AI-344: closing the inventory beside a drink_now instruction, five times

- **Domain:** AI Play Issue (`AI-*`), action checks (`session._closing_before_drinking`). Same pattern as AI-305.
- **Session:** Haiku `20261219_213635_6773`, build 323, Charcoal Cave. `stop_reason: stalled` at model turn 93.

## What happened

- At 30/164 HP with 10.3 magicka, Haiku's heal spell (11) could not be cast. Its notes said it must drink the Weak Potion of Sorcery first.
- t84-t92: it opened the inventory, which showed `drink_now: Weak Potion of Sorcery, choose_option 8, "menu_select the Alchemy tab, then pick it"`. It closed the menu with "no healing potions listed", then reopened it. This happened five times, until the stall guard ended the run.

## Fix (harness)

- `PlaySession._closing_before_drinking`: while the open inventory carries `drink_now`, a press of `inventory`, `tab` or `escape` is refused. The hint names the potion and the option to `menu_select`. A second close right after a refused one goes through, so the menu can always be left.
- Test: `tests/test_play_retreat_chase.py::test_closing_the_inventory_before_drinking_is_refused_once`.

## Live check

- **Passed (indirectly).** Haiku `20261219_215212_64cd` opened the inventory at t107 with a `drink_now` Sorcery potion and drank it at t108 (`menu_select` 5, potion count 1 → 0). It did not close the inventory first.
