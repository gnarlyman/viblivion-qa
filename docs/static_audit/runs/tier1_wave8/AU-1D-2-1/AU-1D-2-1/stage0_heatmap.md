# Stage-0 Heatmap: `AU-1D-2-1`

- **Title:** Remaining OBSE core (non-Commands) (part 1/2)
- **Invariant Axes:** OBSE_RUNTIME, RAW_PTR_LIFETIME, X64_PORT_ABI, BUFFER_ARITHMETIC
- **Source Files (31):** `src/OBSE/Access.h`, `src/OBSE/CommandTable.cpp`, `src/OBSE/CommandTable.h`, `src/OBSE/CommandTable_Decls.h`, `src/OBSE/GameAPI.cpp`, `src/OBSE/GameAPI.h`, `src/OBSE/GameActorValues.h`, `src/OBSE/GameData.h`, `src/OBSE/GameExtraData.h`, `src/OBSE/GameForms.h`, `src/OBSE/GameMenus.cpp`, `src/OBSE/GameMenus.h`, `src/OBSE/GameOSDepend.h`, `src/OBSE/GameObjects.h`, `src/OBSE/GameTiles.h`, `src/OBSE/Hooks.h`, `src/OBSE/Hooks_Gameplay.cpp`, `src/OBSE/Hooks_Gameplay.h`, `src/OBSE/Hooks_Input.cpp`, `src/OBSE/Hooks_Input.h`, `src/OBSE/Hooks_Menu.h`, `src/OBSE/Hooks_Script.cpp`, `src/OBSE/Hooks_Script.h`, `src/OBSE/Loops.cpp`, `src/OBSE/Loops.h`, `src/OBSE/ParamInfos.h`, `src/OBSE/PluginAPI.h`, `src/OBSE/PluginManager.cpp`, `src/OBSE/PluginManager.h`, `src/OBSE/Script.cpp`, `src/OBSE/Script.h`
- **Raw-Pointer Anchors (`[P0-RAW-PTR-ANCHOR]`):** 0 of 6 raw fields
- **Heuristic Findings:** 4

## Overlapping Open PRs
- `new-coke/viblivion#71`: Expanded plugin limit
- `new-coke/viblivion#144`: (Original Oblivion Bugs mixed with x64) Save corruption fixes

## Active-Line Heuristic Hits
- **`UNCHECKED_READBUF_SIZE`** `src/OBSE/GameAPI.cpp:929` — Stream/string write into buffer (string call); verify length clamp. | `else if (sprintf(buffer, fmtString.c_str(), f[0], f[1], f[2], f[3], f[4], f[5], f[6], f[7], f[8], f[9], f[10], f[11], f[`
- **`FIXED_ARRAY_255_256`** `src/OBSE/Hooks_Input.cpp:12` — Fixed 255/256-slot array; check mod/slot index bounds. | `static char s_keyNames[256][32];`
- **`FIXED_ARRAY_255_256`** `src/OBSE/PluginManager.cpp:403` — Fixed 255/256-slot array; check mod/slot index bounds. | `char pluginName[256];`
- **`FIXED_ARRAY_255_256`** `src/OBSE/PluginManager.cpp:416` — Fixed 255/256-slot array; check mod/slot index bounds. | `char pluginName[256];`

