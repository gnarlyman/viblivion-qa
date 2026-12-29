# {ID}: The first rows of every pack tab vanish once a character carries more than 257 different things

**Domain:** AI Play / Menus (shim). Not a game bug. Found in the review of the planner's reports on 2026-12-28.

## What happened
Urzara struck Will-o-the-Wisps with a Glass Dagger, which does nothing to them. Four attacks answered "your Defiler does. It could not be drawn just now. Attack again, and it will be." It never was: each time the pack was opened and closed without a click.

## Cause
`tools/vib_shim/vib_sdl2_shim.cpp:5903`: `uintptr_t kids[256]`, and the loop ends at `nk < 256`. The item list has one child per stack in the pack. What comes after the 256th is dropped, and that is the top of the list. `menu_rows_all` stays `true`, so `skills.bring_up` answers "absent" and nobody scrolls.

| look (`batch1_knight_099`) | stacks | first row told (of 0 to 7) |
| :--- | ---: | ---: |
| 3969 | 260 | 3 (Defiler) |
| 3486 | 261 | 4 |
| 168 | 262 | 5 |
| 996 | 263 | 6 |

First row = stacks - 257, in all four.

## Reach
All 139 looks into the pack of that session. Veyra has 221 to 232 stacks, Elara 222 to 244: not yet.

## Next
A larger limit, and `menu_rows_all` false whenever something is cut. New shim file, not the default one.
