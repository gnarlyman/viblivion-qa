# S-16: Serialization::HandleLoadGame OOB vector write & wild call via unresized s_pluginCallbacks[pluginIdx]

| Field | Value |
| --- | --- |
| **ID** | `S-16` |
| **Domain** | Game Issue (`viblivion`) / Save / Serialization (OBSE) |
| **Rule / Severity** | `PB-004` / **`HIGH`** |
| **Audit Unit / Packet** | `AU-1D-1` / `PKT-cosave_serialization-01` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` |
| **Status** | **OPEN — Stage-3 static proof confirmed (`OVERLAPS_OPEN_PR(#144)_STILL_PRESENT`); queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/OBSE/Serialization.cpp:524-536; src/OBSE/PluginManager.cpp:147-155; src/OBSE/InternalSerialization.cpp:264-270`
- s_pluginCallbacks is resized only to 1 by Init_CoreSerialization_Callbacks and lazily on callback registration. HandleLoadGame checks only pluginIdx != kPluginHandle_Invalid before writing s_pluginCallbacks[pluginIdx].hadData = true and reading/calling s_pluginCallbacks[pluginIdx].*callback out-of-bounds. Neither PR #144 nor PR #71 bounds pluginIdx.

## Chronological Witness (`T0..Tk`)

- T0 (InternalSerialization.cpp:264-270): Core callbacks resize s_pluginCallbacks to 1; loaded x64 OBSE plugin (handle 1) registers no serialization callbacks.
- T1 (TESSaveLoadGame.cpp:1424,1864 -> obse.cpp:114,124): LoadGame calls Serialization::HandleLoadGame.
- T2 (Serialization.cpp:523): LookupHandleFromBaseOpcode matches PluginHeader.opcodeBase and returns pluginIdx = 1 (!= kPluginHandle_Invalid).
- T3 (Serialization.cpp:525-530): s_pluginCallbacks[1].hadData = true writes OOB past the 1-element heap buffer, and .*callback reads/calls adjacent heap memory.

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Load Oblivion64.exe --guard-heap 1 with a minimal callback-free x64 OBSE DLL (baseOpcode 0x2000) and paired obse_oob.ess/.obse -> `load obse_oob` -> immediate 0xC0000005 write AV at Serialization.cpp:526.

## Proposed Fix Direction & Ripple Surface

- **Fix:** Guard HandleLoadGame with pluginIdx < s_pluginCallbacks.size() (skipping PluginHeader.length when >= size()) and pre-size s_pluginCallbacks to g_pluginManager.GetNumPlugins() + 1 after plugin load.
- `HORIZONTAL_SIBLING` `src/OBSE/Serialization.cpp:HandlePreloadGame/HandleSaveGame/HandleNewGame/HandlePostLoadGame` — Sibling s_pluginCallbacks dispatchers.
- `SINK_CALLSITE_SIBLING` `src/OBSE/InternalSerialization.cpp:Init_CoreSerialization_Callbacks` — Resizes s_pluginCallbacks only to 1 instead of GetNumPlugins() + 1.
