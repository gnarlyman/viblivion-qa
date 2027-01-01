**Class:** AI Play Issue (harness). Raw incident 617.

## Seen
`batch1_knight_223` t178-195, Bleak Mine, quest for Malacath: Urzara stood before a cage of ogres (`0009DB42` "A Rusty Door", locked, Hard). `go_to` said "A gate is not opened by hand: no switch for it is known", `nearby` said "shut: activate it once, then walk through". Neither is true: the door is locked. About 15 steps went into finding that out.

## Causes
1. A door found locked counts as a gate for the paths (`levers._locked`). `levers.at_gate` then spoke of it as of a gate with a switch, and `go_to` did not aim at it, so the lock was never under the crosshair.
2. `skills.swing_note` looked only at open or shut, though the game also says `locked`.

## Change
- `at_gate` leaves locked doors to the crosshair, which shows the lock and its note.
- The note of a shut door that is locked says so, names the key when it is known, and says when she carries it.
