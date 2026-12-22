# S-198: FleePackage Unscrubbed Raw pTeleportDoor, pActorRunTo, and pActorList Pointers Cause UAF on Dynamic Ref Destruction or SaveGame

| Field | Value |
|---|---|
| **ID** | `S-198` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-001` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`FleePackage` (`src/Oblivion/AI/FleePackage.h:99-101`) caches raw `TESObjectREFR* pTeleportDoor`, `Actor* pActorRunTo`, and `BSSimpleList<Actor*> pActorList` without refcounting. `CalculateFleePointInterior/Exterior` (`FleePackage.cpp:431,474`) assigns `pTeleportDoor` without setting `SetTargeted(true)`, and `EvaluateReferenceforTeleportDoor` (`:357`) only filters `GetTemporary()` (`0x4000`, which does not exclude `0xFFxxxxxx` dynamic refs). Zero destructor or eviction sinks (`TESObjectREFR::~TESObjectREFR`, `ProcessLists::ReferDestructorNullOut`, `ClearPackageReference`) ever clear `FleePackage::pTeleportDoor`, and `ReferDestructorNullOut` (`ProcessLists.cpp:3583-3589`) skips `pActorRunTo`/`pActorList` whenever `FleePackage` is shelved in `ExtraPackage` or on a disabled actor.

## Chronological Witness (`T0..T3`)
- **T0 (`src/Oblivion/AI/FleePackage.cpp:355-378`):** `EvaluateReferenceforTeleportDoor` selects dynamic `0xFFxxxxxx` teleport door `D`.
- **T1 (`src/Oblivion/AI/FleePackage.cpp:431,474`):** `pFlee->pTeleportDoor = D` is cached on a persistent fleeing NPC.
- **T2 (`src/TESShared/TESObjectREFR.cpp:3238-3243`):** `D` is destroyed via `DeleteReference` or `pcb`; `pFlee->pTeleportDoor` remains non-null.
- **T3 (`src/Oblivion/AI/FleePackage.cpp:257-258`):** `FleePackage::SaveGame()` calls `pTeleportDoor->GetFormID()` on freed `D`, crashing with `0xC0000005` under `--guard-heap 1`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Launch `Oblivion64.exe --guard-heap 1` with a minimal `.esp` spawning a `0xFFxxxxxx` teleport door (`PlaceAtMe` + `SetDoorTeleport`), trigger a persistent NPC to flee toward it, delete/evict the door before arrival, and run `save test_flee_uaf`.
- **Confirming Oracle:** `0xC0000005` AV at `FleePackage::SaveGame` (`FleePackage.cpp:258`) or `HighProcess` tick.
- **Falsifying Oracle:** `pTeleportDoor` nulled before `~TESObjectREFR` completes and clean `savescan` report.

## Proposed Fix & Ripple Surface
- Mark `pTeleportDoor` with `SetTargeted(true)` when cached and scrub `FleePackage::pTeleportDoor`, `pActorRunTo`, and `pActorList` inside `ClearPackageReference` / `ReferDestructorNullOut` across both `pCurrentPackage` and `ExtraPackage` (`m_Extra.GetPackageExtra()`).

- **Audit Unit / Packet:** `AU-1C-6-1` / `PKT-w81c6b-04` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
