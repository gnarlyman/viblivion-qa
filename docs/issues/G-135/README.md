# G-135: fork #17 changes how a same-cell load behaves once the clock is past 16,384 s

- **Domain:** Game Issue (`viblivion`) / Save-Load, a Vanilla parity regression introduced by fork PR [#17](https://github.com/gnarlyman/viblivion/pull/17) (`3b8fd81`).
- **Status** — **Closed** on [fork #17](https://github.com/gnarlyman/viblivion/pull/17) (`020fa69`) and [fork #19](https://github.com/gnarlyman/viblivion/pull/19) (`b30ebdb`). Early fork builds cleared cells on clock rebase, interrupting same-cell reloads. #139 does not add that clear. Builds 190/192 matched Retail.
- **When it happened:** only when a load starts with the live `fCellAppTime` at 16,384 s or more, which is about 4.5 h of play. After that, it happened on every load.

## Observations before the fix (scenarios `s_door_abomb_rebase` and `s_door_abomb_rebase_qs`, clock about 107,700 s)
| | Retail (R#10042, R#10044, R#10057, R#10062) | #16 175 (V#10043, V#10045, V#10058, V#10061) | #16 + #17 180 (V#10038, V#10046, V#10056, V#10060) |
|---|---|---|---|
| `fCellAppTime` after load | about 107,700 s (unchanged) | about 107,700 s | 1,277–1,278.5 s (rebased) |
| Same-cell reload | fade through black | same as Retail | **a loading screen; the swing finishes about 30 frames (0.5 s) later** |
| Door swing after load | continues from the saved angle | same | continues from the saved angle, with the same curve within about 2 px, but shifted 0.5 s later |
| Console `load` | console stays open | same | **console closes** |
| F9 quickload | no message | same | **"You can't Quickload while the game is paused."** |

Picture: [`../G-131/rebase_qs_side_by_side.png`](../G-131/rebase_qs_side_by_side.png). Full data is in [`../G-131/matrix.md`](../G-131/matrix.md) §5.

## Cause
On such a load, #17's `TESSaveLoadGame::LoadGlobalData` detached the player and ran `ClearAllCells(false, false)`, so the current cell was rebuilt from scratch. That rebuild produced the loading screen, the extra 0.5 s and the different menu state.

## Fix (`020fa69` on #17; cherry-picked as `b30ebdb` on #19)
- `LoadGlobalData` no longer detaches the player or clears the cells, so a same-cell load keeps the cell, as Retail does. A load from the main menu still starts the clock at 0.
- The rebase stays in `TES::LoadGame`. When the pre-load clock was 16,448 s or more, the time bases of the loaded cells' animations are moved by the rebase offset: every `NiTimeController` start/last time and every active `NiControllerSequence` offset (and start/end while easing). The offset is a multiple of 4096 s minus 64 s, so the values stay exact.
- Builds: 190 = `main` + #17 fix, 192 = #16 + #17 fix, 193 = local control without the time-base shift (`4c806c1`, not pushed).

## Verification (2026-12-16)
| Check | Verdict | Runs |
|---|---|---|
| F5/F9 reload in the same cell: fade through black, no loading screen, no "can't Quickload" message, door finishes on Retail's timing | passed | R#10057/10062; V#10109, V#10110 (190); V#10137, V#10138 (192) |
| Console `load` in the same cell: console stays open, door held | passed | R#10042/10044; V#10111, V#10112, V#10139 |
| `fCellAppTime` after the load is still rebased (1,271–1,311 s) | passed | same runs |
| `s_door_abomb_freeze`: same as old #17 | passed | V#10151, V#10166 vs V#10014 |
| 600k `@repro` at 60 and 240 FPS: 6 passed / 0 failed each | passed | V#10153, V#10165, V#10152, V#10185 |
| Load with the clock under 16,384 s ([`s_door_abomb_rebase_low_qs`](../../../scenarios/scripts/s_door_abomb_rebase_low_qs.txt)): no rebase, matches Retail | passed | R#10124; V#10126, V#10156 |
| Load from another cell ([`s_door_abomb_rebase_xcell2`](../../../scenarios/scripts/s_door_abomb_rebase_xcell2.txt)): console, door and rebased clock match Retail | passed | R#10141/10211; V#10145, V#10186, V#10209, V#10147, V#10210 |
| Black fade on a cross-cell load is skipped in 3 of 5 runs | not caused by #17: #16 alone does the same (V#10212) | V#10186, V#10209, V#10210 |
| Whether the time-base shift is needed | unverified: the control build looks the same in this room (V#10146 vs V#10109) | — |

Picture: [`qs_192_vs_retail.png`](qs_192_vs_retail.png) (Retail, old 180, fixed 192 twice). Detailed notes: [`fix_notes.md`](fix_notes.md).

## Not checked
- Reloading the same cell outdoors.
- Opening a high-uptime save made by this build in Retail.
- Load time after very long sessions.
