# AI-406: Every torch was a trap

**Status: FIXED on 2026-12-24, seen live.**

## Seen

`shara_after_033` stood unarmed in the shrine of the Mythic Dawn and went for the dagger on the altar
([AI-401](../AI-401/README.md)). The walk ended three times as `hazard_near`, 338 units short of it.

The "hazard" was a fire bowl. The script of a flame, torch or brazier burns the player who touches it, for a few points and at
most every three seconds. It does nothing to anyone beside it. The rule took it for a trap and stopped walks 190 to 420 units off.
The game has some 2,600 of them, and 594 of 2,270 recorded trap stops were for one.

## Fix

- A flame ends no walk and no fight (`hazards.burns`). Routes keep 110 units off it where they can.
- When `loot` does end at a trap, its result names the trap.

## Live

`shara_after_035` walked past the fire bowls and took the dagger from the altar in one action.
