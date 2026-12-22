# Stage-2 Report: `cosave_serialization` (`AU-1D-1`)

## Part 1: Disposition Summary (`stage2_decisions.json`)

```json
{
  "cluster_id": "cosave_serialization",
  "killed_leads": [],
  "survived_packets": [
    "PKT-cosave_serialization-01",
    "PKT-cosave_serialization-02",
    "PKT-cosave_serialization-03",
    "PKT-cosave_serialization-04",
    "PKT-cosave_serialization-05",
    "PKT-cosave_serialization-06"
  ],
  "deferred_leads": [
    {
      "lead_id": "AU-1D-1-L01",
      "rule_id": "PB-004",
      "file": "src/OBSE/InternalSerialization.cpp",
      "lines": "28-46",
      "symbol": "ReadModListFromCoSave",
      "impact": "HEAP_STACK_OVERFLOW",
      "pr_relation": "COVERED_BY_OPEN_PR(#71)",
      "reason": "Deferred to respect the max-6-packets cap as the lowest-severity survivor: unlike L02/L03/L08 (triggerable via legitimate OBSE scripts) and L04/L11/L12 (still present with PR #71/#144 applied), ReadModListFromCoSave's unchecked UInt16 nameLen into char name[0x104] requires a malformed/corrupt .obse MODS chunk. Completely fixed in PR #71 via PluginSaveMap::Read."
    }
  ]
}
```

## Part 2: Self-Contained 7-Block Evidence Packets

### PKT-cosave_serialization-01 — `Serialization::HandleLoadGame` unchecked `s_pluginCallbacks[pluginIdx]` (`OVERLAPS_OPEN_PR(#144)_STILL_PRESENT`, `AU-1D-1-L11`)
- `src/OBSE/Serialization.cpp:524-536`: `pluginIdx = LookupHandleFromBaseOpcode(opcodeBase)` checked only against `kPluginHandle_Invalid`; `s_pluginCallbacks` lazily resized only on callback registration.

### PKT-cosave_serialization-02 — `ReadGlobals` unsigned `UInt32 dataLen` underflow (`OVERLAPS_OPEN_PR(#71)_STILL_PRESENT`, `AU-1D-1-L04`)
- `src/OBSE/InternalSerialization.cpp:117-148`: subtracts `sizeof(mod)` (8) without `dataLen >= sizeof(mod)` guard or `ReadRecordData` return check.

### PKT-cosave_serialization-03 — `ArrayVarMap::Load` unchecked `numRefs` & `arrayID` gap-fill loop (`OVERLAPS_OPEN_PR(#71)_STILL_PRESENT`, `AU-1D-1-L12`)
- `src/OBSE/ArrayVar.cpp:1271-1275, 1313-1319`: PR #71 fixes `refs.resize(numRefs)` but leaves `while (lastIndexRead < arrayID) SetIDAvailable(lastIndexRead++);` uncapped.

### PKT-cosave_serialization-04 — `StringVarMap::Load` stack overflow (`COVERED_BY_OPEN_PR(#71)`, `AU-1D-1-L02`)
- `src/OBSE/StringVar.cpp:327, 369-376`: `char buffer[kMaxMessageLength]` (16,384 B) vs unchecked `UInt16 strLen` (up to 65,535 B) reachable via `sv_Insert`/`sv_Replace`.

### PKT-cosave_serialization-05 — `ArrayVarMap::Load` stack overflow (`COVERED_BY_OPEN_PR(#71)`, `AU-1D-1-L03`)
- `src/OBSE/ArrayVar.cpp:1225, 1336-1340, 1360-1364`: `std::array<char, kMaxMessageLength>` vs unchecked `UInt16 strLength` in both key and element paths.

### PKT-cosave_serialization-06 — `ArrayVarMap::Save` & `StringVar::GetCString` UInt16 length truncation (`COVERED_BY_OPEN_PR(#71)`, `AU-1D-1-L08`)
- `src/OBSE/ArrayVar.cpp:1169-1171, 1184-1186` & `src/OBSE/StringVar.cpp:41-48, 314-316`: writes `UInt16` wrapped header + full payload (`ArrayVar`) or wraps `multibyte_len` (`StringVar`).
