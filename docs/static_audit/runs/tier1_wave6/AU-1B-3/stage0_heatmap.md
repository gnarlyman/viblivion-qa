# Stage-0 Heatmap: `AU-1B-3`

- **Title:** TESObjectCELL unload/respawn & refs
- **Invariant Axes:** RAW_PTR_LIFETIME, SAVELOAD_SYMMETRY, TEARDOWN_ORDER, ITERATOR_INVALIDATION
- **Source Files (2):** `src/TESShared/TESObjectCELL.cpp`, `src/TESShared/TESObjectCELL.h`
- **Raw-Pointer Anchors (`[P0-RAW-PTR-ANCHOR]`):** 0 of 0 raw fields
- **Heuristic Findings:** 7

## Overlapping Open PRs
- `gnarlyman/viblivion#15`: TESShared: fix the crash on quit from a reference deleted twice at teardown
- `new-coke/viblivion#71`: Expanded plugin limit
- `new-coke/viblivion#105`: Distant detail: far full-detail cell ring, far grass, longer fades

## Active-Line Heuristic Hits
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectCELL.cpp:3986` — Stream/string write into buffer (acBuffer); verify length clamp. | `strcat(acBuffer, "\\");`
- **`LIST_WALK_REENTRANT_DISPATCH`** `src/TESShared/TESObjectCELL.cpp:4320` — Container walk invokes potentially re-entrant mutation/callback. | `for (BSSimpleList<TESObjectREFR*>* plist = &listReferences; plist; plist = plist->m_pkNext)`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectCELL.cpp:6196` — Stream/string write into buffer (ptempString); verify length clamp. | `strcpy(ptempString, "Textures");`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectCELL.cpp:6197` — Stream/string write into buffer (ptempString); verify length clamp. | `strcat(ptempString, "\\");`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectCELL.cpp:6198` — Stream/string write into buffer (ptempString); verify length clamp. | `strcat(ptempString, apTextureFile);`
- **`SAVELOAD_QUARTET_ASYMMETRY`** `src/TESShared/TESObjectCELL.cpp:1` — Check Save/Load quartet symmetry for TESForm. | `TESForm: found=['LoadGame', 'SaveGame'], missing=['GetSaveSize', 'InitLoadGame']`
- **`STATIC_NIPTR_ARRAY`** `src/TESShared/TESObjectCELL.h:998` — Static smart pointer; check CRT atexit vs pool shutdown order. | `static NiPointer<bhkWorldM> spExteriorWorld;`

