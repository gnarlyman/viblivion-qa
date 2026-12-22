# Stage-0 Heatmap: `AU-1D-1`

- **Title:** Pilot B: OBSE co-save, mod table, arrays/strings & ephemeral refs
- **Invariant Axes:** OBSE_RUNTIME, SAVELOAD_SYMMETRY, BUFFER_ARITHMETIC, MOD_LIMITS, RAW_PTR_LIFETIME
- **Source Files (18):** `src/OBSE/ArrayVar.cpp`, `src/OBSE/ArrayVar.h`, `src/OBSE/EventManager.cpp`, `src/OBSE/EventManager.h`, `src/OBSE/ExpressionEvaluator.cpp`, `src/OBSE/ExpressionEvaluator.h`, `src/OBSE/FunctionScripts.cpp`, `src/OBSE/FunctionScripts.h`, `src/OBSE/InternalSerialization.cpp`, `src/OBSE/InternalSerialization.h`, `src/OBSE/InventoryReference.cpp`, `src/OBSE/InventoryReference.h`, `src/OBSE/ModTable.cpp`, `src/OBSE/ModTable.h`, `src/OBSE/Serialization.cpp`, `src/OBSE/Serialization.h`, `src/OBSE/StringVar.cpp`, `src/OBSE/StringVar.h`
- **Raw-Pointer Anchors (`[P0-RAW-PTR-ANCHOR]`):** 0 of 11 raw fields
- **Heuristic Findings:** 12

## Overlapping Open PRs
- `new-coke/viblivion#71`: Expanded plugin limit
- `new-coke/viblivion#144`: (Original Oblivion Bugs mixed with x64) Save corruption fixes

## Active-Line Heuristic Hits
- **`PTR_TRUNC_CAST`** `src/OBSE/ArrayVar.cpp:1621` — PTR_TRUNC_CAST | `*dest = (UInt32)(uintptr_t)arr;`
- **`PTR_TRUNC_CAST`** `src/OBSE/EventManager.cpp:443` — PTR_TRUNC_CAST | `if (setting && (UInt32)setting->GetEffectID() != (UInt32)(uintptr_t)arg1) {`
- **`FIXED_ARRAY_255_256`** `src/OBSE/ExpressionEvaluator.cpp:128` — Fixed 255/256-slot array; check mod/slot index bounds. | `char output[0x100];`
- **`UNCHECKED_READBUF_SIZE`** `src/OBSE/ExpressionEvaluator.cpp:411` — Stream/string write into buffer (string call); verify length clamp. | `strcpy(out, str);`
- **`RAW_WIN32_OR_POINTER_HASH_TRUNC`** `src/OBSE/FunctionScripts.cpp:541` — RAW_WIN32_OR_POINTER_HASH_TRUNC | `var->fValue = (SInt32)(intptr_t)m_args[i];`
- **`FIXED_ARRAY_255_256`** `src/OBSE/InternalSerialization.cpp:28` — Fixed 255/256-slot array; check mod/slot index bounds. | `static UInt8	s_preloadModRefIDs[0xFF];`
- **`UNCHECKED_READBUF_SIZE`** `src/OBSE/InternalSerialization.cpp:41` — Stream/string write into buffer (name); verify length clamp. | `intfc->ReadRecordData(&name, nameLen);`
- **`FIXED_ARRAY_255_256`** `src/OBSE/InternalSerialization.cpp:65` — Fixed 255/256-slot array; check mod/slot index bounds. | `char pluginName[0x100];`
- **`UNCHECKED_READBUF_SIZE`** `src/OBSE/InternalSerialization.cpp:68` — Stream/string write into buffer (pluginName); verify length clamp. | `savefile.ReadBuf(pluginName, nameLen);`
- **`UNSIGNED_REMAINING_SUB`** `src/OBSE/InternalSerialization.cpp:120` — Loop decrements `dataLen` without `dataLen >= step` underflow check. | `while (dataLen > 0) {`
- **`UINT16_CHUNK_LEN`** `src/OBSE/StringVar.cpp:47` — Narrowing cast to UInt16 on length/size/count; check >64KB overflow. | `return { multibyte_ptr.get(), (UInt16)multibyte_len };`
- **`UNCHECKED_READBUF_SIZE`** `src/OBSE/StringVar.cpp:375` — Stream/string write into buffer (buffer); verify length clamp. | `intfc->ReadRecordData(buffer, strLen);`

