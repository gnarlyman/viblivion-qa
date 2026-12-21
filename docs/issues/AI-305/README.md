# AI-305: the open inventory did not show where the potion to drink was

- **Domain:** AI Play / menus (`src/vibqa/play/belongings.py::point_to_remedies`, `driver_clean.txt`)
- **Status:** Harness fix in place; verified live (see the tracker row).
- **Seen in:** Haiku v17cc `20261219_094034_def6`, build 135. Fighting the Fort Strand Bandits, it ended `stalled` at t958.

## What happened

- The AI-302 hint worked: with 4.5 magicka against a 12-magicka heal, Haiku said it would drink its Weak Potion of Sorcery and opened the inventory.
- The inventory opened on Potions, but the rows shown were Mortar & Pestle, Potion of Speed and Restore Fatigue. The Sorcery potion was only named in the detail of `Scroll down`. The hint said "Alchemy tab", which was not in the options because it was the current tab.
- Haiku closed the inventory and reopened it eight times, then the run stalled.

## Fix

- When HP is below 90% or magicka below half, the open inventory now carries `menu.drink_now` for the best instant Restore Health or Restore Magicka potion carried. Each entry gives the potion name and `choose_option`: its row if visible, otherwise `Scroll down` (with "Do not close the inventory"), otherwise the `Alchemy tab`.
- `injury.magicka_potion.then` and the prompt now point to `menu.drink_now`.

## Verification

- On Haiku's real t933 menu and `Oblivion.esm`: `drink_now` points to Scroll down (option 13) for the Weak Potion of Sorcery.
- `tests/test_play_belongings.py::test_the_open_inventory_points_at_the_potion_to_drink`. Full suite: 2656 passed; ruff clean.
