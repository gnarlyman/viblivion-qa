# Stage-0 Heatmap: `AU-1B-2`

- **Title:** TESObjectREFR lifecycle & teardown
- **Invariant Axes:** RAW_PTR_LIFETIME, SAVELOAD_SYMMETRY, TEARDOWN_ORDER, ITERATOR_INVALIDATION
- **Source Files (2):** `src/TESShared/TESObjectREFR.cpp`, `src/TESShared/TESObjectREFR.h`
- **Raw-Pointer Anchors (`[P0-RAW-PTR-ANCHOR]`):** 0 of 3 raw fields
- **Heuristic Findings:** 29

## Overlapping Open PRs
- `gnarlyman/viblivion#15`: TESShared: fix the crash on quit from a reference deleted twice at teardown
- `new-coke/viblivion#71`: Expanded plugin limit

## Active-Line Heuristic Hits
- **`UINT16_CHUNK_LEN`** `src/TESShared/TESObjectREFR.cpp:2699` — Narrowing cast to UInt16 on length/size/count; check >64KB overflow. | `return (UInt16)isize;`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectREFR.cpp:3283` — Stream/string write into buffer (string call); verify length clamp. | `sprintf(message, "%.2f", newscale);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectREFR.cpp:4439` — Stream/string write into buffer (horseString); verify length clamp. | `strcpy(horseString, apSearch);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectREFR.cpp:4446` — Stream/string write into buffer (horseString); verify length clamp. | `strcpy(horseString, apSearch);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectREFR.cpp:4548` — Stream/string write into buffer (pbasestring); verify length clamp. | `sprintf(pbasestring, " to %s form '%s' (%08X)", TESForm::GetFormTypeString(pbase->GetFormType()),`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectREFR.cpp:4558` — Stream/string write into buffer (pworldstring); verify length clamp. | `sprintf(pworldstring, " in WorldSpace '%s' (%08X)", pworld->GetFormEditorID(), pworld->GetFormID());`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectREFR.cpp:4565` — Stream/string write into buffer (pcellstring); verify length clamp. | `{ UInt32 uiID = pOwnCell->GetFormID(); sprintf(pcellstring, " in Cell '%s' (%08X)", pOwnCell->GetFormEditorID(), uiID); `
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectREFR.cpp:4568` — Stream/string write into buffer (pcellstring); verify length clamp. | `sprintf(pcellstring, " in Cell '%s' (%08X) (%i, %i)", pOwnCell->GetFormEditorID(), pOwnCell->GetFormID(),`
- **`UINT16_CHUNK_LEN`** `src/TESShared/TESObjectREFR.cpp:4618` — Narrowing cast to UInt16 on length/size/count; check >64KB overflow. | `if ((UInt16)isize)`
- **`UINT16_CHUNK_LEN`** `src/TESShared/TESObjectREFR.cpp:4626` — Narrowing cast to UInt16 on length/size/count; check >64KB overflow. | `if ((UInt16)isize)`
- **`UNLINK_BEFORE_CHILD_DTOR`** `src/TESShared/TESObjectREFR.cpp:4999` — Registry/list unlink followed within 25 lines by `delete`; check scrub ordering. | `g_processManager.RemoveReference(pMobile, pMobile->GetCurrentProccesType());`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectREFR.cpp:6543` — Stream/string write into buffer (path); verify length clamp. | `strcpy(path, "Data\\");`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectREFR.cpp:6544` — Stream/string write into buffer (path); verify length clamp. | `strcat(path, "Meshes");`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectREFR.cpp:6545` — Stream/string write into buffer (path); verify length clamp. | `strcat(path, "\\");`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectREFR.cpp:6546` — Stream/string write into buffer (path); verify length clamp. | `strcat(path, TESModel::GetModel(GetObjectReference()));`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectREFR.cpp:6548` — Stream/string write into buffer (string call); verify length clamp. | `strcpy(pslash, "\\Idle.KF");`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectREFR.cpp:6550` — Stream/string write into buffer (string call); verify length clamp. | `strcpy(pslash, "\\Death.KF");`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectREFR.cpp:6560` — Stream/string write into buffer (path); verify length clamp. | `strcpy(path, creature->GetModel());`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectREFR.cpp:6592` — Stream/string write into buffer (path); verify length clamp. | `strcpy(path, "Data\\");`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectREFR.cpp:6593` — Stream/string write into buffer (path); verify length clamp. | `strcat(path, "Meshes");`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectREFR.cpp:6594` — Stream/string write into buffer (path); verify length clamp. | `strcat(path, "\\");`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectREFR.cpp:6595` — Stream/string write into buffer (path); verify length clamp. | `strcat(path, TESModel::GetModel(GetObjectReference()));`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectREFR.cpp:6597` — Stream/string write into buffer (string call); verify length clamp. | `strcpy(pslash, "\\Idle.KF");`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectREFR.cpp:6599` — Stream/string write into buffer (string call); verify length clamp. | `strcpy(pslash, "\\Death.KF");`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectREFR.cpp:6609` — Stream/string write into buffer (path); verify length clamp. | `strcpy(path, ((TESActorBase*)pBase)->GetModel());`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectREFR.cpp:7305` — Stream/string write into buffer (pname); verify length clamp. | `strcpy(pname, animGroupInfo[egroup].pName);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectREFR.cpp:7584` — Stream/string write into buffer (pfullPathFilename); verify length clamp. | `strcpy(pfullPathFilename, pcreature->GetModel());`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectREFR.cpp:7586` — Stream/string write into buffer (string call); verify length clamp. | `strcpy(pslash + 1, pcreatureFileList->m_item);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/TESObjectREFR.cpp:7798` — Stream/string write into buffer (tempString); verify length clamp. | `sprintf(tempString, "'%s' activated %s '%s'", TESFullName::GetFullName(apActionRef->GetObjectReference()), GetObjectRefe`

