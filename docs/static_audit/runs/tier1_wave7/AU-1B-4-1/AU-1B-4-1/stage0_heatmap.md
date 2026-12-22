# Stage-0 Heatmap: `AU-1B-4-1`

- **Title:** TES world state, TESForm & Package (part 1/2)
- **Invariant Axes:** RAW_PTR_LIFETIME, SAVELOAD_SYMMETRY, TEARDOWN_ORDER, ITERATOR_INVALIDATION
- **Source Files (4):** `src/TESShared/Package.cpp`, `src/TESShared/Package.h`, `src/TESShared/TES.cpp`, `src/TESShared/TES.h`
- **Raw-Pointer Anchors (`[P0-RAW-PTR-ANCHOR]`):** 0 of 2 raw fields
- **Heuristic Findings:** 12

## Overlapping Open PRs
- `new-coke/viblivion#105`: Distant detail: far full-detail cell ring, far grass, longer fades

## Active-Line Heuristic Hits
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/Package.cpp:1719` — Stream/string write into buffer (message); verify length clamp. | `sprintf(message, "radius %.02f distance %.02f", iRadius, kDelta.Length());`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/Package.cpp:1857` — Stream/string write into buffer (message); verify length clamp. | `sprintf(message, "Package '%s' is not a valid package because it is missing necessary Target Or Location Info.", GetForm`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TES.cpp:1001` — Stream/string write into buffer (texname); verify length clamp. | `sprintf(texname, "%s\\%s\\%s", "Data", "Textures", sBloodTextureDefault.uValue.str);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TES.cpp:1006` — Stream/string write into buffer (texname); verify length clamp. | `sprintf(texname, "%s\\%s\\%s", "Data", "Textures", sBloodTextureExtra1.uValue.str);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TES.cpp:1011` — Stream/string write into buffer (texname); verify length clamp. | `sprintf(texname, "%s\\%s\\%s", "Data", "Textures", sBloodTextureExtra2.uValue.str);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TES.cpp:1762` — Stream/string write into buffer (pfileName); verify length clamp. | `strcpy(pfileName, apFileName);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TES.cpp:1763` — Stream/string write into buffer (pfileName); verify length clamp. | `strcat(pfileName, ".hkx");`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TES.cpp:3216` — Stream/string write into buffer (pmessage); verify length clamp. | `sprintf(pmessage, "Loading cell...%s (%i, %i) (%08X)", "", pcell->GetDataX(), pcell->GetDataY(), pcell->GetFormID());`
- **`LIST_WALK_REENTRANT_DISPATCH`** `src/TESShared/TES.cpp:3576` — Container walk invokes potentially re-entrant mutation/callback. | `for (BSSimpleList<TESQuest*>* pQuestList = pDataHandler->GetQuestList(); pQuestList; )`
- **`LIST_WALK_REENTRANT_DISPATCH`** `src/TESShared/TES.cpp:3607` — Container walk invokes potentially re-entrant mutation/callback. | `for (BSSimpleList<TESObjectREFR*>* ptempList = plist; ptempList; ptempList = ptempList->m_pkNext)`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TES.cpp:4512` — Stream/string write into buffer (text); verify length clamp. | `sprintf(text, "RBs = %d, Phantoms = %d\r\n", physSys->getRigidBodies().getSize(),`
- **`SAVELOAD_QUARTET_ASYMMETRY`** `src/TESShared/TES.cpp:1` — Check Save/Load quartet symmetry for TES. | `TES: found=['GetSaveSize', 'LoadGame', 'Revert', 'SaveGame'], missing=['InitLoadGame']`

