# Nothing is stored in a chest any more: the row list of the chest screen is always empty

**Classification:** AI Play / harness (the stand-in DLL and its reader). Not a game bug.
**Found:** 2026-12-28 with Veyra (`batch1_neutral_100`, turns 425 and 426, Benirus Manor); it holds for every character.

## What happens

`stash deposit` opens the chest, switches to the own pack, closes the chest and answers `unconfirmed` after 3 steps. Nothing is stored.

| Careers | Stores that worked |
|---|---|
| until 2026-12-27 23:35 | 6 of 6 |
| since 2026-12-28 07:25 | 0 of 5 (`batch1_knight_080` twice, `batch1_good_096`, `batch1_neutral_100` twice) |

## Cause

Since AI-846 (PR #110) the stand-in DLL names all rows of an open list. It took only tiles with an id above 1000. Rows of the inventory and the magic menu have such ids; every row of the chest and merchant screen has the id **51** (`ContainerMenu::eItem`). So in that screen it sent no row and still said the list was whole: 490 of 490 readings in the three newest sessions. `skills.bring_up` then answered `absent`, and the store ended before its first row.

At a merchant the same answer made `sell` skip goods that were not in view.

## Fix

- DLL: a row of that screen is a tile with id 51 at a real place. The game keeps rows of the other side and of other tabs at place 99999 or below 0; these are left out.
- Reader (`v3.menu_of`): an empty list next to rows in view is not taken as the whole list. That also repairs careers that run with an older DLL.

## Fixed (2026-12-28, PR #156)

- `v3.py` no longer takes an empty row list as the whole list while item names are visible.
- The shim lists the rows of the chest and merchant screen too (`shims\play_chest`, sha `daa318dafb57`).

Checked in the game on build 404, from the same save at the same cupboard (`0001D3D3`), with the same two items:

| Session | Shim | Result |
|---|---|---|
| `lab_ai881_fixed2` | with chest rows | both stored, 152 frames |
| `lab_ai881_oldshim2` | as before | both stored, 379 frames |

Still to be seen in a career: a store into a chest, and a sale with goods scrolled out of view.

## Seen in a career (2026-12-28 15:48)

`batch1_good_098` (build 404, new code), decision 49 in the Chorrol Fighters Guild Tower: `stash` ended with `deposited`; Ring of Detect Life, Ring of Fortitude and Ring of Retribution went into the chest. Before that she also stored gear click by click, from the full row list.

Still open: a sale with goods scrolled out of view.
