# Stage-0 Heatmap: `AU-1C-3-2`

- **Title:** PlayerCharacter state & save/load (part 2/2)
- **Invariant Axes:** RAW_PTR_LIFETIME, TEARDOWN_ORDER, SAVELOAD_SYMMETRY, ITERATOR_INVALIDATION
- **Source Files (1):** `src/Oblivion/AI/PlayerCharacter.h`
- **Raw-Pointer Anchors (`[P0-RAW-PTR-ANCHOR]`):** 0 of 10 raw fields
- **Heuristic Findings:** 1

## Overlapping Open PRs
- `gnarlyman/viblivion#16`: Test: combine PR #113 (threaded rendering & bFSR), PR #115 (fixed-60Hz physics), and PR #139 (clock precision)
- `new-coke/viblivion#115`: Physics: decouple fixed-60Hz simulation, sub-tick look, and render interpolation

## Active-Line Heuristic Hits
- **`FIXED_ARRAY_255_256`** `src/Oblivion/AI/PlayerCharacter.h:429` — Fixed 255/256-slot array; check mod/slot index bounds. | `char keyboardState [2][0x100];          // 18F4 current and previous frame. Name src: OR PDB`

