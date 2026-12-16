# G-135: fork #17 changes how a same-cell load behaves once the clock is past 16,384 s

- **Domain:** Game Issue (`viblivion`) / Save-Load, a Vanilla parity regression introduced by fork PR [#17](https://github.com/gnarlyman/viblivion/pull/17) (`3b8fd81`).
- **Status:** open. Found 2026-12-16 during the G-131 Retail rebase comparison. Not fixed.
- **When it happens:** only when a load starts with the live `fCellAppTime` at 16,384 s or more, which is about 4.5 h of play. After that, it happens on every load.

## Observations (scenarios `s_door_abomb_rebase` and `s_door_abomb_rebase_qs`, clock about 107,700 s)
| | Retail (R#10042, R#10044, R#10057, R#10062) | #16 175 (V#10043, V#10045, V#10058, V#10061) | #16 + #17 180 (V#10038, V#10046, V#10056, V#10060) |
|---|---|---|---|
| `fCellAppTime` after load | about 107,700 s (unchanged) | about 107,700 s | 1,277–1,278.5 s (rebased) |
| Same-cell reload | fade through black | same as Retail | **a loading screen; the swing finishes about 30 frames (0.5 s) later** |
| Door swing after load | continues from the saved angle | same | continues from the saved angle, with the same curve within about 2 px, but shifted 0.5 s later |
| Console `load` | console stays open | same | **console closes** |
| F9 quickload | no message | same | **"You can't Quickload while the game is paused."** |

Picture: [`../G-131/rebase_qs_side_by_side.png`](../G-131/rebase_qs_side_by_side.png). Full data is in [`../G-131/matrix.md`](../G-131/matrix.md) §5.

## Likely cause (not confirmed)
- On such a load, #17's `TESSaveLoadGame::LoadGlobalData` detaches the player and runs `ClearAllCells(false, false)`, so the current cell is rebuilt from scratch.
- That rebuild is where the loading screen, the extra 0.5 s and the different menu state after the load come from.

## Possible directions
- Rebase without `ClearAllCells`: shift existing controllers' and sequences' time bases by the same offset instead of rebuilding.
- Or skip the cell clear when the target cell is already loaded.
- Either way, check the menu and console state after the load against Retail.

## Not checked
- Loads into another cell, where a loading screen is normal anyway.
- Whether the loading screen also appears when the clock is under 16,384 s.
- Load time after very long sessions.