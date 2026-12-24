# Stage-0 Heatmap: `AU-1C-5-3`

- **Title:** MiddleHigh/Low/BaseProcess & ProcessLists (part 3/3)
- **Invariant Axes:** RAW_PTR_LIFETIME, TEARDOWN_ORDER, SAVELOAD_SYMMETRY, ITERATOR_INVALIDATION
- **Source Files (2):** `src/Oblivion/AI/ProcessLists.cpp`, `src/Oblivion/AI/ProcessLists.h`
- **Raw-Pointer Anchors (`[P0-RAW-PTR-ANCHOR]`):** 0 of 1 raw fields
- **Heuristic Findings:** 8

## Overlapping Open PRs
- `gnarlyman/viblivion#16`: Test: combine PR #113 (threaded rendering & bFSR), PR #115 (fixed-60Hz physics), and PR #139 (clock precision)
- `new-coke/viblivion#115`: Physics: decouple fixed-60Hz simulation, sub-tick look, and render interpolation

## Active-Line Heuristic Hits
- **`UNLINK_BEFORE_CHILD_DTOR`** `src/Oblivion/AI/ProcessLists.cpp:337` — Registry/list unlink followed within 25 lines by `delete`; check scrub ordering. | `pLowList->RemoveReference(pActor, 0);`
- **`UNLINK_BEFORE_CHILD_DTOR`** `src/Oblivion/AI/ProcessLists.cpp:358` — Registry/list unlink followed within 25 lines by `delete`; check scrub ordering. | `pLowList->RemoveReference(pIter->m_item, 0);`
- **`UNLINK_BEFORE_CHILD_DTOR`** `src/Oblivion/AI/ProcessLists.cpp:462` — Registry/list unlink followed within 25 lines by `delete`; check scrub ordering. | `pLowList->RemoveReference(plisttemp->m_item, 0);`
- **`UNLINK_BEFORE_CHILD_DTOR`** `src/Oblivion/AI/ProcessLists.cpp:556` — Registry/list unlink followed within 25 lines by `delete`; check scrub ordering. | `pList->RemoveReference(pItem, 0);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/ProcessLists.cpp:938` — Stream/string write into buffer (acBuffer); verify length clamp. | `sprintf(acBuffer, "%s detects the player ", pActor->GetFullName());`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/ProcessLists.cpp:946` — Stream/string write into buffer (acBuffer); verify length clamp. | `sprintf(acBuffer, "%s detects the player ", pActor->GetFullName());`
- **`UINT16_CHUNK_LEN`** `src/Oblivion/AI/ProcessLists.cpp:1652` — Narrowing cast to UInt16 on length/size/count; check >64KB overflow. | `*pcount = (UInt16)icount;`
- **`UINT16_CHUNK_LEN`** `src/Oblivion/AI/ProcessLists.cpp:2515` — Narrowing cast to UInt16 on length/size/count; check >64KB overflow. | `*pcount = (UInt16)icount;`

