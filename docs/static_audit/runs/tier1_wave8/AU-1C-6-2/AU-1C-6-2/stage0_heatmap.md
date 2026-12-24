# Stage-0 Heatmap: `AU-1C-6-2`

- **Title:** Remaining Oblivion/AI units (part 2/2)
- **Invariant Axes:** RAW_PTR_LIFETIME, TEARDOWN_ORDER, SAVELOAD_SYMMETRY, ITERATOR_INVALIDATION
- **Source Files (6):** `src/Oblivion/AI/SpectatorPackage.cpp`, `src/Oblivion/AI/SpectatorPackage.h`, `src/Oblivion/AI/TrespassPackage.cpp`, `src/Oblivion/AI/TrespassPackage.h`, `src/Oblivion/AI/bhkCharacterListenerArrow.cpp`, `src/Oblivion/AI/bhkCharacterListenerArrow.h`
- **Raw-Pointer Anchors (`[P0-RAW-PTR-ANCHOR]`):** 4 of 4 raw fields
- **Heuristic Findings:** 0

## `[P0-RAW-PTR-ANCHOR]` Raw Pointer Fields Without Cross-Sink Clears
- **`RAW_FORM_PTR_FIELD`** `SpectatorEventActor::pActor` (`src/Oblivion/AI/SpectatorPackage.h:21`) — `save_reads`: src/Oblivion/AI/SpectatorPackage.cpp:221 (SpectatorEvent::SaveGame); `tick_reads`: none; `sink_clears`: 0
- **`RAW_FORM_PTR_FIELD`** `SpectatorEvent::pLookatActor` (`src/Oblivion/AI/SpectatorPackage.h:80`) — `save_reads`: src/Oblivion/AI/SpectatorPackage.cpp:230 (SpectatorEvent::SaveGame), src/Oblivion/AI/SpectatorPackage.cpp:231 (SpectatorEvent::SaveGame); `tick_reads`: none; `sink_clears`: 0
- **`RAW_FORM_PTR_FIELD`** `TrespassPackage::pOwner` (`src/Oblivion/AI/TrespassPackage.h:57`) — `save_reads`: src/Oblivion/AI/TrespassPackage.cpp:88 (TrespassPackage::SaveGame), src/Oblivion/AI/TrespassPackage.cpp:89 (TrespassPackage::SaveGame); `tick_reads`: none; `sink_clears`: 0
- **`RAW_FORM_PTR_FIELD`** `TrespassPackage::pObjectOwned` (`src/Oblivion/AI/TrespassPackage.h:58`) — `save_reads`: src/Oblivion/AI/TrespassPackage.cpp:92 (TrespassPackage::SaveGame), src/Oblivion/AI/TrespassPackage.cpp:93 (TrespassPackage::SaveGame); `tick_reads`: none; `sink_clears`: 0

