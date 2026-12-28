# AI-846: Finding a thing in a long inventory takes 20 drags of the scrollbar

Ticket #6. Classified as an **AI play issue** (the harness's hands), all characters.

## Measured
Ten sessions on builds 397/398 (`batch1_good_054`-`059`, `batch1_neutral_060`-`061`, `batch1_knight_056`-`057`):

| | Pack of `batch1_good` | `batch1_knight` | `batch1_neutral` |
|---|---|---|---|
| Drags per look through the pack (median / most) | 8 / 21 | 24 / 24 | 12 / 12 |
| Share of all menu time spent dragging | 26-53 % | 22-24 % | 35-39 % |

- Going through the Misc tab (84 rows, six in view) for a Repair Hammer takes 19-21 drags, about 900 frames (15 s). It happened on **every** repair.
- One drag moves four rows. The first one overshoots by two to four pages and is taken back.
- The game stands still in a menu, so this costs playing time and is no danger to the character.

## Causes
1. The thumb is dragged by a guess, then corrected. In the game a drag and the mouse wheel do the same thing: they add whole steps to `user9` of the scroll marker, one step a row (`InventoryMenu::DoWheelMove`).
2. The shim leaves out the rows outside the pane, so the only way to learn whether a thing is listed is to page through the whole list.

## Fix
- Shim: turn verb `mouse_wheel <notches>`, an ordinary SDL wheel event. The game takes any number of notches at once, so one event moves the list to any row. Nothing is written into the game.
- Shim: `menu_rows` names every row of the inventory, container and magic lists with its place.
- Harness: `skills.bring_up` goes to a named row in one move, or knows without any that it is not there. Repair, wearing, brewing, spells, potions, stash, selling and `menu_select` use it. With an older shim everything works as before.

## Options not taken
- Wheel steps after a coarse drag: not needed, since one wheel event is already exact.
- Writing the list position into memory: same result, but not something a player can do.

## Verified 2026-12-27
Merged in PR #110 (`7521b702`). Same save (`batch1_good_059_t07965`, build 398), one `repair` with the pack as the career had it:

| | Old shim (`lab_ai846_old`) | New shim (`lab_ai846_new`) |
|---|---|---|
| Moves to reach the Repair Hammer | 21 drags | 1 wheel event |
| Frames for the whole action | 980 | 147 |

Tests: `tests/test_play_long_list.py`. The careers need `shims\play_scroll\vib_sdl2_shim.dll`; with an older shim they drag as before.

## Seen live 2026-12-27
All three careers run with the new shim since 23:44 (`batch1_neutral_063`, `batch1_knight_059`, `batch1_good_061`). By 23:48 they had made 33 wheel moves and no drag of the scrollbar.

**Left as it is:** when a potion is mixed, the list of ingredients is still gone through page by page (`batch1_knight_059`, turns 534-565: three wheel steps of about 10 frames each per ingredient). Small, and the game stands still meanwhile.
