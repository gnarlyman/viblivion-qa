**Domain:** Harness / AI play (`src/vibqa/play/loot.py` `_Search.wear`, `field_repair.swapped`)

## What happens
`vanilla_new_evil_101` (Veyrala) carries four Shrouded Armors (`000347F7`): the worn one at 12 percent, three better ones in the pack.
Some 30 times in this session the better copy was clicked. Each time the game answered *"You cannot equip this enchanted item right now."* and nothing changed.
Our code still noted the swap as done (`put_on: ["Shrouded Armor"]`), because a piece of that name was on: the old one.
From then on the armor counted as whole. So two visits to the smith Rasheda (steps 309-310, 369-370) mended nothing (`repair` -> `complete`, `repairs: []`).
Veyrala went into Darkfathom Cave in armor at 12 percent, took 55 blows from four Daedra and died (step 388).

## Cause
Rule of the original game (`Actor::CanCastWornEnchantment`): a piece whose enchantment already works on the wearer is refused.
A second copy of a worn enchanted piece can only go on after the first one is off.

## Fix
Take the worn copy off first, then put on the better one. Count it as put on only when the row that is on now is the better one. If it is refused, the old one goes back on.

## Fixed in #528 (2027-01-01)
Lab `lab_arm1` from `vanilla_new_evil_101_t08213`: 12 percent worn (armor 2) -> 100 percent worn (armor 15), read from the rows of the pack. A second `repair` finds nothing to do. Not yet seen in a live career: Veyrala gets it with the next session.
