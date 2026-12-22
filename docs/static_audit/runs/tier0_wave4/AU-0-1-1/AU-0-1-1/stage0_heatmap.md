# Stage-0 Heatmap: `AU-0-1-1`

- **Title:** Lock-free containers & model/tree/lip maps (part 1/2)
- **Invariant Axes:** CONCURRENCY_LOCKFREE, RAW_PTR_LIFETIME
- **Source Files (3):** `src/Oblivion/AI/LipSyncBackgroundManager.cpp`, `src/Oblivion/AI/LipSyncBackgroundManager.h`, `src/TESShared/ModelLoader.cpp`
- **Raw-Pointer Anchors (`[P0-RAW-PTR-ANCHOR]`):** 1 of 1 raw fields
- **Heuristic Findings:** 47

## Overlapping Open PRs
- `gnarlyman/viblivion#42`: RefMap: port TaskMap x64 lock-free deletion fix (9147eb3)
- `new-coke/viblivion#105`: Distant detail: far full-detail cell ring, far grass, longer fades

## `[P0-RAW-PTR-ANCHOR]` Raw Pointer Fields Without Cross-Sink Clears
- **`RAW_FORM_PTR_FIELD`** `LipTask::pActor` (`src/Oblivion/AI/LipSyncBackgroundManager.h:72`) — `save_reads`: none; `tick_reads`: src/Oblivion/AI/LipSyncBackgroundManager.cpp:295 (LipTask::Finish), src/Oblivion/AI/LipSyncBackgroundManager.cpp:297 (LipTask::Finish); `sink_clears`: 0

## Active-Line Heuristic Hits
- **`PTR_TRUNC_CAST`** `src/Oblivion/AI/LipSyncBackgroundManager.cpp:398` — PTR_TRUNC_CAST | `return (UInt32)(uintptr_t)aKey % iNumBuckets;`
- **`PTR_TRUNC_CAST`** `src/Oblivion/AI/LipSyncBackgroundManager.cpp:416` — PTR_TRUNC_CAST | `return (UInt32)(uintptr_t)aKey1 >= (UInt32)(uintptr_t)aKey2;`
- **`PTR_TRUNC_CAST`** `src/TESShared/ModelLoader.cpp:4070` — PTR_TRUNC_CAST | `sprintf(apDescription, "Queued helmet for biped anim %08X", (UInt32)(uintptr_t)pBipedAnim);`
- **`PTR_TRUNC_CAST`** `src/TESShared/ModelLoader.cpp:4123` — PTR_TRUNC_CAST | `return (UInt32)(uintptr_t)aKey % iNumBuckets;`
- **`STATIC_NIPTR_ARRAY`** `src/TESShared/ModelLoader.cpp:3219` — Static smart pointer; check CRT atexit vs pool shutdown order. | `static NiPointer<QueuedFile> empty;`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:3617` — Stream/string write into buffer (pfileName); verify length clamp. | `strcpy(pfileName, apModel->GetModel());`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:3623` — Stream/string write into buffer (ppath); verify length clamp. | `strcpy(ppath, "Data\\");`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:3625` — Stream/string write into buffer (ppath); verify length clamp. | `strcat(ppath, "Meshes\\");`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:3626` — Stream/string write into buffer (pfileName); verify length clamp. | `strcat(ppath, pfileName);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:3628` — Stream/string write into buffer (string call); verify length clamp. | `strcpy(plastSlash, "\\Idle.KF");`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:3632` — Stream/string write into buffer (string call); verify length clamp. | `strcpy(plastSlash, "\\Death.KF");`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:3658` — Stream/string write into buffer (string call); verify length clamp. | `strcpy(ptmpFilename, pfilename);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:3661` — Stream/string write into buffer (ppath); verify length clamp. | `strcpy(ppath, apModel->GetModel());`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:3664` — Stream/string write into buffer (string call); verify length clamp. | `strcpy(plastSlash, "\\SpecialAnims\\");`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:3762` — Stream/string write into buffer (string call); verify length clamp. | `sprintf(apDescription, "Queued %s %s with file entry offset %i and size %i", apFileEntryTypeDescription, pFileName,`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:3765` — Stream/string write into buffer (string call); verify length clamp. | `sprintf(apDescription, "Queued %s with file entry offset %i and size %i", apFileEntryTypeDescription,`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:3768` — Stream/string write into buffer (string call); verify length clamp. | `sprintf(apDescription, "Queued %s %s", apFileEntryTypeDescription, pFileName);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:3775` — Stream/string write into buffer (string call); verify length clamp. | `strcat(apDescription, "\n * ");`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:3776` — Stream/string write into buffer (pdescription); verify length clamp. | `strcat(apDescription, pdescription);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:3912` — Stream/string write into buffer (string call); verify length clamp. | `sprintf(apDescription, "Queued head for NPC %s", pNPC->GetFullName());`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:4070` — Stream/string write into buffer (string call); verify length clamp. | `sprintf(apDescription, "Queued helmet for biped anim %08X", (UInt32)(uintptr_t)pBipedAnim);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:4528` — Stream/string write into buffer (pbasefilename); verify length clamp. | `strcpy(pbasefilename, pTree->GetDefaultPath());`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:4529` — Stream/string write into buffer (pbasefilename); verify length clamp. | `strcat(pbasefilename, pTree->GetTextureName());`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:4642` — Stream/string write into buffer (string call); verify length clamp. | `strcpy(pkeyCopy, apKey);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:4932` — Stream/string write into buffer (ppath); verify length clamp. | `strcpy(ppath, apModel->GetModel());`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:4984` — Stream/string write into buffer (pfullName); verify length clamp. | `strcpy(pfullName, apBasePath);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:4985` — Stream/string write into buffer (pfileName); verify length clamp. | `strcat(pfullName, pfileName);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:5014` — Stream/string write into buffer (string call); verify length clamp. | `strcpy((char*)this->pFilename, apFilename);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:5061` — Stream/string write into buffer (pmessage); verify length clamp. | `strcpy(pmessage, "BASE ");`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:5062` — Stream/string write into buffer (pmessage); verify length clamp. | `strcat(pmessage, apFilename);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:5098` — Stream/string write into buffer (string call); verify length clamp. | `strcpy(apStandardizedFileName, "Trees");`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:5099` — Stream/string write into buffer (string call); verify length clamp. | `strcat(apStandardizedFileName, apFileName);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:5103` — Stream/string write into buffer (string call); verify length clamp. | `strcpy(apStandardizedFileName, "Meshes\\");`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:5104` — Stream/string write into buffer (string call); verify length clamp. | `strcat(apStandardizedFileName, apFileName);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:5107` — Stream/string write into buffer (string call); verify length clamp. | `strcpy(apStandardizedFileName, apFileName);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:5125` — Stream/string write into buffer (string call); verify length clamp. | `strcpy((char*)this->pFilename, apFilename);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:5682` — Stream/string write into buffer (pfullName); verify length clamp. | `strcpy(pfullName, apBasePath);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:5683` — Stream/string write into buffer (pfileName); verify length clamp. | `strcat(pfullName, pfileName);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:5709` — Stream/string write into buffer (pfilename); verify length clamp. | `strcpy(ptmpFilename, pfilename);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:5714` — Stream/string write into buffer (searchName); verify length clamp. | `strcpy(searchName, XENON_DATA_ROOT "Data\\Meshes\\");`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:5715` — Stream/string write into buffer (searchName); verify length clamp. | `strcat(searchName, apBaseFilename);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:5719` — Stream/string write into buffer (string call); verify length clamp. | `strcpy(pslash, "\\*.KF");`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:6070` — Stream/string write into buffer (acBuf); verify length clamp. | `sprintf(acBuf, "Queued IO Task Count: %d", pIOManager->GetCount());`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:6073` — Stream/string write into buffer (acBuf); verify length clamp. | `sprintf(acBuf, "Queued Reference Count: %d", pQueuedReferencesMap->GetCount());`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:6076` — Stream/string write into buffer (acBuf); verify length clamp. | `sprintf(acBuf, "Total BSTask Count: %d", iTotalBSTaskCount);`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:6086` — Stream/string write into buffer (acBuf); verify length clamp. | `sprintf(acBuf, "Priority %i - Textures: %3i Meshes: %3i Misc: %3i", i, pIOManager->GetBucketCount(i * 3), pIOManager->Ge`
- **`UNCHECKED_READBUF_SIZE`** `src/TESShared/ModelLoader.cpp:6159` — Stream/string write into buffer (pfilename); verify length clamp. | `strcpy((char*)pfilename, apFilename);`

