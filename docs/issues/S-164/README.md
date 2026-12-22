# S-164: HighProcess::ProcessTravel dereferences null pCurrentFurniture before assigning plocref on mid-walk package switch

| Field | Value |
|---|---|
| **ID** | `S-164` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In `HighProcess::ProcessTravel` (`src/Oblivion/AI/HighProcess.cpp:6732-6831`), when an actively moving NPC (`bCompleteMovement == 0`, `pCurrentFurniture == nullptr`, `cCurrentFurnitureIndex == 0x7F`) switches to a new package (`abNewpackage == true`) whose `PackageLocation` is a furniture reference (`plocref->IsFurniture() == true`), line `6737` takes the `!this->bCompleteMovement` branch and skips `this->pCurrentFurniture = plocref` at line `6742`. Execution then enters `if ((UInt8)abNewpackage || ...)` at line `6811` and calls `((TESObjectREFR*)this->pCurrentFurniture)->GetClosestFreeMarker(...)` at line `6822`—four lines **before** line `6826` assigns `this->pCurrentFurniture = (TESObjectREFR*)plocref`. `TESObjectREFR::GetClosestFreeMarker` (`TESObjectREFR.cpp:6723-6726`) immediately dereferences `this`, causing a `0xC0000005` crash.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/Oblivion/AI/HighProcess.cpp:8138`):** Walking NPC (`bCompleteMovement == 0`, `pCurrentFurniture == nullptr`, `cCurrentFurnitureIndex == 0x7F`) switches to a furniture-targeted package (`ProcessTravel(apActor, true, 1, -1)`).
- **T1 (`src/Oblivion/AI/HighProcess.cpp:6732-6742`):** Line `6732` is false and line `6737` skips the `else` block, leaving `pCurrentFurniture == nullptr`.
- **T2 (`src/Oblivion/AI/HighProcess.cpp:6822`):** Calls `this->pCurrentFurniture->GetClosestFreeMarker(...)` before line `6826` sets `this->pCurrentFurniture = plocref`.
- **T3 (`src/TESShared/TESObjectREFR.cpp:6726`):** `GetObjectReference()` dereferences `this == nullptr` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Load `Oblivion64.exe` (`--guard-heap 1`) with a minimal `.esp` where a walking NPC transitions mid-stride across a schedule hour boundary into a `Travel`/`Sit`/`Sleep` package targeting a distant `FURN` chair/bed ref.
- **Confirming Oracle:** `0xC0000005` AV in `TESObjectREFR::GetClosestFreeMarker` (`TESObjectREFR.cpp:6726`) from `HighProcess.cpp:6822`.
- **Falsifying Oracle:** `pCurrentFurniture` is always populated prior to line `6822` across 10/10 mid-walk switches.

## Proposed Fix & Ripple Surface
- Change `((TESObjectREFR*)this->pCurrentFurniture)->GetClosestFreeMarker(...)` at `HighProcess.cpp:6822` to `((TESObjectREFR*)plocref)->GetClosestFreeMarker(...)`, and verify `MiddleHighProcess::ProcessTravel` (`MiddleHighProcess.cpp:5443`).

- **Audit Unit / Packet:** `AU-1C-4-3` / `PKT-w81c4hpb-07` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
