# Stage-0 Heatmap: `AU-1C-5-1`

- **Title:** MiddleHigh/Low/BaseProcess & ProcessLists (part 1/3)
- **Invariant Axes:** RAW_PTR_LIFETIME, TEARDOWN_ORDER, SAVELOAD_SYMMETRY, ITERATOR_INVALIDATION
- **Source Files (4):** `src/Oblivion/AI/BaseProcess.cpp`, `src/Oblivion/AI/BaseProcess.h`, `src/Oblivion/AI/LowProcess.cpp`, `src/Oblivion/AI/LowProcess.h`
- **Raw-Pointer Anchors (`[P0-RAW-PTR-ANCHOR]`):** 0 of 5 raw fields
- **Heuristic Findings:** 4

## Active-Line Heuristic Hits
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/LowProcess.cpp:3580` — Stream/string write into buffer (string); verify length clamp. | `sprintf(string, "%s is sleeping with %s", apActor->GetFullName(), packageName);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/LowProcess.cpp:3588` — Stream/string write into buffer (string); verify length clamp. | `sprintf(string, "%s is eating with %s", apActor->GetFullName(), packageName);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/LowProcess.cpp:3665` — Stream/string write into buffer (string); verify length clamp. | `sprintf(string, "%s is done with %s", apActor->GetFullName(), packageName);`
- **`SAVELOAD_QUARTET_ASYMMETRY`** `src/Oblivion/AI/LowProcess.cpp:1` — Check Save/Load quartet symmetry for BaseProcess. | `BaseProcess: found=['InitLoadGame', 'Revert'], missing=['GetSaveSize', 'LoadGame', 'SaveGame']`

