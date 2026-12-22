# Stage-0 Heatmap: `AU-1C-1d`

- **Title:** ExtraDataObjects raw pointers & save serialization
- **Invariant Axes:** RAW_PTR_LIFETIME, TEARDOWN_ORDER, SAVELOAD_SYMMETRY
- **Source Files (2):** `src/TESShared/ExtraDataObjects.cpp`, `src/TESShared/ExtraDataObjects.h`
- **Raw-Pointer Anchors (`[P0-RAW-PTR-ANCHOR]`):** 0 of 18 raw fields
- **Heuristic Findings:** 1

## Active-Line Heuristic Hits
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ExtraDataObjects.cpp:305` — Stream/string write into buffer (string call); verify length clamp. | `strcpy(this->pLastSequenceName, apSequenceName);`

