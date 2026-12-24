## EVIDENCE_PACKET: PKT-w81c4hpb-08

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpb-08`
- **Merged Stage-1 Leads:** `["w8_1c4_hpb-L11"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:7067-7076` (`HighProcess::ProcessActivate`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by open PRs or tracked `G-*`/`S-*` issues.)*

### Block 2: Defect Claim & Violated Engine Invariant
`HighProcess::ProcessActivate` fetches `TESPackage* peditorpack = apActor->GetExtra()->GetPackageExtra();` (`7043`), which is `nullptr` whenever an actor entered `PTYPE_DIALOGUE` (`0x12`) without a saved prior package (`Character::InitiateDialogue:931` only creates `ExtraPackage` if `pCurrentProcess->pCurrentPackage != nullptr`). At line `7070`, `ProcessActivate` unconditionally dereferences `peditorpack->GetLocationCoord(apActor)` one line **before** checking `if (peditorpack && fpackdist > 600.0f)` at line `7071`. Because `TESPackage::GetLocationCoord` reads `this->pPackLoc` immediately (not `FP-011`), this triggers an immediate `0xC0000005` null dereference when the player moves >800 units away from a packageless NPC pursuing player dialogue.

### Block 3: Verbatim Primary & Multi-Hop Code Slices
```cpp
// src/Oblivion/AI/Character.cpp:931-933 (Only writes ExtraPackage when pCurrentPackage != nullptr)
    if (pCurrentProcess->pCurrentPackage)
        GetExtra()->SetPackageExtra(pCurrentProcess->pCurrentPackage, pCurrentProcess->iCurrentProcedureIndex, pCurrentProcess->GetTarget(),
            pCurrentProcess->GetCurrentActionComplete(), pCurrentProcess->IsTargetActivated());
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:7036-7045, 7067-7076
bool HighProcess::ProcessActivate(Actor* apActor, bool abInterateindex)
{
    if (pFaderManager->GetFaderAlpha(FADER_TO_BLACK) > 0.0f)
        return false;
    if (GetSitSleepState() != SIT_SLEEP_IS_SITTING && GetSitSleepState() != SIT_SLEEP_NORMAL)
        return false;
    TESPackage* pPack = GetPackageThatIsRunning();
    TESPackage* peditorpack = apActor->GetExtra()->GetPackageExtra();
    if (!pTarget || pTarget->GetDelete())
        SetTargetForPackage(apActor);
    // ...
    if (pTarget == pPlayer && pPack->GetPackType() == 0x12 && GetTalkingtoPC() && pPlayer->GetDistanceFromReference(apActor, false) > 800.0
        && pPlayer->IsMoving())
    {
        float fpackdist = apActor->GetDistanceFromPoint(peditorpack->GetLocationCoord(apActor));
        if (peditorpack && fpackdist > 600.0f)
        {
            apActor->EndInterruptPackage();
            return false;
        }
    }
```
```cpp
// src/TESShared/Package.cpp:1003-1007
const NiPoint3 TESPackage::GetLocationCoord(Actor* apActor)
{
    NiPoint3 locPt = NiPoint3::ZERO;
    PackageLocation* pLoc = pPackLoc;
    if (!pLoc || pLoc->GetLocType() == PLT_CURRLOC)
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Setup | `Character::InitiateDialogue` (`Character.cpp:931-933`) | Conditional | Leaves `ExtraPackage` absent (`GetPackageExtra() == nullptr`) when the NPC had `pCurrentPackage == nullptr`. |
| Crash Site | `HighProcess::ProcessActivate` (`HighProcess.cpp:7067-7071`) | `NO` (deref before check) | Calls `peditorpack->GetLocationCoord(apActor)` at `7070` immediately before `if (peditorpack && fpackdist > 600.0f)` at `7071`. |
| Callee | `TESPackage::GetLocationCoord` (`Package.cpp:1003-1006`) | `NO` (Not `FP-011`) | Immediately reads `this->pPackLoc` without `if (this)` guard. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** A packageless NPC (e.g., spawned via `PlaceAtMe` or mod NPC with empty package list, so `pCurrentPackage == nullptr`) initiates a `PTYPE_DIALOGUE` (`0x12`) package targeting `pPlayer` (`ForceGreet` / `StartConversation player` -> `Character::InitiateDialogue`, skipping `SetPackageExtra` at `Character.cpp:931`) with `TalkingtoPC` set.
- **T1:** While the NPC runs `ProcessActivate` (`HighProcess.cpp:7067`), the player sprints/moves > 800 units away (`pPlayer->IsMoving() == true`, distance > 800.0).
- **T2:** `HighProcess::ProcessActivate` evaluates line `7070`: `peditorpack` (`GetPackageExtra()`) is `nullptr`, so `peditorpack->GetLocationCoord(apActor)` reads `((TESPackage*)0)->pPackLoc` at `Package.cpp:1006` -> immediate `0xC0000005` crash before line `7071` checks `if (peditorpack ...)`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** None in `HighProcess.cpp:5713-11434`; textbook dereference-before-null-check inversion (same pattern as `S-7`, `S-148`, `S-149`).
- **Sink Call-Site Siblings:** `HighProcess::ProcessActivate` is called directly from `HighProcess::Update`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Requires `GetTalkingtoPC()` to be true while the player is >800 units away and `IsMoving()` during `ProcessActivate` (before dialogue menu opens, e.g., when a `StartConversation player` / `ForceGreet` dialogue package sets `TalkingtoPC` and pursues the player). The author's own `if (peditorpack && ...)` on line `7071` confirms `peditorpack == nullptr` is an expected runtime state on this exact path.

---
