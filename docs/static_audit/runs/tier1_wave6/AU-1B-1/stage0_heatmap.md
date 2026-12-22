# Stage-0 Heatmap: `AU-1B-1`

- **Title:** InventoryChanges serialization & item ownership
- **Invariant Axes:** RAW_PTR_LIFETIME, SAVELOAD_SYMMETRY, TEARDOWN_ORDER, ITERATOR_INVALIDATION
- **Source Files (2):** `src/TESShared/InventoryChanges.cpp`, `src/TESShared/InventoryChanges.h`
- **Raw-Pointer Anchors (`[P0-RAW-PTR-ANCHOR]`):** 0 of 1 raw fields
- **Heuristic Findings:** 6

## Overlapping Open PRs
- `new-coke/viblivion#144`: (Original Oblivion Bugs mixed with x64) Save corruption fixes

## Active-Line Heuristic Hits
- **`UINT16_CHUNK_LEN`** `src/TESShared/InventoryChanges.cpp:2808` — Narrowing cast to UInt16 on length/size/count; check >64KB overflow. | `*pcount = (UInt16)icount;`
- **`LIST_WALK_REENTRANT_DISPATCH`** `src/TESShared/InventoryChanges.cpp:3802` — Container walk invokes potentially re-entrant mutation/callback. | `for (BSSimpleList<ExtraDataList*>* plistextra = pInventoryItem->pExtraObjectList; plistextra; plistextra = plistextra->m`
- **`LIST_WALK_REENTRANT_DISPATCH`** `src/TESShared/InventoryChanges.cpp:4142` — Container walk invokes potentially re-entrant mutation/callback. | `for (BSSimpleList<ContainerObject*>* pList = &GetOriginalContainer()->objectList; pList; pList = pList->m_pkNext)`
- **`LIST_WALK_REENTRANT_DISPATCH`** `src/TESShared/InventoryChanges.cpp:4153` — Container walk invokes potentially re-entrant mutation/callback. | `for (BSSimpleList<ItemChange*>* pListInv = pListofChanges; pListInv; pListInv = pListInv->m_pkNext)`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/InventoryChanges.cpp:5300` — Stream/string write into buffer (message); verify length clamp. | `sprintf(message, "%s", sQuickKeyCantEquipBound.uValue.str);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/InventoryChanges.cpp:7484` — Stream/string write into buffer (icon); verify length clamp. | `sprintf(icon, "%s\\%s", "Icons", TESTexture::GetTextureName(pObj, pPlayer));`

