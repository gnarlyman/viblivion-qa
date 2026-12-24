## EVIDENCE_PACKET: PKT-w81c5bl-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5bl-05`
- **Merged Stage-1 Leads:** `["w8_1c5_bl-L09"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/LowProcess.cpp:1248-1288` (`LowProcess::ProcessCombat`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **pr_relation:** `NONE` *(Checked `open_prs.json` and `dedup_snapshot.md`; untouched by any open PR or existing `S-*`/`G-*` issue.)*

### Block 2: Defect Claim & Violated Engine Invariant
`LowProcess::ProcessCombat` contains two distinct null-pointer dereferences inside its combat-round loop:
1. Line `1275` calls `ptarget->SetCurrentTarget(apActor)` *one line before* `if (ptarget && !ptarget->IsDead(0))` (`:1276`). `Actor::SetCurrentTarget` (`Actor.cpp:2363-2367`) reads `this->pCurrentProcess` without a null-`this` guard (not `FP-011`), faulting whenever `pTarget` is `nullptr` or non-`Actor` while `apActor->IsInCombat(1)` remains `true` (e.g., an actor carrying a `CombatController` `PTYPE_COMBAT` package without a `PackageTarget`, or an `EndInterruptPackage()` restoring an outer combat package with null/non-actor `ExtraPackage::pTarg`).
2. Lines `1279` and `1286` invoke virtual methods on `ptarget->GetCurrentAIProcess()` (`EnterCombat` and `ComputeLastTimeProcessed`) without checking `GetCurrentAIProcess() != nullptr`, crashing whenever `ptarget` is a disabled/processless actor (where `IsDead(0)` and `IsInCombat(1)` are both `false`) or is disabled mid-round during `ptarget->PerformOneRoundofCombat()`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **Primary crash sites — `src/Oblivion/AI/LowProcess.cpp:1248-1288`:**
```cpp
void LowProcess::ProcessCombat(Actor* apActor)
{
    if (!pTarget)
        SetTargetForPackage(apActor);
    if (pTarget)
    {
        if (!pCurrentPackage->IsActorAtRefTarget(apActor))
        {
            ProcessFollow(apActor, 0, -1, 0);
            return;
        }
    }
    if (pTarget == pPlayer && pPlayer->IsSleepingorResting() && !pPlayer->btransporting)
    {
        pPlayer->SetSleeping(0, true);
        AddToProcedureIndexRunning(apActor, -1);
        return;
    }
    SInt32 inumber = (SInt32)(fCombatRoundAmount.uValue.f * 4.0f);
    bool bflag = false;
    Actor* ptarget = 0;
    if (inumber)
    {
        do
        {
            if (apActor->IsDead(0))
                break;
            apActor->PerformOneRoundofCombat();
            if (!apActor->IsInCombat(1))
                break;
            ptarget = dynamic_cast<Actor*>(pTarget);
            ptarget->SetCurrentTarget(apActor);
            if (ptarget && !ptarget->IsDead(0))
            {
                if (!ptarget->IsInCombat(1))
                    ptarget->GetCurrentAIProcess()->EnterCombat(ptarget, apActor, 0, 0, 0, 0, 0, 0, 0, 1);
                ptarget->PerformOneRoundofCombat();
                bflag = true;
            }
        } while (--inumber);
    }
    if (bflag)
        ptarget->GetCurrentAIProcess()->ComputeLastTimeProcessed();
}
```

2. **Non-null-guarded `this` read in `Actor::SetCurrentTarget` — `src/Oblivion/AI/Actor.cpp:2363-2367`:**
```cpp
void Actor::SetCurrentTarget(TESObjectREFR* apRef)
{
    if (pCurrentProcess)
        pCurrentProcess->SetTarget(apRef);
}
```

3. **`Actor::IsInCombat` and `Actor::PerformOneRoundofCombat` — `src/Oblivion/AI/Actor.cpp:1327-1337, 1371-1384`:**
```cpp
bool Actor::IsInCombat(bool abSittingCheck)
{
    if (!pCurrentProcess)
        return false;
    if (!GetHorse() && abSittingCheck && this->pCurrentProcess->GetSitSleepState())
        return false;
    TESPackage* ppack = pCurrentProcess->pCurrentPackage;
    if (ppack && (ppack->GetPackType() == TESPackage::kType_Combat || ppack->GetPackType() == 0x0D))
        return true;
    return false;
}
...
void Actor::PerformOneRoundofCombat()
{
    if (GetCombatController())
    {
        CombatController::PerformOneRoundofCombat(this);
        return;
    }
    SInt32 iround;
    if (pCurrentProcess->GetProcessLevel() == PROCESS_TYPE_MIDDLE_HIGH)
        iround = 1;
    else
        iround = this->pCurrentProcess->GetProcessLevel() == PROCESS_TYPE_MIDDLE_LOW ? 2 : 4;
    pCurrentProcess->PerformOneRoundofCombat(this, iround);
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller | `LowProcess::Update` (`LowProcess.cpp:3651`), `MiddleLowProcess::Update` (`MiddleLowProcess.cpp:362`) | `NO` | Dispatches `case 9: ProcessCombat(apActor);` whenever `Procedure_Action == 9`. |
| Crash site 1 | `LowProcess::ProcessCombat` (`LowProcess.cpp:1274-1276`) | `NO` | Calls `ptarget->SetCurrentTarget(apActor)` before checking `if (ptarget && ...)`. |
| Callee 1 | `Actor::SetCurrentTarget` (`Actor.cpp:2363-2367`) | `NO` | Reads `this->pCurrentProcess` without `if (this)` (faults with `0xC0000005` on `this == nullptr`; not `FP-011`). |
| Crash site 2 | `LowProcess::ProcessCombat` (`LowProcess.cpp:1279, 1286`) | `NO` | Calls virtual `EnterCombat` and `ComputeLastTimeProcessed` on `ptarget->GetCurrentAIProcess()` without null checks; `IsInCombat(1)` (`Actor.cpp:1329`) returns `false` when `!pCurrentProcess`, driving execution directly into line `:1279`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **Path A (Disabled target — `:1279`):**
  - **T0:** Unloaded/Low-process actor `A` enters low combat (`LowProcess::EnterCombat(A, B, ...)`) against actor `B` (creating `PTYPE_COMBAT_LOW` with `PackageTarget = B`).
  - **T1:** Before or between combat ticks, `B` is disabled (`B.Disable` via quest script or console), which sets `B->pCurrentProcess = nullptr` while keeping `B->IsDead(0) == false` and `B->IsInCombat(1) == false` (`Actor.cpp:1329`).
  - **T2:** `LowProcess::Update` calls `ProcessCombat(A)` (`LowProcess.cpp:1248`). `A->PerformOneRoundofCombat()` damages `B` (not yet dead, so `A->IsInCombat(1)` stays `true`).
  - **T3:** Line `:1274` gets `ptarget = B`, `:1276` sees `ptarget && !ptarget->IsDead(0)`, `:1278` sees `!ptarget->IsInCombat(1)` (`true` because `B->pCurrentProcess == nullptr`), and line `:1279` executes `B->GetCurrentAIProcess()->EnterCombat(...)` on `nullptr` -> immediate `0xC0000005` crash.
- **Path B (Null `pTarget` before guard — `:1275`):**
  - **T0:** Actor `A` transitions from `HighProcess`/`MiddleHighProcess` to `LowProcess` while carrying a `PTYPE_COMBAT` (`CombatController`) package whose `LowProcess::pTarget` is `nullptr` (or whose `pTarget` was cleared/is non-Actor, while `CombatController` keeps `IsInCombat(1) == true`).
  - **T1:** `ProcessCombat(A)` (`:1250`) calls `SetTargetForPackage(A)`, which returns early because `CombatController` has no `PackageTarget`, leaving `pTarget == nullptr`.
  - **T2:** `A->PerformOneRoundofCombat()` dispatches to `CombatController::PerformOneRoundofCombat(A)` (`Actor.cpp:1375`); `A->IsInCombat(1)` remains `true`.
  - **T3:** Line `:1274` evaluates `ptarget = dynamic_cast<Actor*>(nullptr)` -> `nullptr`, and line `:1275` calls `ptarget->SetCurrentTarget(A)` -> immediate `0xC0000005` crash reading `this->pCurrentProcess`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `MiddleLowProcess` inherits `LowProcess::ProcessCombat` directly (`MiddleLowProcess.cpp:362`), sharing both crash sites.
- **Sink Call-Site Siblings:** `LowProcess::PerformOneRoundofCombat` (`LowProcess.cpp:3333`) guards `if (!ptarget || ptarget->IsDead(false))` but also never checks `ptarget->GetDisabled()` or `ptarget->GetCurrentAIProcess()`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- For Path A (`:1279`), Stage 3 should verify whether `Disable()` on `B` calls `ReferDestructorNullOut` (it does not destroy `B`, only disables it and tears down `B->pCurrentProcess`, leaving `A->pTarget == B` and `PackageTarget == B` intact — wait: `ProcessLists::CleanUpOtherMobileObjects` / `MovetoNoProcess` may be worth confirming for whether `Disable` scrubs other actors' `pTarget`). For Path B (`:1275`), Stage 3 should verify whether `MovetoLow` converts `PTYPE_COMBAT` (`CombatController`) into `PTYPE_COMBAT_LOW` or preserves it; even if `PTYPE_COMBAT` is converted, `:1275` still crashes if `EndInterruptPackage()` inside `PerformOneRoundofCombat()` restores an outer combat package with `pTarget == nullptr` or if `ProcessCombat` runs while `pTarget == nullptr` (e.g., `pTarget == pPlayer` after `pTarget` cleared).

---
