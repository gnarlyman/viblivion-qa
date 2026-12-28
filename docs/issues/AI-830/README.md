**Classification:** AI Play Issue (not a game bug). Seen on build 397.

## What happens
`batch1_neutral_054`, turns 7-15, Cheydinhal Castle Guard Barracks. She aims at the Suspicious Letter (`0003C37F`), crouches to take it unseen, and presses activate. A container menu (1008) opens instead of the letter. The result is `skipped: {"not picked up": 1}`, and the menu stays open until the planner closes it.

On her second try she was crouched already when she aimed, and took the letter.

## Cause
Crouching lowers the view. The crosshair went from `0003C37F` to `00015BA0` as she crouched, and `loot` activated without looking again. For somebody else's things that means opening, and possibly robbing, the wrong place.

## Fix
After crouching, `loot` compares the crosshair with the thing it came for. If it is off, she aims again while crouched and checks once more that nobody sees her. If it still is not under the crosshair, she leaves it as out of reach. A menu that opens in place of the thing is closed.
