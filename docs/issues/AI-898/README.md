# {ID} — An enchanted weapon is never recharged, though filled soul gems lie in the pack

**Domain:** AI Play Issue (inventory), not a game issue.

## What was seen
`batch1_neutral_109` (Veyra), turns 5000 to 9855, build 404, the last fight of the main quest. Veyra fought Mankar Camoran with a Daedric Dagger of Frost without charge ("The enchanted item does not have enough charge.", first at turn 5384). Two attacks of 2,000 steps each ended without a winner.

- The save before the fight: 540 of 3,150 charge left. Without charge a blow lacks 25 frost damage and does 11 to 18.
- In the pack: 7 filled soul gems (1,600 + 1,200 + 5 x 800 charge). No code knew what they are for.
- Urzara has the same: the Glass Dagger of Lightning is at 0 of 3,360 (`batch1_knight_102_t03606`).

## Fix
New `recharge.py`, for every character and driver:

- The save tells the charge of each weapon (extra data `0x2E`), and the game says when it is not enough.
- When a soul fits into what the best weapon is missing, it goes in: after a kill, with every look for loot, with a repair, and before going on (`field_repair.due`). Below a quarter any soul will do.
- Not in a fight: the game refuses that ("You cannot recharge enchanted items during combat!").

Tests: `tests/test_play_recharge.py`. **Game lab** `labchg_n1` from the save before the fight: two souls into the dagger in 16 steps and 314 frames.

## Open
- A gem that the character filled with Soul Trap is not told from an empty one.
- Staffs are not recharged, and nobody buys filled gems or pays a mage for the service yet.
