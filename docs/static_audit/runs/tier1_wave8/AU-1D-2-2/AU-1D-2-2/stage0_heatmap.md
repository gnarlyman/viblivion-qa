# Stage-0 Heatmap: `AU-1D-2-2`

- **Title:** Remaining OBSE core (non-Commands) (part 2/2)
- **Invariant Axes:** OBSE_RUNTIME, RAW_PTR_LIFETIME, X64_PORT_ABI, BUFFER_ARITHMETIC
- **Source Files (29):** `src/OBSE/ScriptTokens.cpp`, `src/OBSE/ScriptTokens.h`, `src/OBSE/ScriptUtils.cpp`, `src/OBSE/ScriptUtils.h`, `src/OBSE/Settings.cpp`, `src/OBSE/Settings.h`, `src/OBSE/ThreadLocal.cpp`, `src/OBSE/ThreadLocal.h`, `src/OBSE/Utilities.cpp`, `src/OBSE/Utilities.h`, `src/OBSE/VarMap.h`, `src/OBSE/common/ICriticalSection.h`, `src/OBSE/common/IDataStream.cpp`, `src/OBSE/common/IDataStream.h`, `src/OBSE/common/IDebugLog.cpp`, `src/OBSE/common/IDebugLog.h`, `src/OBSE/common/IDirectoryIterator.cpp`, `src/OBSE/common/IDirectoryIterator.h`, `src/OBSE/common/IErrors.cpp`, `src/OBSE/common/IErrors.h`, `src/OBSE/common/IFileStream.cpp`, `src/OBSE/common/IFileStream.h`, `src/OBSE/common/IPrefix.h`, `src/OBSE/common/ISingleton.h`, `src/OBSE/common/ITypes.cpp`, `src/OBSE/common/ITypes.h`, `src/OBSE/obse.cpp`, `src/OBSE/obse_prefix.h`, `src/OBSE/obse_version.h`
- **Raw-Pointer Anchors (`[P0-RAW-PTR-ANCHOR]`):** 0 of 0 raw fields
- **Heuristic Findings:** 4

## Overlapping Open PRs
- `new-coke/viblivion#71`: Expanded plugin limit
- `new-coke/viblivion#144`: (Original Oblivion Bugs mixed with x64) Save corruption fixes

## Active-Line Heuristic Hits
- **`FIXED_ARRAY_255_256`** `src/OBSE/Utilities.cpp:62` — Fixed 255/256-slot array; check mod/slot index bounds. | `static thread_local char s_acName[256];`
- **`UNSIGNED_REMAINING_SUB`** `src/OBSE/common/IDataStream.cpp:350` — Loop decrements `remain` without `remain >= step` underflow check. | `while(remain > 0)`
- **`UNSIGNED_REMAINING_SUB`** `src/OBSE/common/IDataStream.cpp:377` — Loop decrements `remain` without `remain >= step` underflow check. | `while(remain > 0)`
- **`SAVELOAD_QUARTET_ASYMMETRY`** `src/OBSE/obse.cpp:1` — Check Save/Load quartet symmetry for OBSEHooks. | `OBSEHooks: found=['LoadGame', 'SaveGame'], missing=['GetSaveSize', 'InitLoadGame']`

