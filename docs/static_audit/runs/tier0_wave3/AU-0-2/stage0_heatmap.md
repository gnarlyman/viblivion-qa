# Stage-0 Heatmap: `AU-0-2`

- **Title:** Async IO & background task manager
- **Invariant Axes:** CONCURRENCY_LOCKFREE, RAW_PTR_LIFETIME, TEARDOWN_ORDER
- **Source Files (2):** `src/TESShared/IOManager.cpp`, `src/TESShared/IOManager.h`
- **Raw-Pointer Anchors (`[P0-RAW-PTR-ANCHOR]`):** 0 of 0 raw fields
- **Heuristic Findings:** 1

## Active-Line Heuristic Hits
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/IOManager.cpp:279` — Stream/string write into buffer (acMessage); verify length clamp. | `sprintf(acMessage, "Could not add new interface for thread %08X in ThreadSpecificInterfaceManager::AddInterface.  Max th`

