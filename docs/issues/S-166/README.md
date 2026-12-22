# S-166: HighProcess dismount checks dereference null pCurrentPackage->GetHorseFlag() when a mounted actor has no next package

| Field | Value |
|---|---|
| **ID** | `S-166` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In `src/Oblivion/AI/HighProcess.cpp`, three post-`CheckforNewPackage` dismount checks (`HighProcess::ProcessFollow` at `:5936`, `HighProcess::Update` at `:6069`, and `HighProcess::ProcessEscort` at `:6641`) evaluate `!this->pCurrentPackage->GetHorseFlag()` without checking `this->pCurrentPackage != nullptr` (compare `src/Oblivion/AI/Actor.cpp:439`, which properly writes `!(pCurrentProcess->pCurrentPackage && pCurrentProcess->pCurrentPackage->GetHorseFlag())`). When a mounted actor finishes a created Follow/Escort package or a scheduled riding package and `Actor::GetPackage()` returns `nullptr`, `LowProcess::SetCurrentPackage` sets `this->pCurrentPackage = nullptr` (while `LowProcess::CheckforNewPackage` at `LowProcess.cpp:2691-2707` still returns `true` when transitioning from non-null `ppack` to `nullptr`), causing an immediate `0xC0000005` null-pointer dereference.

## Chronological Witness (`T0..Tk`)
- **T0 (`HighProcess.cpp:5927-5935, 6069, 6640`):** Mounted NPC (`apActor->GetHorse() != nullptr`) finishes its current package with no qualifying fallback package.
- **T1 (`LowProcess.cpp:3765-3771`):** `SetCurrentPackage` sets `this->pCurrentPackage = nullptr`.
- **T2 (`LowProcess.cpp:2691-2707`):** `CheckforNewPackage` returns `true` on `Update:6069` (and its return value is ignored at `:5935` and `:6640`).
- **T3 (`HighProcess.cpp:5936, 6069, 6641`):** `!this->pCurrentPackage->GetHorseFlag()` dereferences `nullptr` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Load a minimal `.esp` placing an NPC and owned horse where the NPC's only AI package is a `UseHorse` travel/patrol package scheduled `08:00-10:00`.
2. Launch `Oblivion64.exe --guard-heap 1`, `coc` to the cell at `set gamehour to 8.5`, let the NPC mount, then execute `set gamehour to 14`.
3. **Oracle:** Confirm `0xC0000005` AV at `HighProcess::Update` (`HighProcess.cpp:6069`) reading `TESPackage::GetHorseFlag()` on `nullptr`; falsified if the actor dismounts cleanly without crashing.

## Proposed Fix & Ripple Surface
- Guard all three sites in `src/Oblivion/AI/HighProcess.cpp` (`:5936`, `:6069`, `:6641`) as `!(this->pCurrentPackage && this->pCurrentPackage->GetHorseFlag())` matching `Actor.cpp:439`.
- Audit `src/Oblivion/AI/Actor.cpp:2554` and `MiddleHighProcess.cpp` for unguarded `pCurrentPackage->GetHorseFlag()` calls.

- **Audit Unit / Packet:** `AU-1C-4-3` / `PKT-w81c4hpb-09` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
