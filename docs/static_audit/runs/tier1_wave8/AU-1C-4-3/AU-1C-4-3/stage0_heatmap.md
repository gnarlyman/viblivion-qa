# Stage-0 Heatmap: `AU-1C-4-3`

- **Title:** HighProcess & CombatController (part 3/4)
- **Invariant Axes:** RAW_PTR_LIFETIME, TEARDOWN_ORDER, SAVELOAD_SYMMETRY, ITERATOR_INVALIDATION
- **Source Files (1):** `src/Oblivion/AI/HighProcess.cpp`
- **Raw-Pointer Anchors (`[P0-RAW-PTR-ANCHOR]`):** 0 of 0 raw fields
- **Heuristic Findings:** 13

## Overlapping Open PRs
- `gnarlyman/viblivion#16`: Test: combine PR #113 (threaded rendering & bFSR), PR #115 (fixed-60Hz physics), and PR #139 (clock precision)
- `new-coke/viblivion#115`: Physics: decouple fixed-60Hz simulation, sub-tick look, and render interpolation

## Active-Line Heuristic Hits
- **`PTR_TRUNC_CAST`** `src/Oblivion/AI/HighProcess.cpp:5188` — PTR_TRUNC_CAST | `UInt32 packageHome = (UInt32)(uintptr_t)pPack;`
- **`UNLINK_BEFORE_CHILD_DTOR`** `src/Oblivion/AI/HighProcess.cpp:1840` — Registry/list unlink followed within 25 lines by `delete`; check scrub ordering. | `g_processManager.RemoveReference(pSendactor, pSendactor->GetCurrentProccesType());`
- **`UNLINK_BEFORE_CHILD_DTOR`** `src/Oblivion/AI/HighProcess.cpp:3972` — Registry/list unlink followed within 25 lines by `delete`; check scrub ordering. | `g_processManager.RemoveReference(pSendactor, pSendactor->GetCurrentProccesType());`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/HighProcess.cpp:4422` — Stream/string write into buffer (buffer); verify length clamp. | `sprintf(buffer, "'%s' :%s", apActor->GetFullName(), pResponse->GetText().String());`
- **`UINT16_CHUNK_LEN`** `src/Oblivion/AI/HighProcess.cpp:4558` — Narrowing cast to UInt16 on length/size/count; check >64KB overflow. | `if ((UInt16)isize)`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/HighProcess.cpp:8455` — Stream/string write into buffer (string); verify length clamp. | `sprintf(string, "%s is done with %s", apActor->GetFullName(), PackageTypeNames[pCurrentPackage->GetPackType()]);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/HighProcess.cpp:9523` — Stream/string write into buffer (string); verify length clamp. | `sprintf(string, "%s is wandering to object %s at x %.02f and y %.02f", apActor->GetFullName(),`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/HighProcess.cpp:9551` — Stream/string write into buffer (string); verify length clamp. | `sprintf(string, "%s is wandering to point x %.02f and y %.02f", apActor->GetFullName(), (double)pointB.x, (double)pointB`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/HighProcess.cpp:9750` — Stream/string write into buffer (string); verify length clamp. | `sprintf(string, "%s wants to talk to  %s ", apActor->GetFullName(), ptalkactor->GetFullName());`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/HighProcess.cpp:9893` — Stream/string write into buffer (string); verify length clamp. | `sprintf(string, "%s is wandering to object %s at x %.02f and y %.02f", apActor->GetFullName(),`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/HighProcess.cpp:9935` — Stream/string write into buffer (string); verify length clamp. | `sprintf(string, "%s is wandering to point x %.02f and y %.02f", apActor->GetFullName(), (double)pointB.x,`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/HighProcess.cpp:10947` — Stream/string write into buffer (string); verify length clamp. | `sprintf(string, "%s sees %s at %d ", apActor->GetFullName(), pTarget->GetFullName(),`
- **`SAVELOAD_QUARTET_ASYMMETRY`** `src/Oblivion/AI/HighProcess.cpp:1` — Check Save/Load quartet symmetry for MiddleHighProcess. | `MiddleHighProcess: found=['LoadGame', 'Revert'], missing=['GetSaveSize', 'InitLoadGame', 'SaveGame']`

