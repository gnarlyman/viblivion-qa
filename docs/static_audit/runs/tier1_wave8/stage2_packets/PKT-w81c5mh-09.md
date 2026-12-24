## EVIDENCE_PACKET: PKT-w81c5mh-09

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5mh-09`
- **Merged Stage-1 Leads:** `["w8_1c5_mh-L15"]`
- **Playbook Rule & Axes:** `PB-004`, `PB-012` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/Oblivion/AI/MiddleHighProcess.cpp:1133-1152, 2025-2027, 5187, 5319-5332` (`MiddleHighProcess::AddToProcedureIndexRunning`, `MiddleHighProcess::LoadGame`, `MiddleHighProcess::Update`)
- **Impact Class:** `HEAP_STACK_OVERFLOW` (OOB `.data`/memory read crash `0xC0000005`)
- **`pr_relation`:** `NONE` *(Untouched by open PRs or existing `G-*`/`S-*` issues. Note: the `CreatePackage` null-deref sub-claim from Stage-1 was disproved because `TESSaveLoadGame::CreatePackage` at `TESSaveLoadGame.cpp:6075-6100` has a `default: new TESPackage()` fallback.)*

### Block 2: Defect Claim & Violated Engine Invariant
`MiddleHighProcess::iRunOnceProcedureIndex` (signed `SInt32`) is used directly as an array index into `Procedure_Action[ePROCEDURE_TYPE][GetProcedureIndexPackingRunning()]` (`MiddleHighProcess.cpp:5187`, `HighProcess.cpp:6089`, `Actor.cpp:6241`). Two independent bugs allow `iRunOnceProcedureIndex` to become negative:
1. **`MiddleHighProcess::LoadGame` (`:2025-2027`):** Reads signed `SInt32 iRunOnceProcedureIndex` from `.ess` and checks only `>= Procedure::GetProcedureCount(...)` with **no `< 0` check**, accepting arbitrary negative integers (e.g., `-0x20000000`) and faulting immediately on the first AI frame after load.
2. **`MiddleHighProcess::AddToProcedureIndexRunning` (`:1133-1152`):** When `pRunOncePackage != nullptr`, decrements `iRunOnceProcedureIndex += ainumb` (`:1138`), then clamps `if ((SInt32)this->iCurrentProcedureIndex < 0) this->iCurrentProcedureIndex = 0;` (`:1141-1142`) instead of clamping `iRunOnceProcedureIndex`! Reaching any negative step at index `0` (including the missing `break;` fallthrough from `case 10: ProcessFlee` into `case 44:` at `MiddleHighProcess.cpp:5319-5330` or `HighProcess.cpp:3661` `-2`) drives `iRunOnceProcedureIndex` negative and reads `Procedure_Action[type][-1]` out-of-bounds.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/Oblivion/AI/MiddleHighProcess.h:612`
```cpp
    SInt32 iRunOnceProcedureIndex;                  // CC. Name src: OR PDB
```

`src/Oblivion/AI/MiddleHighProcess.cpp:1133-1152`
```cpp
void MiddleHighProcess::AddToProcedureIndexRunning(Actor* apActor, SInt32 ainumb)
{
    TESPackage* pPack = GetPackageThatIsRunning();
    SetAnimationActiveFlag(0);
    if (pRunOncePackage)
        iRunOnceProcedureIndex += ainumb;
    else
        iCurrentProcedureIndex += ainumb;
    if ((SInt32)this->iCurrentProcedureIndex < 0)
        this->iCurrentProcedureIndex = 0;
    if (pPack)
    {
        PACKAGE_PROCEDURE_TYPE ePROCEDURE_TYPE = pPack->ePROCEDURE_TYPE;
        SInt32 irange = Procedure::GetProcedureCount(ePROCEDURE_TYPE);
        if ((SInt32)GetProcedureIndexPackingRunning() >= irange)
        {
            SetProcedureIndexRunning(irange - 1);
            UInt32 procedureIndex2 = pPack->ePROCEDURE_TYPE;
            if (Procedure_Action[procedureIndex2][GetProcedureIndexPackingRunning()] == 0x2C)
                Script::SetActionFlag(pPack, apActor->GetExtra(), 0x400);
        }
    }
}
```

`src/Oblivion/AI/MiddleHighProcess.cpp:2014-2029`
```cpp
    if (aiFlags & CHANGE_ACTOR_RUNONCE_PACKAGE)
    {
        UInt32 ipackageID;
        UInt8 cpacktype;
        pSaveLoadGame->LoadNumericID(&ipackageID, 4);
        if (ipackageID)
        {
            pSaveLoadGame->LoadGameData(&cpacktype, 1);
            if (!actor)
                MessageHandler::pHandler->Assert("Package being created on non-actor!");
            TESPackage* ppack = pSaveLoadGame->CreatePackage(ipackageID, actor, cpacktype);
            ppack->LoadGame();
            pRunOncePackage = ppack;
            pSaveLoadGame->LoadGameData(&iRunOnceProcedureIndex, 4);
            if (this->iRunOnceProcedureIndex >= Procedure::GetProcedureCount(this->pRunOncePackage->GetProcedureType()))
                this->iRunOnceProcedureIndex = 0;
        }
    }
```

`src/Oblivion/AI/MiddleHighProcess.cpp:5185-5187, 5319-5333` (OOB deref sink & `case 10 -> case 44` fallthrough)
```cpp
        SInt32 index = pPack->ePROCEDURE_TYPE;
        switch (Procedure_Action[index][GetProcedureIndexPackingRunning()])
```
```cpp
        case 10:
            ProcessFlee(apActor);
        case 44:
            if (pPack->GetPackType() == 3 || pPack->GetPackType() == 4)
            {
                AddToProcedureIndexRunning(apActor, -1);
                return;
            }
            if (!pPack->IsActorAtLocation(apActor, false, -1.0f))
            {
                AddToProcedureIndexRunning(apActor, -1);
                return;
            }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Load Entry | `MiddleHighProcess::LoadGame` (`MiddleHighProcess.cpp:2025-2027`) | `NO` | Signed `>= GetProcedureCount(...)` omits `< 0` check on untrusted `.ess` `SInt32`. |
| Runtime Mutator | `MiddleHighProcess::AddToProcedureIndexRunning` (`MiddleHighProcess.cpp:1137-1142`) | `NO` | Clamps `iCurrentProcedureIndex < 0`, leaving negative `iRunOnceProcedureIndex` unclamped. |
| Negative Callers | `MiddleHighProcess.cpp:2415,2595,5325,5330`; `HighProcess.cpp:2280,2581,3597,3661(-2),3768,4163,6306-6325,6666,7088` | `NO` | Pass `-1` / `-2` while `pRunOncePackage` may be active at index `0` or `1`. |
| OOB Read Sinks | `MiddleHighProcess.cpp:5187`; `HighProcess.cpp:6089,1928,1934,4328,4433,5693,6298`; `Actor.cpp:6241,11015,11160` | `NO` | Direct `Procedure_Action[index][GetProcedureIndexPackingRunning()]` indexing with signed negative index. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **Path A (Save-load arbitrary OOB read crash):**
  - **T0:** In a `.ess` save containing an actor with `CHANGE_ACTOR_RUNONCE_PACKAGE` set (`ipackageID != 0`), set the 4-byte `iRunOnceProcedureIndex` field to `-0x20000000` (`0xE0000000`).
  - **T1:** Load the save in `Oblivion64.exe`. `MiddleHighProcess::LoadGame` (`:2025-2027`) loads `iRunOnceProcedureIndex = -0x20000000`; signed check `-0x20000000 >= count` is false, so the negative index is preserved.
  - **T2:** On the first AI update tick (`HighProcess::Update:6089` or `MiddleHighProcess::Update:5187`), `Procedure_Action[index][-0x20000000]` reads 2 GB below `.data` -> deterministic `0xC0000005` read AV.
- **Path B (Gameplay underflow via unclamped `AddToProcedureIndexRunning`):**
  - **T0:** An actor executes a `pRunOncePackage` at `iRunOnceProcedureIndex == 0` (or `1` for `-2`) and hits a negative step (`AddToProcedureIndexRunning(apActor, -1)` — e.g., `ProcessActivate:2595` failed activate, or `case 10 -> case 44` fallthrough `:5325/:5330`).
  - **T1:** `AddToProcedureIndexRunning` (`:1138-1142`) sets `iRunOnceProcedureIndex = -1` and only clamps `iCurrentProcedureIndex`.
  - **T2:** Next frame reads `Procedure_Action[index][-1]` out-of-bounds (interpreting the preceding `.data` procedure array's last element as the next `PROCEDURE` opcode).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** Check `BaseProcess::LoadGame` / `LowProcess::LoadGame` for `iCurrentProcedureIndex >= Procedure::GetProcedureCount(...)` missing `< 0` check as well!
- **Sink Call-Site Siblings:** `HighProcess.cpp:1928,1934,4328,4433,5693,6089,6298`, `Actor.cpp:6241,11015,11160`, `MiddleHighProcess.cpp:1151,2176,4901,5048,5187`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Path B (`-1` in-gameplay OOB read) reads 4 bytes before `Procedure_*` inside `.data` (another procedure table's `PROCEDURE_DONE` `0x2C`), which corrupts AI state / infinite-loops rather than immediately faulting on unmapped memory; Path A (`.ess` `LoadGame:2025-2027` missing `< 0` check) produces an immediate, deterministic `0xC0000005` AV on arbitrary negative `SInt32`. Both are fixed by the exact same 2-line `< 0` clamp in `AddToProcedureIndexRunning` and `LoadGame`.
