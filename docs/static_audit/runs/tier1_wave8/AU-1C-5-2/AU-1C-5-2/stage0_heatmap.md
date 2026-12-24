# Stage-0 Heatmap: `AU-1C-5-2`

- **Title:** MiddleHigh/Low/BaseProcess & ProcessLists (part 2/3)
- **Invariant Axes:** RAW_PTR_LIFETIME, TEARDOWN_ORDER, SAVELOAD_SYMMETRY, ITERATOR_INVALIDATION
- **Source Files (4):** `src/Oblivion/AI/MiddleHighProcess.cpp`, `src/Oblivion/AI/MiddleHighProcess.h`, `src/Oblivion/AI/MiddleLowProcess.cpp`, `src/Oblivion/AI/MiddleLowProcess.h`
- **Raw-Pointer Anchors (`[P0-RAW-PTR-ANCHOR]`):** 9 of 10 raw fields
- **Heuristic Findings:** 7

## Overlapping Open PRs
- `gnarlyman/viblivion#16`: Test: combine PR #113 (threaded rendering & bFSR), PR #115 (fixed-60Hz physics), and PR #139 (clock precision)

## `[P0-RAW-PTR-ANCHOR]` Raw Pointer Fields Without Cross-Sink Clears
- **`RAW_FORM_PTR_FIELD`** `MiddleHighProcess::pWeaponBone` (`src/Oblivion/AI/MiddleHighProcess.h:633`) — `save_reads`: none; `tick_reads`: src/Oblivion/AI/MiddleHighProcess.cpp:1352 (MiddleHighProcess::ForceBoneScale), src/Oblivion/AI/MiddleHighProcess.cpp:1353 (MiddleHighProcess::ForceBoneScale); `sink_clears`: 0
- **`RAW_FORM_PTR_FIELD`** `MiddleHighProcess::pTorchBone` (`src/Oblivion/AI/MiddleHighProcess.h:634`) — `save_reads`: none; `tick_reads`: src/Oblivion/AI/MiddleHighProcess.cpp:1354 (MiddleHighProcess::ForceBoneScale), src/Oblivion/AI/MiddleHighProcess.cpp:1355 (MiddleHighProcess::ForceBoneScale); `sink_clears`: 0
- **`RAW_FORM_PTR_FIELD`** `MiddleHighProcess::pShieldBone` (`src/Oblivion/AI/MiddleHighProcess.h:635`) — `save_reads`: none; `tick_reads`: src/Oblivion/AI/MiddleHighProcess.cpp:1356 (MiddleHighProcess::ForceBoneScale), src/Oblivion/AI/MiddleHighProcess.cpp:1357 (MiddleHighProcess::ForceBoneScale); `sink_clears`: 0
- **`RAW_FORM_PTR_FIELD`** `MiddleHighProcess::pSheathedWeaponBone` (`src/Oblivion/AI/MiddleHighProcess.h:636`) — `save_reads`: none; `tick_reads`: src/Oblivion/AI/MiddleHighProcess.cpp:1358 (MiddleHighProcess::ForceBoneScale), src/Oblivion/AI/MiddleHighProcess.cpp:1359 (MiddleHighProcess::ForceBoneScale); `sink_clears`: 0
- **`RAW_FORM_PTR_FIELD`** `MiddleHighProcess::pQuiverBone` (`src/Oblivion/AI/MiddleHighProcess.h:637`) — `save_reads`: none; `tick_reads`: src/Oblivion/AI/MiddleHighProcess.cpp:1360 (MiddleHighProcess::ForceBoneScale), src/Oblivion/AI/MiddleHighProcess.cpp:1361 (MiddleHighProcess::ForceBoneScale); `sink_clears`: 0
- **`RAW_FORM_PTR_FIELD`** `MiddleHighProcess::pArrowBone` (`src/Oblivion/AI/MiddleHighProcess.h:638`) — `save_reads`: none; `tick_reads`: src/Oblivion/AI/MiddleHighProcess.cpp:1362 (MiddleHighProcess::ForceBoneScale), src/Oblivion/AI/MiddleHighProcess.cpp:1363 (MiddleHighProcess::ForceBoneScale); `sink_clears`: 0
- **`RAW_FORM_PTR_FIELD`** `MiddleHighProcess::pCurrentFurniture` (`src/Oblivion/AI/MiddleHighProcess.h:650`) — `save_reads`: src/Oblivion/AI/MiddleHighProcess.cpp:1915 (MiddleHighProcess::SaveGame), src/Oblivion/AI/MiddleHighProcess.cpp:1916 (MiddleHighProcess::SaveGame); `tick_reads`: src/Oblivion/AI/MiddleHighProcess.cpp:697 (MiddleHighProcess::LoadDynamicIdle), src/Oblivion/AI/MiddleHighProcess.cpp:826 (MiddleHighProcess::ProcessSleep); `sink_clears`: 0
- **`RAW_FORM_PTR_FIELD`** `MiddleHighProcess::pCommandingActor` (`src/Oblivion/AI/MiddleHighProcess.h:660`) — `save_reads`: src/Oblivion/AI/MiddleHighProcess.cpp:1904 (MiddleHighProcess::SaveGame), src/Oblivion/AI/MiddleHighProcess.cpp:1905 (MiddleHighProcess::SaveGame); `tick_reads`: src/Oblivion/AI/MiddleHighProcess.cpp:4695 (MiddleHighProcess::FinishInitLoadGame); `sink_clears`: 0
- **`RAW_FORM_PTR_FIELD`** `MiddleHighProcess::pDesiredTarget` (`src/Oblivion/AI/MiddleHighProcess.h:690`) — `save_reads`: src/Oblivion/AI/MiddleHighProcess.cpp:1932 (MiddleHighProcess::SaveGame), src/Oblivion/AI/MiddleHighProcess.cpp:1933 (MiddleHighProcess::SaveGame); `tick_reads`: none; `sink_clears`: 0

## Active-Line Heuristic Hits
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/MiddleHighProcess.cpp:5293` — Stream/string write into buffer (string); verify length clamp. | `sprintf(string, "%s is sleeping ", apActor->GetFullName(), PackageTypeNames[(SInt8)this->pCurrentPackage->GetPackType()]`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/MiddleHighProcess.cpp:5337` — Stream/string write into buffer (stringBuffer); verify length clamp. | `sprintf(stringBuffer, "%s is done with %s", apActor->GetFullName(), PackageTypeNames[(SInt8)pCurrentPackage->GetPackType`
- **`SAVELOAD_QUARTET_ASYMMETRY`** `src/Oblivion/AI/MiddleHighProcess.cpp:1` — Check Save/Load quartet symmetry for MiddleLowProcess. | `MiddleLowProcess: found=['Revert', 'SaveGame'], missing=['GetSaveSize', 'InitLoadGame', 'LoadGame']`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/MiddleLowProcess.cpp:393` — Stream/string write into buffer (string); verify length clamp. | `sprintf(string, "%s is sleeping with %s", apActor->GetFullName(), packageName);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/MiddleLowProcess.cpp:401` — Stream/string write into buffer (string); verify length clamp. | `sprintf(string, "%s is eating with %s", apActor->GetFullName(), packageName);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/MiddleLowProcess.cpp:463` — Stream/string write into buffer (string); verify length clamp. | `sprintf(string, "%s is done with %s", apActor->GetFullName(), packageName);`
- **`SAVELOAD_QUARTET_ASYMMETRY`** `src/Oblivion/AI/MiddleLowProcess.cpp:1` — Check Save/Load quartet symmetry for MiddleLowProcess. | `MiddleLowProcess: found=['GetSaveSize', 'LoadGame', 'Revert', 'SaveGame'], missing=['InitLoadGame']`

