## EVIDENCE_PACKET: PKT-w71c2b-06

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2b-06`
- **Source Leads:** `L-w7-1c2b-13`
- **Primary File / Symbol:** `src/Oblivion/AI/Actor.h:1556` (`Actor::pAddMovementBlocked`) & `src/Oblivion/AI/Actor.cpp:2077-2111, 3500-3501, 4869-4870`
- **Rule / Axes:** `PB-001` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Severity:** `HIGH`
- **PR Relation:** `NONE`
- **Dedup Check:** Distinct from `S-4`/`G-167`, `S-5`, `S-8`, `S-12`, `S-106`/`G-183`, `S-107`/`G-182`, and `S-108`.

### (2) Defect Claim & Violated Invariant
- **Defect:** `Actor::pAddMovementBlocked` (`Actor.h:1556`) is a raw `TESObjectREFR*` member persisted in `.ess` saves (`Actor.cpp:3500-3501`: `pAddMovementBlocked->GetFormID()`) and consumed on `Actor::Process` (`Actor.cpp:4869-4870` -> `InitiateMovementBlockedPackage(this->pAddMovementBlocked, 1)` -> `PackageTarget::SetTargReference(pBlocker)` at `Actor.cpp:2102`), yet `ProcessLists::ReferDestructorNullOut()` (`ProcessLists.cpp:3492-3629`) **never** scrubs `pactor->pAddMovementBlocked` when the blocking reference is destroyed.
- **Violated Invariant:** Every raw `TESObjectREFR*` stored on a live `Actor` must be nulled across reference destruction (`~TESObjectREFR` / `~Actor` -> `ReferDestructorNullOut`).
- **Chronological Witness (`T0..T3`):**
  - **T0 (`PathLow.cpp:700` -> `Actor.cpp:2084`):** An NPC `A` walking a low-level path fails to activate a blocking teleport door `D` (`0xFFxxxxxx` dynamic/Oblivion-gate/modded door), calling `A->InitiateMovementBlockedPackage(D, false)`, which stores `A->pAddMovementBlocked = D;`.
  - **T1 (`Actor.cpp:2079, 4862-4870`):** Before `A` consumes `pAddMovementBlocked`, `A` enters combat (`InitiateMovementBlockedPackage` returns early at `:2079` `if (IsInCombat(true)) return;` *before* `:2089` `this->pAddMovementBlocked = 0;`), dies, becomes essential-down, or is disabled/unloaded. Thus `A->pAddMovementBlocked` remains `D`.
  - **T2 (`TESObjectREFR::~TESObjectREFR` -> `ProcessLists::ReferDestructorNullOut`):** Dynamic door `D` is deleted (cell temp-data eviction `pcb` / `UnLoadAllTempData`, Oblivion gate teardown, or script/OBSE `DeleteReference`). `ReferDestructorNullOut(D)` (`ProcessLists.cpp:3492-3629`) scrubs `pMyKiller`, `pDialogueItemTarget`, `pCurrentFurniture`, `pTarg`, etc., but never touches `pactor->pAddMovementBlocked`.
  - **T3 (`Actor.cpp:3500-3501` or `Actor.cpp:4870 -> 2102`):** Saving the game executes `this->pAddMovementBlocked->GetFormID()` on freed `D`, or leaving combat calls `InitiateMovementBlockedPackage(D, 1)` -> `SetTargReference(D)` (writing `D->SetTargeted(true)` on freed memory), causing `0xC0000005` UAF under `--guard-heap 1` or writing garbage FormID bytes into `.ess`.

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/Actor.h:1556
    TESObjectREFR* pAddMovementBlocked;           // CC. Name src: OR PDB

// src/Oblivion/Pathfinding/PathLow.cpp:697-701
            else
            {
                LowPathTargets.AddHead(ptarg);
                apActor->InitiateMovementBlockedPackage(pdoorref, false);
            }

// src/Oblivion/AI/Actor.cpp:2077-2106
void Actor::InitiateMovementBlockedPackage(TESObjectREFR* pBlocker, bool abAddpackage)
{
    if (IsInCombat(true))
        return;
    if (!abAddpackage)
    {
        if (pBlocker)
            pAddMovementBlocked = pBlocker;
        else
            this->pAddMovementBlocked = this;
        return;
    }
    this->pAddMovementBlocked = 0;
    ...
    if (pBlocker)
    {
        PackageTarget* pnew = new PackageTarget;
        ppack->SetPackageTarget(pnew);
        ppack->GetPackageTarget()->SetTargType(PTT_REFERENCE);
        ppack->GetPackageTarget()->SetTargReference(pBlocker);
        delete pnew;
    }

// src/Oblivion/AI/Actor.cpp:3497-3503 (Actor::SaveGame)
    if (pSaveLoadGame->GetCurrentVersion() >= 0x45)
    {
        pSaveLoadGame->SaveGameData(&bMurderAlarm, 1);
        UInt32 iaddMovementBlockedID = 0;
        if (pAddMovementBlocked)
            iaddMovementBlockedID = this->pAddMovementBlocked->GetFormID();
        pSaveLoadGame->SaveNumericID(&iaddMovementBlockedID, 4);
    }

// src/Oblivion/AI/Actor.cpp:4862-4871 (Actor::Process)
    if (!IsDead(false) && !bDeadFlag && g_processManager.bRunScheduals && eLifeState != ACTOR_LIFE_STATE_ESSENTIAL_DOWN)
    {
        ...
        if (pAddMovementBlocked)
            InitiateMovementBlockedPackage(this->pAddMovementBlocked, 1);
```
- **Absence of scrub verified across full codebase (`15` total occurrences of `pAddMovementBlocked`):** Only `Actor.cpp` lines `802, 840` (ctors), `2084, 2086, 2089` (`InitiateMovementBlockedPackage`), `3500-3501` (`SaveGame`), `3604` (`Revert`), `3709-3713` (`InitLoadGame`), `4869-4870` (`Process`), `6193` (`LoadGame`), and `Actor.h:1556`. Zero occurrences in `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3492-3629`).

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-001`:** Not a LoadGame/InitLoadGame swizzle issue (`InitLoadGame` at `Actor.cpp:3709-3713` resolves it properly); the bug is live-session dangling pointer after `pBlocker` destruction.
- **`FP-003`:** Unconditional Windows x64 code.
- **`FP-004`:** Even though `Actor::Process` normally consumes `pAddMovementBlocked` on the next tick, `IsInCombat(true)` returns before clearing it (`Actor.cpp:2079`), and dead/disabled/unloaded actors skip `4869` completely—allowing `pAddMovementBlocked` to persist indefinitely across `pBlocker` deletion and into `SaveGame`. Note also that `TESObjectREFR::~TESObjectREFR` (`TESObjectREFR.cpp:3240`) only calls `ReferDestructorNullOut` if `GetTargeted()` is set, and `InitiateMovementBlockedPackage(pBlocker, false)` never calls `pBlocker->SetTargeted(true)`!

### (5) Minimal Stage-4 Runtime Repro Sketch
- **Flags / Fixture:** Standalone `Oblivion64.exe` with `--guard-heap 1` + minimal `.esp` (or OBSE `DeleteReference` on a locked `0xFFxxxxxx` teleport door blocking an NPC's low-path travel package).
- **Steps:** Have an NPC fail to pass a locked `0xFFxxxxxx` teleport door `D` (`PathLow::MoveActorToNextLowPathStep` sets `pAddMovementBlocked = D`), immediately engage the NPC in combat (or `kill` / `disable` the NPC), destroy `D` (`DeleteReference` / cell eviction + `pcb`), and run `save repro_movblocked`.
- **Oracle:** Deterministic `0xC0000005` UAF AV at `Actor.cpp:3501` (`pAddMovementBlocked->GetFormID()`) under `--guard-heap 1`. Fix: set `pBlocker->SetTargeted(true)` when storing `pAddMovementBlocked`, and scrub `if (pactor->pAddMovementBlocked == apActor) pactor->pAddMovementBlocked = 0;` in `ProcessLists::ReferDestructorNullOut` (and on `Actor::Kill` / `Disable`).

---
