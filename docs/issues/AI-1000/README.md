# Characters stand still while the harness works things out

**Domain:** AI Play / harness (no game issue). **Seen by the user:** Mograsha walked into a room, stood there while a foe hit them, and died (`vanilla_new_knight_008`, turns 329 to 330: 889 frames, 15 s, without anybody at the controls).

## Measured
- The decision model is not the cause: 0.2 s a call, no error 429, no waits. Plans take about 10 s, the same for all.
- `before.gap_frames` is 20 to 33 % of the played time in old and new sessions alike (`batch1_knight_130`, `_150`, `_167`, `batch1_neutral_178`, `batch1_good_176`). Six games at once did not bring it, and it is no matter of the character's kind.
- What the main thread did meanwhile (stack samples of all six sessions, and labs `lab_carry29` to `32` with a profiler):

| Work | Cost | When |
| :-- | :-- | :-- |
| Nearest plant for each brew: every plant of the world against every way out | 2.5 s | after each door |
| Index of storage chests, first search for ways | 9 to 12 s | first look of each session, with the game running |
| What errands ask for, counted for each thing in each barrel | up to 1 s | each look round |
| Who carries which key, and which gates are shut, asked again for each door | up to 1 s | each search |
| Reading the whole recording back three times | 6 min 40 s | end of a session |

## Changed
- The search measures all ways out at once and asks exactly only for the likely ones: same answers (32 searches compared byte for byte), 2.6 s -> 1.4 s in a new place, 2.3 s -> 0.8 s after that.
- The chests and the first search for ways are done before the game starts.
- Errands, kinds of barrels, key carriers and shut gates are each looked up once.
- The session counts its summary along (0.03 ms a turn). Same summary as the one read back for five real sessions.

## Still open
- Pauses of 5 to 15 s on the first walk after fast travel and after a checkpoint, in long sessions only. A lab of the same trip has none.
- Each new spot still costs 0.2 to 0.6 s for the ways to the quest targets.

## Measured after #299 (2026-12-30, 13:15)
- First look of a session with the game running: 6.8 to 12.3 s -> 0.4 s (labs `lab_carry29`, `_32` -> `_33`, same saves).
- `batch1_neutral_179`, the first career session on it, first 295 s of play: pauses of 0.5 s and more are 14 % of the time (`batch1_neutral_178` 21 %, `batch1_knight_167` 20 %, `batch1_good_176` 28 %). One pause over 4 s: 6.4 s after a fast travel.
- The pauses "after a fast travel" and "after a quicksave" are no matter of their own. `gap_frames` counts from the last frame the harness asked for, so it holds every look round and decision in between: the 12.3 s of `vanilla_new_knight_009` t2564 are `loot ; attack ; loot`, three looks in a row, before the save was pressed.
- Reading the save is not the cause: `parse_ess` takes 0.02 s on Veyra's 2.7 MB save, all thirteen reads 0.3 s.
- Fine ground map (`footing.past`): 102 s in `batch1_neutral_178`, up to 6.8 s at a time. The part that reads the meshes is being made faster by agy.

- **Merged #300 (2026-12-30):** Fixed remaining city-walk stalls and cornered staff combat paralysis:
  - `ui.holdings._gear_called`: cached O(1) gear-by-name index (removed repeated dict merge + linear `.casefold()` scans).
  - `loot.places(..., reach=)` + `wayside.spot` (`reach=ASIDE`) and skip/`someone_elses` pre-filter before `_Pack`/`can_hold`: Market District `wayside.spot` `64.5 ms -> 2.32 ms` (100% parity across `batch1_knight_167` turns `15634..15668`; `t=15660` hit `000472C5` in `13.34 ms` vs `62.7 ms`).
  - `nif._mesh_pair` + `solid._extents` vectorized AABB pre-cull + vectorized `Surfaces.floors` slice grouping (`IC_Market_1000_live` cold `223.8 ms -> 124.8 ms`, warm `around()` `3.56 ms`, `0` parity diffs across 6 exterior/interior cases).
  - `ranged.py`: wall-ray jam shadows + `pinned` frame counter breaking cornered `staff_run` paralysis into aim/fire or `"no_shot"` (`TO_BLADE`).
  - Verification: `267 passed` targeted pytest + `123 passed` post-mock-fix, `Replay 32/32 cases, 4/4 controls, 0.720s`, `ruff check src tests` clean. No files in `checkpoints._CHECKED_BY`.

- **Merged #302 (2026-12-30):** Fixed residual 2.4–2.9s per-step stall found live on `batch1_neutral_180` (`Milchar, Tieras` `0x00019334`, `t=125..139`):
  - `wayside.plants(..., reach=math.inf)` + `wayside.spot` passing `reach=ASIDE` so distant dungeon plants are skipped before `hazards.trapped` runs (`wayside.spot` `2,609 ms -> 0.49 ms`).
  - `hazards.trapped` off-path cache keyed by `("got", min(got))` + `tuple(sorted(z.pos for z in zones))` instead of nearest single node / unsorted zones, plus shared padded `Surfaces` (`DEAD_END + CLUSTER_PAD=250`) across clustered off-path items (`trapped()` `t=125`: `811.71 ms`, `surfs=1` vs `5`; `t=126..132`: `1.09–1.33 ms`, `surfs=0`).
  - Verification: `162 passed` pytest, `Replay 32/32 cases, 4/4 controls, 0.265s`, `ruff check src tests` clean. No files in `checkpoints._CHECKED_BY`.
