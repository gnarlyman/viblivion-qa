Stage-2 Neon multi-hop closure & Evidence Packet assembly complete for **`w8_1c4_hpb`** (`AU-1C-4-3` part 2/2: `src/Oblivion/AI/HighProcess.cpp:5713-11434`, verified strictly under `var/audit_tree`, 12 tool turns).

**Ripple Audit Summary (`w8_1c4_hpb`):**
- `RIP-255` / `RIP-394` (`S-116`): `HighProcess.cpp:8455` `PackageTypeNames[...]` OOB deduplicated against `S-116`; distinct `pCurrentPackage == nullptr` crash when `pRunOncePackage` completes retained in `PKT-w81c4hpb-05`.
- `RIP-268` / `RIP-398` (`S-121`): `HighProcess.cpp:6557,6594,7681,7718` nullable-`plist` `Actor::DropObject` deduplicated against `S-121`; distinct unchecked `next` null deref + stale/freed `plist` reuse across `ObjectList` iterations retained in `PKT-w81c4hpb-04`.
- `RIP-299` (`S-131`): Zero occurrences of `GetShieldBone` / `GetTorchBone` in `HighProcess.cpp` (all 12 codebase hits are in `Actor.cpp`, `BaseProcess.h`, `MiddleHighProcess.cpp`, `MiddleHighProcess.h`).
- `RIP-351` (`S-143`): `HighProcess::~HighProcess:7789-7791` `PlayerCharacter` destruction warning deduplicated against `S-143`; distinct `RenderThread` scenegraph race on `spHealthBarNode` `AttachChild`/`DetachChild` without `RenderThreadTouch` retained in `PKT-w81c4hpb-11`.
- `RIP-406` (`S-134`) / `RIP-409` (`S-142`): `HighProcess.cpp:9148` (`w8_1c4_hpb-L06`) killed as pure duplicate.

---

### Part 1: Disposition Summary Fence (`stage2_decisions.json`)

```json
{
  "cluster_id": "w81c4hpb",
  "killed_leads": [
    {
      "lead_id": "w8_1c4_hpb-L01",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-CANDIDATE: Check InsertIntoDetectionList internal deduplication before claiming duplicate list entries from caller lookup typos",
      "dormant_shunt": false,
      "kill_proof": "src/Oblivion/AI/HighProcess.cpp:1177-1189 — HighProcess::InsertIntoDetectionList(ptargetact, ...) immediately calls GetDetectionState(apActor) (ptargetact) at line 1179 and reuses the existing DetectionState* if present; no duplicate nodes are ever appended, so RemoveDetectionActor (lines 521-535) purges the sole entry."
    },
    {
      "lead_id": "w8_1c4_hpb-L06",
      "status": "KILLED_STAGE2",
      "reason": "DUPLICATE_EXISTING_G(S-134 / S-142; RIP-406 / RIP-409)",
      "fp_filter_id": "NONE",
      "dormant_shunt": false,
      "kill_proof": "src/Oblivion/AI/HighProcess.cpp:9148 — Unchecked pCurrentPackageSpell->GetCostliestEffect((MagicSystem::Range)3, false)->data.iRange is an exact duplicate already queued verbatim under RIP-406 (S-134) and RIP-409 (S-142) with no distinct root cause."
    },
    {
      "lead_id": "w8_1c4_hpb-L08",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-CANDIDATE: TESObjectREFR::GetDistanceFromReference(apRef, ...) explicitly guards if (apRef) and returns g_fFloatMax on nullptr",
      "dormant_shunt": false,
      "kill_proof": "src/TESShared/TESObjectREFR.cpp:4266-4287 — TESObjectREFR::GetDistanceFromReference initializes fretval = g_fFloatMax and wraps all apRef accesses inside if (apRef) (line 4269). Passing null pcombattarget at HighProcess.cpp:11126,11169 safely returns g_fFloatMax (no dereference)."
    },
    {
      "lead_id": "w8_1c4_hpb-L15",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-CANDIDATE: Actor::GetDisposition(apTargetActor) guards null arg; IsEventinSpectatorList guarantees member presence",
      "dormant_shunt": false,
      "kill_proof": "1) src/Oblivion/AI/Actor.cpp:1086-1087 guards if (!apTargetActor) return 0; refuting HighProcess.cpp:10384. 2) src/Oblivion/AI/SpectatorPackage.cpp:788-794 ensures pevent from IsEventinSpectatorList(PTYPE_COMBAT, pactor) contains pactor, guaranteeing pspecactor != nullptr at HighProcess.cpp:10457. 3) Local bool bspectatorstart in RunDetection is only set true immediately alongside storing a freshly IsEventStillActive()-validated pevent into global pSpecEvent within the same tick before InitiateSpectator(pSpecEvent) at lines 11181/11269."
    }
  ],
  "survived_packets": [
    "PKT-w81c4hpb-01",
    "PKT-w81c4hpb-02",
    "PKT-w81c4hpb-03",
    "PKT-w81c4hpb-04",
    "PKT-w81c4hpb-05",
    "PKT-w81c4hpb-06",
    "PKT-w81c4hpb-07",
    "PKT-w81c4hpb-08",
    "PKT-w81c4hpb-09",
    "PKT-w81c4hpb-10",
    "PKT-w81c4hpb-11"
  ]
}
```

---

### Part 2: Self-Contained 7-Block Evidence Packets

## EVIDENCE_PACKET: PKT-w81c4hpb-01

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpb-01`
- **Merged Stage-1 Leads:** `["w8_1c4_hpb-L02"]`
- **Playbook Rule & Axes:** `PB-002` (`TEARDOWN_ORDER`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:9764-9770` (`HighProcess::ProcessWander`), `src/Oblivion/AI/HighProcess.cpp:8468-8497` (`HighProcess::Update`), `src/Oblivion/AI/LowProcess.cpp:3704-3711` (`LowProcess::~LowProcess`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Checked `open_prs.json` / `pr_diff_AU-1C-4_5_6.txt` and `dedup_snapshot.md` `G-154..G-189`, `S-1..S-151`; untouched.)*

### Block 2: Defect Claim & Violated Engine Invariant
`LowProcess::pCurrentPackage` owns created (`GetIsCreated() == true`) `TESPackage*` instances as unrefcounted raw pointers freed directly via `delete` in `HighProcess::Update`, `Actor::PutCreatedPackage`, and `LowProcess::~LowProcess`. `HighProcess::ProcessWander` (and 3 sibling dialogue-initiation sites) calls `ptalkactor->PutCreatedPackage(apActor->GetCurrentPackage(), 0, 1)`, aliasing the exact same heap `DialoguePackage*` created by `Character::InitiateDialogue` onto both `apActor` and `ptalkactor`. Whenever either actor completes the package via `HighProcess::Update` (`delete old;`), replaces its process (`LowProcess::~LowProcess` `delete pCurrentPackage;`), or runs `PutCreatedPackage` without clearing the partner, the `DialoguePackage*` is freed while the partner's `pCurrentPackage` still points to it, causing deterministic `0xC0000005` UAF / double-free under `--guard-heap 1`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices
```cpp
// src/Oblivion/AI/Character.cpp:938-967
    DialoguePackage* ppack = new DialoguePackage(pConversation, this, apTarget);
    ppack->ptopic = (TESTopic*)pTopic;
    // ...
    ppack->SetPackType(PTYPE_DIALOGUE);
    // ...
    pCurrentProcess->ComputeLastTimeProcessed();
    PutCreatedPackage(ppack, false, true);
    if (bflag)
        pCurrentProcess->iCurrentProcedureIndex++;
    return true;
}
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:9743-9772
                if (!apActor->InitiateDialogue(ptalkactor, false, 0))
                    break;
                fDelayTimer = 0.0f;
                this->fTalkTimer = *fAItalktoNPCtimer.GetFloatPtr();
                if (Interface::GetTargetREFR() == apActor)
                {
                    char string[300];
                    sprintf(string, "%s wants to talk to  %s ", apActor->GetFullName(), ptalkactor->GetFullName());
                    Interface::PrintLine(string);
                }
                if (ptalkactor->GetCurrentPackage() && ptalkactor->GetCurrentPackage()->GetSkipFalloutBehavior())
                {
                    if (!ptalkactor->IsDead(false))
                    {
                        apActor->pCurrentProcess->AddToProcedureIndexRunning(apActor, 3);
                        this->fDelayTimer = 0.0f;
                        return;
                    }
                }
                else
                {
                    LowProcess* process = (LowProcess*)ptalkactor->pCurrentProcess;
                    if (process->pCurrentPackage && !process->pCurrentPackage->GetIsCreated())
                        ptalkactor->GetExtra()->SetPackageExtra(process->pCurrentPackage, process->iCurrentProcedureIndex, process->GetTarget(),
                                                         process->GetCurrentActionComplete(), process->IsTargetActivated());
                    ptalkactor->PutCreatedPackage(apActor->GetCurrentPackage(), 0, 1);
                    ptalkactor->pCurrentProcess->AddToProcedureIndexRunning(apActor, 1);
                }
                this->fDelayTimer = 0.0f;
                return;
```
```cpp
// src/Oblivion/AI/Actor.cpp:1537-1610
void Actor::PutCreatedPackage(TESPackage* apPack, bool abTempPack, bool abIsaCreatedPackage)
{
    TESPackage* pPack = apPack;
    if (!pCurrentProcess)
        return;
    TESPackage* pCurrent = GetCurrentPackage();
    if (pCurrent && pCurrent->GetPackType() == PTYPE_DIALOGUE && this->pCurrentProcess->pCurrentPackage != pPack)
        Actor::EndInterruptPackage();
    if (!pCurrentProcess)
        return;
    // ...
    if (pPack && abIsaCreatedPackage)
        pPack->SetIsCreated(true);
    if (!abTempPack)
    {
        // ...
        TESPackage* pOld = pCurrentProcess->pCurrentPackage;
        if (pOld && (pPack->GetPackType() == PTYPE_FOLLOW || pOld->GetPackType() != PTYPE_FOLLOW) && pOld->GetIsCreated())
        {
            if (pPack->GetPackType() == PTYPE_FOLLOW)
            {
                pOld = pCurrentProcess->pCurrentPackage;
                if (pOld != this->m_Extra.GetPackageExtra())
                {
                    if (pOld)
                        delete pOld;
                }
                else
                {
                    delete pPack;
                    pPack = pCurrentProcess->pCurrentPackage;
                }
            }
            else
            {
                pOld = pCurrentProcess->pCurrentPackage;
                if (pOld != m_Extra.GetPackageExtra() && pOld)
                    delete pOld;
            }
        }
        pCurrentProcess->pCurrentPackage = pPack;
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:8468-8499
                    else if (pCurrentPackage->GetIsCreated())
                    {
                        TESPackage* old = pCurrentPackage;
                        if (old->IsInterruptPackage())
                        {
                            apActor->RemoveChange(0x30000);
                            if (apActor->GetExtra()->GetPackageExtra())
                            {
                                apActor->GetCurrentAIProcess()->pCurrentPackage = apActor->GetExtra()->GetPackageExtra();
                                apActor->AddChangeFlagsForPackage(apActor->pCurrentProcess->pCurrentPackage);
                                apActor->GetCurrentAIProcess()->iCurrentProcedureIndex = apActor->GetExtra()->GetPackageExtraIndex();
                                apActor->GetCurrentAIProcess()->SetTarget(apActor->GetExtra()->GetPackageExtraTarget());
                                apActor->SetActionComplete(apActor->GetExtra()->GetPackageExtraComplete());
                                apActor->GetCurrentAIProcess()->SetTargetActivated(apActor->GetExtra()->GetPackageExtraActivate());
                                apActor->GetExtra()->RemovePackageExtra();
                            }
                            else
                            {
                                apActor->pCurrentProcess->pCurrentPackage = 0;
                                apActor->pCurrentProcess->iCurrentProcedureIndex = 0;
                                apActor->pCurrentProcess->SetTarget(0);
                                apActor->SetActionComplete(0);
                                apActor->pCurrentProcess->SetTargetActivated(0);
                                apActor->pCurrentProcess->CheckforNewPackage(apActor, false);
                            }
                        }
                        else
                            pCurrentPackage = 0;
                        if (old)
                            delete old;
```
```cpp
// src/Oblivion/AI/LowProcess.cpp:3700-3711
LowProcess::~LowProcess()
{
    if (pPathSystem)
        delete pPathSystem;
    if (pCurrentPackage && pCurrentPackage->GetIsCreated())
    {
        if (pSaveLoadGame->GetLoading())
            pSaveLoadGame->DeleteForm(this->pCurrentPackage);
        else if (pCurrentPackage)
            delete pCurrentPackage;
    }
    pCurrentPackage = 0;
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Creator | `Character::InitiateDialogue` (`Character.cpp:938,966`) | `NO` | Allocates unrefcounted `DialoguePackage*` (`IsCreated=true`) and assigns to initiator's `pCurrentPackage`. |
| Alias Writer | `HighProcess::ProcessWander` (`HighProcess.cpp:9768`) | `NO` | Calls `ptalkactor->PutCreatedPackage(apActor->GetCurrentPackage(), 0, 1)`, aliasing the exact pointer onto `ptalkactor`. |
| Teardown Sink 1 | `HighProcess::Update` (`HighProcess.cpp:8468-8497` & `6341-6375`) | `NO` | Restores `apActor` only and executes `delete old;` without calling `EndDialogue()` or clearing partner's `pCurrentPackage`. |
| Teardown Sink 2 | `LowProcess::~LowProcess` (`LowProcess.cpp:3704-3711`) | `NO` | Directly calls `delete pCurrentPackage` when either NPC's process is destroyed (e.g., `Disable`, process-level demotion without `EndDialogue`), leaving partner dangling. |
| Partial Sink | `Character::EndDialogue` (`Character.cpp:1606-1704`) | `PARTIAL` | Clears `pconact` and `ptaract` ONLY if `ptaract->IsinDialogue()` is true and only when invoked via `EndInterruptPackage`; skipped by `HighProcess::Update` completion and `~LowProcess`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Two HighProcess NPCs (`NPC_A`, `NPC_B`) stand near each other; `NPC_A` runs `HighProcess::ProcessWander` (`HighProcess.cpp:9743`), calling `NPC_A->InitiateDialogue(NPC_B, false, 0)`.
- **T1:** `Character::InitiateDialogue` (`Character.cpp:938,966`) allocates `DialoguePackage* P` (`IsCreated=true`) and sets `NPC_A->pCurrentProcess->pCurrentPackage = P`.
- **T2:** `HighProcess::ProcessWander` (`HighProcess.cpp:9768`) executes `NPC_B->PutCreatedPackage(P, 0, 1)`, setting `NPC_B->pCurrentProcess->pCurrentPackage = P`.
- **T3:** Either (a) `NPC_A`'s `DialoguePackage` reaches procedure `0x2C` in `HighProcess::Update` (`HighProcess.cpp:8468-8497`), which restores `NPC_A`'s package and calls `delete P;` without touching `NPC_B`, OR (b) `NPC_A` is disabled/demoted (`LowProcess::~LowProcess:3704-3710`), calling `delete P;` without touching `NPC_B`.
- **T4:** Next frame tick updates `NPC_B` in `HighProcess::Update` (or `~LowProcess`), dereferencing freed `P` (`0xC0000005` UAF / double-free under `--guard-heap 1`).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings (all alias raw `DialoguePackage*` onto partner via `PutCreatedPackage(..., 0, 1)`):**
  - `src/Oblivion/AI/HighProcess.cpp:5415` (`ptalkactor->PutCreatedPackage(apActor->GetCurrentPackage(), 0, 1);`) — identical aliasing bug.
  - `src/TESShared/TESNPC.cpp:1340` (`pactor->PutCreatedPackage(pActionActor->GetCurrentPackage(), 0, 1);`) — identical aliasing bug.
  - `src/TESShared/TESScriptFunctions.cpp:2934` (`ptarget->PutCreatedPackage(pSpeaker->GetCurrentPackage(), false, true);`) — `StartConversation` script/console command; identical aliasing bug.
- **Sink Call-Site Siblings:** `HighProcess::Update(MobileObject*, float)` (`HighProcess.cpp:6341-6375`) and `LowProcess::~LowProcess` (`LowProcess.cpp:3704-3710`) share the same uncoordinated `delete` of `pCurrentPackage`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- `Character::EndDialogue()` (`Character.cpp:1606-1704`) DOES clear both `pconact` and `ptaract` (if `ptaract->IsinDialogue()`) when dialogue terminates via `Actor::EndInterruptPackage()` (e.g., `ProcessDialogue` ending normally or `Actor::Disable` calling `EndInterruptPackage`). Stage-3 should verify whether normal NPC-to-NPC `PACKAGE_PROCEDURE_DIALOGUE` reaches procedure `0x2C` in `HighProcess::Update:8468` (bypassing `EndDialogue`), or whether `ProcessDialogue` always calls `EndInterruptPackage()` before advancing to `0x2C`, and whether `Actor::MovetoMiddleHigh` / `~Actor` calls `EndInterruptPackage()` before `~LowProcess`. Note also that if `ptaract` was already running another package or `pRunOncePackage` when `EndDialogue` runs, `ptaract->IsinDialogue()` at `Character.cpp:1676` can be false while `ptaract->pCurrentProcess->pCurrentPackage` still points to `pdpack`.

---

## EVIDENCE_PACKET: PKT-w81c4hpb-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpb-02`
- **Merged Stage-1 Leads:** `["w8_1c4_hpb-L03"]`
- **Playbook Rule & Axes:** `PB-002` (`TEARDOWN_ORDER`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:6628-6636` (`HighProcess::ProcessEscort`) & `src/Oblivion/AI/HighProcess.cpp:7754-7762` (`HighProcess::ProcessEscortOneHour`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by open PRs or tracked `G-*`/`S-*` issues.)*

### Block 2: Defect Claim & Violated Engine Invariant
`MiddleHighProcess::GetPackageThatIsRunning()` returns `pRunOncePackage` when non-null and falls back to `pCurrentPackage`. When an escort reaches its destination, `HighProcess::ProcessEscort` (`6634-6635`) and `HighProcess::ProcessEscortOneHour` (`7760-7761`) `delete pTargetActor->GetCurrentAIProcess()->GetPackageThatIsRunning()` and unconditionally zero `pCurrentPackage = 0` (unlike `ProcessFollow:5929-5933` which checks `if (pRunOncePackage)`). If `pTargetActor` has a created `pRunOncePackage` active, `pRunOncePackage` is deleted and left dangling (while `pCurrentPackage` is wrongly cleared/leaked), causing deterministic `0xC0000005` UAF on the next tick or double-free on teardown; additionally `pTargetActor->GetCurrentAIProcess()` is unchecked for null at `6440`, `6629`, and `7755`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices
```cpp
// src/Oblivion/AI/MiddleHighProcess.h:611
    TESPackage* pRunOncePackage;                  // C0. Name src: OR PDB

// src/Oblivion/AI/MiddleHighProcess.cpp:567-572
TESPackage* MiddleHighProcess::GetPackageThatIsRunning()
{
    if (pRunOncePackage)
        return this->pRunOncePackage;
    return pCurrentPackage;
}
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:6627-6640
        AddToProcedureIndexRunning(apActor, 1);
        Actor* pTargetActor = (Actor*)pTarget;
        if (pTargetActor->GetCurrentAIProcess()->GetPackageThatIsRunning())
        {
            pTargetActor->GetCurrentAIProcess()->AddToProcedureIndexRunning(apActor, 1);
            if (pTargetActor->GetCurrentAIProcess()->GetPackageThatIsRunning()->GetIsCreated())
            {
                delete pTargetActor->GetCurrentAIProcess()->GetPackageThatIsRunning();
                pTargetActor->GetCurrentAIProcess()->pCurrentPackage = 0;
                pTargetActor->RemoveChange(CHANGE_ACTOR_NONSAVED_PACKAGE | CHANGE_ACTOR_INTERRUPT_PACKAGE);
                if (pTargetActor->IsMoving())
                    pTargetActor->EndMovement();
                SetCurrentActionComplete(1);
                CheckforNewPackage(apActor, false);
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:7753-7769
            AddToProcedureIndexRunning(apActor, 1);
            Actor* ptargetAsActor = (Actor*)pTarget;
            if (ptargetAsActor->GetCurrentAIProcess()->GetPackageThatIsRunning())
            {
                ptargetAsActor->GetCurrentAIProcess()->AddToProcedureIndexRunning(apActor, 1);
                if (ptargetAsActor->GetCurrentAIProcess()->GetPackageThatIsRunning()->GetIsCreated())
                {
                    delete ptargetAsActor->GetCurrentAIProcess()->GetPackageThatIsRunning();
                    ptargetAsActor->GetCurrentAIProcess()->pCurrentPackage = 0;
                    ptargetAsActor->RemoveChange(CHANGE_ACTOR_NONSAVED_PACKAGE | CHANGE_ACTOR_INTERRUPT_PACKAGE);
                    if (ptargetAsActor->IsMoving())
                        ptargetAsActor->EndMovement();
                    SetCurrentActionComplete(1);
                    CheckforNewPackage(apActor, false);
                    return false;
                }
            }
```
```cpp
// Contrast correct sibling in same file: src/Oblivion/AI/HighProcess.cpp:5927-5933
        if (pPack->GetIsCreated())
        {
            if (pRunOncePackage)
                this->pRunOncePackage = 0;
            else
                this->pCurrentPackage = 0;
            delete pPack;
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Getter | `MiddleHighProcess::GetPackageThatIsRunning` (`MiddleHighProcess.cpp:567-572`) | N/A | Returns `pRunOncePackage` if non-null, else `pCurrentPackage`. |
| Writer | `Actor::PutCreatedPackage(..., abTempPack=true, true)` (`Actor.cpp:1619`) | Sets `IsCreated=true` | Populates `pRunOncePackage` (e.g., `InitiateGetUpPackage`, `InitiateMountHorsePackage`, `InitiateDisMountHorsePackage`, `AddScriptPackage`). |
| Buggy Sink 1 | `HighProcess::ProcessEscort` (`HighProcess.cpp:6629-6635`) | `NO` | Deletes `GetPackageThatIsRunning()` (`pRunOncePackage`) and zeroes `pCurrentPackage = 0`; also omits null check on `GetCurrentAIProcess()`. |
| Buggy Sink 2 | `HighProcess::ProcessEscortOneHour` (`HighProcess.cpp:7755-7761`) | `NO` | Identical delete of `GetPackageThatIsRunning()` with `pCurrentPackage = 0` and unchecked `GetCurrentAIProcess()`. |
| Caller | `HighProcess::Update` (`HighProcess.cpp`) | `NO` | Main-thread AI tick dispatches `ProcessEscort`; next tick on `pTargetActor` calls `GetPackageThatIsRunning()` and dereferences freed `pRunOncePackage`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** `NPC_Escort` runs an Escort package targeting `NPC_Target` (e.g., quest escort or scripted escort package); `NPC_Target` has its escort-follow created package in `pCurrentPackage`.
- **T1:** While approaching the escort destination, `NPC_Target` receives a created `pRunOncePackage` (e.g., `InitiateGetUpPackage`, `InitiateDisMountHorsePackage`, `InitiateMountHorsePackage`, or `Actor::PutCreatedPackage(ppack, true, true)`).
- **T2:** `NPC_Escort` reaches the package location (`IsActorAtLocation` true) in `HighProcess::ProcessEscort` (`HighProcess.cpp:6628-6635`) or `ProcessEscortOneHour` (`7754-7761`).
- **T3:** `pTargetActor->GetCurrentAIProcess()->GetPackageThatIsRunning()` returns `pRunOncePackage` (`GetIsCreated() == true`). Line `6634` (`7760`) calls `delete pRunOncePackage;`, then line `6635` (`7761`) writes `pCurrentPackage = 0;`, leaving `pRunOncePackage` dangling.
- **T4:** On the next AI tick (or `SetRunOncePackage(0)` / `~MiddleHighProcess`), `NPC_Target` dereferences freed `pRunOncePackage` -> immediate `0xC0000005` UAF under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `HighProcess::ProcessFollow` (`HighProcess.cpp:5927-5933`) handles `if (pRunOncePackage) this->pRunOncePackage = 0; else this->pCurrentPackage = 0;` correctly.
- **Sink Call-Site Siblings:** Both `ProcessEscort` (`6629-6635`) and `ProcessEscortOneHour` (`7755-7761`) share this exact bug (and also omit null checks on `pTargetActor->GetCurrentAIProcess()`, as does `6440`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- At `ProcessEscort:6442`, `if (pTarget != pPlayer && (!prun || (prun->GetPackType() != 1 && !prun->GetIsCreated())))` returns early if `pTarget->pCurrentPackage` is neither Follow nor Created; however, `NPC_Target` STILL has its escort follow package in `pCurrentPackage` while simultaneously holding a `pRunOncePackage` (e.g., `PTYPE_DISMOUNT_HORSE` / `PTYPE_GET_UP` / `PutCreatedPackage(..., true, true)`), so `6442` passes and `6634` deletes `pRunOncePackage`! Even if `pTarget == pPlayer`, if `pPlayer` has a `pRunOncePackage` (e.g. `InitiateGetUpPackage` when standing up from a chair/bed near an escort arrival), `6442` skips the check for `pPlayer` and `6634` directly deletes `pPlayer`'s `pRunOncePackage` and zeroes `pPlayer->pCurrentPackage`!

---

## EVIDENCE_PACKET: PKT-w81c4hpb-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpb-03`
- **Merged Stage-1 Leads:** `["w8_1c4_hpb-L04"]`
- **Playbook Rule & Axes:** `PB-001` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:11364-11368` (`HighProcess::FadeUpdate`), `HighProcess.cpp:11283` (`HighProcess::FadeOut`), `HighProcess.cpp:4518-4519` (`HighProcess::SaveGame`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by open PRs or tracked `G-*`/`S-*` issues; sibling to `S-136` `PlayerCharacter::pLastDoorActivated`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`HighProcess::pTeleportFadeRef` stores an unrefcounted raw `TESObjectREFR*` door pointer when `TESObjectDOOR::Activate` initiates a teleport fade via `HighProcess::FadeOut(pActionActor, apItemActivated, 1)`. Across the entire codebase (all 14 references), `pTeleportFadeRef` is never scrubbed by `ProcessLists::ReferDestructorNullOut`, `~TESObjectREFR`, or cell eviction (`pcb`/`UnLoadAllTempData`). If the teleport door reference (e.g., a dynamic `0xFFxxxxxx` door/Oblivion gate or script-deleted reference) is freed during the fade duration (`fPlayerTeleportFadeSeconds` / `fActorTeleportFadeSeconds`), `FadeUpdate:11368` calls virtual `ptempref->Activate(...)` and `SaveGame:4519` reads `pTeleportFadeRef->GetFormID()` on freed memory, crashing with `0xC0000005` under `--guard-heap 1`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices
```cpp
// src/Oblivion/AI/HighProcess.h:874-876
    BaseProcess::FADE_STATE eFadeState;                      // 2BC. Name src: OR PDB
    float fFadeAlpha;                       // 2C0 fade timer. Name src: OR PDB
    TESObjectREFR* pTeleportFadeRef;                      // 2C4. Name src: OR PDB
```
```cpp
// src/TESShared/TESObjectDOOR.cpp:901-902
            static_cast<HighProcess*>(pprocess)->FadeOut(pActionActor, apItemActivated, 1);
            return false;
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:11277-11286
void HighProcess::FadeOut(Actor* apActor, TESObjectREFR* apRef, bool abTeleport)
{
    if (eFadeState == 6 || eFadeState == 5)
        return;
    eFadeState = (BaseProcess::FADE_STATE)((abTeleport != 0) * 2 + 2);
    if (apRef)
        pTeleportFadeRef = (TESObjectREFR*)apRef;
    if (fFadeAlpha <= 0.0f)
        fFadeAlpha = 1.0f;
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:11358-11376
    else if (eFadeState == FADE_TELEPORT_OUT)
    {
        float fAlpha = fFadeAlpha - ffadeDelta;
        fFadeAlpha = fAlpha;
        if (fAlpha < 0.0f)
        {
            fFadeAlpha = 0.0f;
            TESObjectREFR* ptempref = (TESObjectREFR*)pTeleportFadeRef;
            pTeleportFadeRef = 0;
            if (ptempref)
                ptempref->Activate(apActor, 0, 0, 1);
            if (apActor != pPlayer && apActor->GetDesiredProcessLevel())
            {
                eFadeState = BaseProcess::FADE_NORMAL;
                return true;
            }
            FadeIn(apActor, true);
        }
    }
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:4517-4520 (HighProcess::SaveGame)
    UInt32 iteleportFadeRefID = 0;
    if (pTeleportFadeRef)
        iteleportFadeRefID = ((TESForm*)pTeleportFadeRef)->GetFormID();
    pSaveLoadGame->SaveNumericID(&iteleportFadeRefID, 4);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Writer | `HighProcess::FadeOut` (`HighProcess.cpp:11283`) via `TESObjectDOOR::Activate` (`TESObjectDOOR.cpp:901`) | `NO` | Stores raw `TESObjectREFR* apItemActivated` into `pTeleportFadeRef`. |
| Teardown Sink 1 | `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp`) | `NO` | Zero references to `pTeleportFadeRef` in `ProcessLists.cpp` (entire repo grep: 14 hits, all in `HighProcess.{h,cpp}`). |
| Teardown Sink 2 | `TESObjectREFR::~TESObjectREFR` / cell eviction (`pcb`) | `NO` | Zero references to `pTeleportFadeRef`; relies exclusively on `ReferDestructorNullOut`. |
| Deref Sink 1 | `HighProcess::FadeUpdate` (`HighProcess.cpp:11365-11368`) | `NO` | Calls `ptempref->Activate(apActor, 0, 0, 1)` on freed door pointer when `fAlpha < 0.0f`. |
| Deref Sink 2 | `HighProcess::SaveGame` (`HighProcess.cpp:4518-4519`) | `NO` | Calls `((TESForm*)pTeleportFadeRef)->GetFormID()` on freed door pointer if saved mid-fade. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** An actor in `HighProcess` activates a dynamic `0xFFxxxxxx` teleport door (e.g., mod/script `PlaceAtMe` door or scripted portal) via `TESObjectDOOR::Activate` (`TESObjectDOOR.cpp:901`).
- **T1:** `HighProcess::FadeOut` (`HighProcess.cpp:11281-11283`) sets `eFadeState = FADE_TELEPORT_OUT`, `fFadeAlpha = 1.0f`, `pTeleportFadeRef = apItemActivated`.
- **T2:** During the fade window (`fActorTeleportFadeSeconds` / `fPlayerTeleportFadeSeconds`), a script/console deletes the dynamic door (`SetDelete(true)` -> deferred delete / `pcb`), running `~TESObjectREFR` -> `ProcessLists::ReferDestructorNullOut`, which never clears `pTeleportFadeRef`.
- **T3:** On a subsequent frame, either `HighProcess::FadeUpdate` (`11368`) completes the fade and executes `ptempref->Activate(apActor, 0, 0, 1)` on freed memory, or `save` runs `HighProcess::SaveGame` (`4519`) reading `GetFormID()` on freed memory -> deterministic `0xC0000005` UAF under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `PlayerCharacter::pLastDoorActivated` (`TESObjectDOOR.cpp:918`, already tracked in `S-136`); `HighProcess::SaveGame:4510-4516` (`pGreetActor`, `plastDetected` — verify in `ProcessLists.cpp` slice `w8_1c5_pl`).
- **Sink Call-Site Siblings:** `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3500-3610`) needs to scrub `HighProcess::pTeleportFadeRef` (and reset `eFadeState` when `FADE_TELEPORT_OUT`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Vanilla static `.esm` teleport doors are persistent (`0x00xxxxxx`) and are not deleted mid-session except on `Revert`/world clear (where actors are also torn down). However, dynamic `0xFFxxxxxx` doors/portals spawned by mods/scripts (`PlaceAtMe` + `DeleteReference` / `SetDelete` / `pcb`) or Oblivion gates destroyed via script while an NPC is mid-teleport-fade are immediately freed while the actor survives, triggering the UAF deterministically.

---

## EVIDENCE_PACKET: PKT-w81c4hpb-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpb-04`
- **Merged Stage-1 Leads:** `["w8_1c4_hpb-L05"]`
- **Playbook Rule & Axes:** `PB-001`, `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:6564-6597` (`HighProcess::ProcessEscort`) & `src/Oblivion/AI/HighProcess.cpp:7688-7721` (`HighProcess::ProcessEscortOneHour`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Distinct from `S-121` / `RIP-268` / `RIP-398`, which tracks passing `plist == nullptr` into `Actor::DropObject` at `Actor.cpp:4339`. This packet covers the unchecked `ItemChange* next` null deref AND stale/freed `ExtraDataList* plist` reuse across iterations when `next->pExtraObjectList == nullptr`.)*

### Block 2: Defect Claim & Violated Engine Invariant
In both `HighProcess::ProcessEscort` (`6564-6597`) and `HighProcess::ProcessEscortOneHour` (`7688-7721`), the `while (ObjectList.m_pkNext || ObjectList.m_item)` delivery loop has two distinct pointer-safety bugs:
1. **Unchecked `ItemChange* next` null dereference:** Line `6569`/`7693` calls `ItemChange* next = apActor->GetInventoryItem(...)`, which returns `nullptr` (`TESObjectREFR.cpp:2322-2329`) if the queued item was removed/pickpocketed/consumed before arrival, then unconditionally dereferences `next->GetContainerObject()` (`6574`), `next->pContainerObj` (`7698, 6594, 7718`), and `next->pExtraObjectList` (`6577, 7701`) (contrast line `6497`/`7649` which guards `if (pitem)`).
2. **Stale/freed `ExtraDataList* plist` reuse in `DropObject` branch:** `ExtraDataList* plist` is declared outside the loop (`6499`/`7651`). After Item 0's `plist` is consumed/deleted or transferred to a dropped world ref by `Actor::DropObject` -> `InventoryChanges::RemoveItem` (`InventoryChanges.cpp:6216-6221` deletes empty `apExtra` or detaches `pExtraList` into dropped ref), if Item 1 (`next`) has `next->pExtraObjectList == nullptr`, lines `6577-6578`/`7701-7702` skip updating `plist` (no `else plist = 0;`) and pass Item 0's **freed/transferred `ExtraDataList*`** to `Actor::DropObject(next->pContainerObj, plist, ...)` (`6594`/`7718`), causing UAF (`Actor.cpp:4316, 4332-4342`) under `--guard-heap 1`. *(Note: `Actor::PutItemInReference` at `Actor.cpp:3919-3945` ignores `apExtra`, so stale `plist` only faults in the `else` `DropObject` branch.)*

### Block 3: Verbatim Primary & Multi-Hop Code Slices
```cpp
// src/Oblivion/AI/HighProcess.cpp:6497-6505, 6557-6597 (identical twin at 7649-7657, 7681-7721)
            if (pitem)
            {
                ExtraDataList* plist = 0;
                if (pitem->pExtraObjectList)
                    plist = pitem->pExtraObjectList->m_item;
                UInt32 id = 0;
                if (plist && plist->GetReferencePointer())
                    id = plist->GetReferencePointer()->GetFormID();
                // ...
                    apActor->DropObject(pitem->pContainerObj, plist, inumber, ppoint, 0);
                }
                this->bactivateAnim = 0;
                delete pitem;
                if (ppacktarg->GetTargObjectType() == POTYPE_WEAP
                    || ((SInt32)ppacktarg->GetTargObjectType() >= POTYPE_COMBATWEAR && (SInt32)ppacktarg->GetTargObjectType() <= POTYPE_WEAP_RANGED))
                {
                    while (ObjectList.m_pkNext || ObjectList.m_item)
                    {
                        pAquireObject = (ObjectstoAquire*)ObjectList.m_item;
                        ObjectList.Remove((ObjectstoAquire*)pAquireObject);
                        SetTarget(((HighProcessGiveEntry*)pAquireObject)->target);
                        ItemChange* next = apActor->GetInventoryItem((TESBoundObject*)(((HighProcessGiveEntry*)pAquireObject)->item), 0);
                        if (pAquireObject)
                            operator delete((void*)pAquireObject);
                        pAquireObject = 0;
                        if (pref && pref->HasContainer())
                            apActor->PutItemInReference(next->GetContainerObject(), plist, pref, pPack->pPackTarg->GetTargValue(), id);
                        else
                        {
                            if (next->pExtraObjectList)
                                plist = next->pExtraObjectList->m_item;
                            NiPoint3* ppoint = 0;
                            if (ppackloc)
                            {
                                TESObjectREFR* pcont = ppackloc->GetLocReference();
                                if (!pcont)
                                    pcont = (TESObjectREFR*)pGenericLocation;
                                if (pcont && (pcont->GetObjectReference() == pXMarker || pcont->GetObjectReference() == pXMarkerHeading))
                                {
                                    NiPoint3 point = pcont->GetLocationOnReference();
                                    ppoint = new NiPoint3(point);
                                }
                            }
                            SInt32 inumber = 1;
                            if (!ppacktarg->GetTargReference())
                                inumber = pPack->pPackTarg->GetTargValue();
                            apActor->DropObject(next->pContainerObj, plist, inumber, ppoint, 0);
                        }
                        delete next;
                    }
```
```cpp
// src/TESShared/TESObjectREFR.cpp:2322-2329
ItemChange* TESObjectREFR::GetInventoryItem(TESBoundObject* apObject, UInt32 aId)
{
    InventoryChanges* pinventory = m_Extra.GetContainerChanges();
    ItemChange* pResult = 0;
    if (pinventory)
        pResult = pinventory->GetInventoryItem(apObject, aId);
    return pResult;
}
```
```cpp
// src/Oblivion/AI/Actor.cpp:4312-4342
TESObjectREFR* Actor::DropObject(TESObject* apobject, ExtraDataList* apExtra, SInt32 ainumber, NiPoint3* apPoint, NiPoint3* apRotate)
{
    ExtraDataList* pextra = (ExtraDataList*)apExtra;
    ExtraDataList* list = pextra;
    bool bworn = list ? list->GetWorn(false) : false;
    // ...
    if (!list || !list->GetOwner() || (list->GetOwner() && IsDead(false)))
    {
        if (list && IsDead(false))
            list->RemoveOwnership();
        if (GetParentCell() && GetParentCell()->GetOwner())
        {
            if (TESValueForm::GetFormValue(apobject) <= fValueofItemForNoOwnership.uValue.f || IsDead(false))
                list->SetOwnership(pPlayer->GetObjectReference());
        }
    }
    TESObjectREFR* pdroppedref = RemoveItem((TESBoundObject*)apobject, apExtra, ainumber, 0, 1, 0, apPoint, apRotate, 1, 0);
```
```cpp
// src/TESShared/InventoryChanges.cpp:6216-6222 (InventoryChanges::RemoveItem)
    if (apExtra && !apExtra->ItemsInList())
    {
        if (pitem && pitem->pExtraObjectList)
            pitem->pExtraObjectList->Remove(apExtra);
        delete apExtra;
        apExtra = 0;
    }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Lookup | `TESObjectREFR::GetInventoryItem` (`TESObjectREFR.cpp:2322-2329`) | Returns `0` | Returns `nullptr` if actor no longer possesses the queued item or has no `InventoryChanges`. |
| Deref Sink 1 | `HighProcess::ProcessEscort` (`HighProcess.cpp:6569-6595`) | `NO` | Unchecked `next->GetContainerObject()`/`next->pExtraObjectList`/`next->pContainerObj`; does not reset `plist = 0` when `next->pExtraObjectList == nullptr`. |
| Deref Sink 2 | `HighProcess::ProcessEscortOneHour` (`HighProcess.cpp:7693-7719`) | `NO` | Identical unchecked `next` and stale `plist` reuse. |
| Free/Transfer Sink | `Actor::DropObject` -> `InventoryChanges::RemoveItem` (`Actor.cpp:4316-4342`, `InventoryChanges.cpp:6216-6222`) | Frees/transfers `apExtra` | Deletes empty `apExtra` or transfers `ExtraDataList*` to dropped world ref; next iteration reads freed `plist` at `Actor.cpp:4316` (`list->GetWorn(false)`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** An NPC runs a multi-item Escort/Deliver package (`POTYPE_WEAP` or `POTYPE_COMBATWEAR..POTYPE_WEAP_RANGED`) with >= 2 queued items in `ObjectList` (`HighProcessGiveEntry`).
- **T1 (Null-deref path):** Before arriving at the delivery target, item #2 is removed from the NPC's inventory (pickpocketed, disarmed, or `RemoveItem` script). Upon arrival, `ProcessEscort:6569` returns `next == nullptr` and line `6574`/`6577`/`6594` immediately crashes (`0xC0000005`).
- **T2 (UAF path):** If delivering to a non-container marker (`!pref || !pref->HasContainer()`), item #1 (`pitem`) has an `ExtraDataList* plist` (e.g., worn or damaged weapon) that `Actor::DropObject` (`6557`) deletes/transfers into the dropped ref (`RemoveItem:6220` or world-ref transfer), while item #2 (`next`) is an unmodified base item (`next->pExtraObjectList == nullptr`). Line `6577` leaves `plist` pointing to item #1's freed `ExtraDataList*`, and `Actor::DropObject` (`6594` -> `Actor.cpp:4316`) dereferences freed `plist` -> `0xC0000005` under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `HighProcess::ProcessEscortOneHour` (`HighProcess.cpp:7688-7721`) is a byte-for-byte duplicate of `ProcessEscort` (`6564-6597`).
- **Overlap Note:** `S-121` (`RIP-268`/`RIP-398`) tracks the separate null-`plist` dereference inside `Actor::DropObject` (`Actor.cpp:4339`); fixing `S-121` alone does NOT fix either unchecked `next` or stale `plist` reuse here.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- For the stale-`plist` UAF path, `InventoryChanges::RemoveItem` (`6216-6221`) only deletes `apExtra` immediately when `!apExtra->ItemsInList()` (an empty extra list) or later when `RemoveItem` transfers/destroys the extra data list during full-stack drop (`abDropWorld == true`). Stage-3 should note that even if `plist` was transferred to the dropped `TESObjectREFR` rather than freed, `next` passes Item 0's live `ExtraDataList*` into Item 1's `DropObject`, mutating Item 0's extra data (and `RemoveItem` won't match `pExtraList != apExtra` on Item 1). Meanwhile, the unchecked `ItemChange* next == nullptr` crash (`6569->6574/6577/6594` and `7693->7698/7701/7718`) is unconditional and immediate.

---

## EVIDENCE_PACKET: PKT-w81c4hpb-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpb-05`
- **Merged Stage-1 Leads:** `["w8_1c4_hpb-L07"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:8453-8458` (`HighProcess::Update`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Distinct from `S-116` / `RIP-255` / `RIP-394`, which tracks out-of-range `PackageTypeNames[...]` indexing. This packet tracks dereferencing `pCurrentPackage == nullptr` at line `8455` when `current` is `pRunOncePackage`. Note: Stage-1's sub-claim on lines `6341`/`8468` is refuted because lines `6323`/`8437` return early whenever `bContinuingPackageforPC` is true.)*

### Block 2: Defect Claim & Violated Engine Invariant
In `HighProcess::Update`, `current` is fetched via `GetPackageThatIsRunning()` (`pRunOncePackage ? pRunOncePackage : pCurrentPackage`). An actor with no scheduled package (`pCurrentPackage == nullptr`) can legally execute a `pRunOncePackage` (e.g., `InitiateGetUpPackage`, `InitiateMountHorsePackage`, `InitiateDisMountHorsePackage`, or `PutCreatedPackage(ppack, true, true)`). When that `pRunOncePackage` completes (`case 0x2C`) while the actor is selected in console (`Interface::GetTargetREFR() == apActor`), line `8455` dereferences `pCurrentPackage->GetPackType()` instead of `current->GetPackType()`, causing an immediate `0xC0000005` null dereference.

### Block 3: Verbatim Primary & Multi-Hop Code Slices
```cpp
// src/Oblivion/AI/MiddleHighProcess.cpp:567-572
TESPackage* MiddleHighProcess::GetPackageThatIsRunning()
{
    if (pRunOncePackage)
        return this->pRunOncePackage;
    return pCurrentPackage;
}
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:8436-8468
                    EndMoveMessage(apActor);
                    if (bContinuingPackageforPC)
                    {
                        AddToProcedureIndexRunning(apActor, -1);
                        SetCurrentActionComplete(0);
                        return;
                    }
                    Script::SetActionFlag(current, apActor->GetExtra(), 0x400);
                    if (current->GetOncePerDay())
                        apActor->GetExtra()->SetRunOnceExtraPackage(current, appCalendar.GetDay());
                    if (current->ePROCEDURE_TYPE == PACKAGE_PROCEDURE_EXPLORE_AQUIRE_GENERIC)
                    {
                        if (GetCurrentActionComplete())
                            return;
                        AddToProcedureIndexRunning(apActor, -1);
                        return;
                    }
                    if (Interface::GetTargetREFR() == apActor)
                    {
                        sprintf(string, "%s is done with %s", apActor->GetFullName(), PackageTypeNames[pCurrentPackage->GetPackType()]);
                        if (!pText || _mbsicmp((unsigned char*)string, (unsigned char*)pText))
                            Interface::PrintLine(string);
                    }
                    if (current->packSched.GetDuration())
                        break;
                    pTarget = 0;
                    if (this->pRunOncePackage && !ContinuingPackageforPC())
                    {
                        if (this->pRunOncePackage)
                            delete this->pRunOncePackage;
                        this->pRunOncePackage = 0;
                    }
                    else if (pCurrentPackage->GetIsCreated())
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| State Setup | `Actor::PutCreatedPackage(..., abTempPack=true, ...)` (`Actor.cpp:1619`) | Sets `pRunOncePackage` | Sets `pRunOncePackage` independently of `pCurrentPackage` (which may be `nullptr` on packageless NPCs/creatures/summons). |
| Crash Site | `HighProcess::Update` (`HighProcess.cpp:8453-8455`) | `NO` | Uses `current` on lines `8443-8446` and `8459`, but wrongly dereferences `pCurrentPackage->GetPackType()` on line `8455` without null check. |
| Refuted Sub-claim | `HighProcess::Update` (`HighProcess.cpp:6323-6341`, `8437-8468`) | `YES` | `if (bContinuingPackageforPC) return;` guarantees `!ContinuingPackageforPC()` is true at `6335`/`8462`, so `else if (pCurrentPackage->GetIsCreated())` only runs when `pRunOncePackage == nullptr` (`pCurrentPackage == current != nullptr`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Spawn or locate an actor with no active scheduled package (`pCurrentPackage == nullptr`, e.g., a spawned/packageless NPC or creature).
- **T1:** Select the actor in the console (`prid <ref>` or click in console -> `Interface::GetTargetREFR() == apActor`).
- **T2:** Trigger a `pRunOncePackage` on the actor (e.g., `InitiateGetUpPackage()`, `InitiateMountHorsePackage()`, or `PutCreatedPackage(ppack, true, true)`).
- **T3:** When the `pRunOncePackage` reaches completion procedure `0x2C` in `HighProcess::Update`, line `8453` matches `Interface::GetTargetREFR() == apActor` and line `8455` dereferences `pCurrentPackage->GetPackType()` with `pCurrentPackage == nullptr` -> `0xC0000005`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `HighProcess::Update` (`8455`) already overlaps `S-116` (`RIP-255`/`RIP-394`, unchecked `PackageTypeNames[...]` index) and `PKT-w81c4hpb-10` (unbounded `sprintf` into `char string[300]`). Fixing line `8455` should use `current->GetPackType()` with bounds checking and `_snprintf`.
- **Sink Call-Site Siblings:** `LowProcess.cpp:3579,3587,3664`, `MiddleHighProcess.cpp:5293,5337`, `MiddleLowProcess.cpp:392,400,462` (to be audited in `w8_1c5_mh`/`w8_1c5_bl`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Requires `Interface::GetTargetREFR() == apActor` (console selection) AND `pRunOncePackage != nullptr` with `pCurrentPackage == nullptr` reaching procedure `0x2C` (rather than `HighProcess::Update(MobileObject*, float)` at `6323`). Easily triggered via console `prid` on any packageless spawned actor running a `RunOnce` package.

---

## EVIDENCE_PACKET: PKT-w81c4hpb-06

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpb-06`
- **Merged Stage-1 Leads:** `["w8_1c4_hpb-L09"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:9068-9072` (`HighProcess::ProcessUseItemAt`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by open PRs or tracked `G-*`/`S-*` issues. Note: Stage-1's second sub-claim on `pHeadRef` in `GetDistanceFromReference` at lines `8935,9014,9019,9101` is refuted by `TESObjectREFR.cpp:4269` `if (apRef)`.)*

### Block 2: Defect Claim & Violated Engine Invariant
In `HighProcess::ProcessUseItemAt` (`case POTYPE_AMMO`), lines `9068-9072` check whether the actor currently has a bow equipped by calling `GetCurrentWeapon(true)->pContainerObj` with no null check on `GetCurrentWeapon(true)`—even though the immediately following `if (!bHaveBow)` block (`9073-9093`) exists specifically to equip a bow when none is equipped, and sibling sites in the exact same function (`8939` and `9114`) explicitly guard `GetCurrentWeapon(true)`. `MiddleHighProcess::GetCurrentWeapon(true)` (`MiddleHighProcess.cpp:388-398`) returns `nullptr` whenever the actor has no worn weapon, causing a deterministic `0xC0000005` null dereference.

### Block 3: Verbatim Primary & Multi-Hop Code Slices
```cpp
// src/Oblivion/AI/MiddleHighProcess.cpp:388-398
ItemChange* MiddleHighProcess::GetCurrentWeapon(bool bworn)
{
    if (!bworn)
        return pWeapon;
    else
    {
        if (pWeapon && pWeapon->GetWorn(0))
            return pWeapon;
        return 0;
    }
}
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:9065-9078 (buggy POTYPE_AMMO case)
        TESForm* bow = 0;
        ItemChange* pbow = 0;
        bool bHaveBow = false;
        if (GetCurrentWeapon(true)->pContainerObj && GetCurrentWeapon(true)->pContainerObj->GetFormType() == WEAP_ID)
        {
            bow = GetCurrentWeapon(true)->pContainerObj;
            bHaveBow = bow && ((TESObjectWEAP*)bow)->GetWeaponType() == WEAPON_MARKSMAN_BOW;
        }
        if (!bHaveBow)
        {
            pbow = apActor->GetBestWeapon(WEAPON_MARKSMAN_BOW);
            if (pbow)
                apActor->EquipObject(pbow->pContainerObj, 1, 0, 1, 0);
```
```cpp
// Contrast properly guarded sibling in same function: src/Oblivion/AI/HighProcess.cpp:8939-8940, 9113-9115
            if (GetCurrentWeapon(true) && GetCurrentWeapon(true)->pContainerObj && GetCurrentWeapon(true)->pContainerObj->GetFormType() == WEAP_ID
                && GetCurrentWeapon(true)->pContainerObj && ((TESObjectWEAP*)GetCurrentWeapon(true)->pContainerObj)->GetWeaponType() == WEAPON_MARKSMAN_BOW)
// ...
            ItemChange* held = apActor->GetCurrentAIProcess()->GetCurrentWeapon(true);
            if (!held || !held->pExtraObjectList)
                return false;
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Getter | `MiddleHighProcess::GetCurrentWeapon` (`MiddleHighProcess.cpp:388-398`) | Returns `0` | Returns `nullptr` when `!pWeapon || !pWeapon->GetWorn(0)`. |
| Crash Site | `HighProcess::ProcessUseItemAt` (`HighProcess.cpp:9068`) | `NO` | Dereferences `GetCurrentWeapon(true)->pContainerObj` unchecked inside `case POTYPE_AMMO`. |
| Caller | `HighProcess::Update` (`HighProcess.cpp:8144`) | `NO` | Dispatches `ProcessUseItemAt(apActor)` on procedure `30` without requiring an equipped weapon. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** An NPC in `HighProcess` runs a `UseItemAt` package targeting `POTYPE_AMMO` (e.g., archery practice package targeting arrows/bow at a target) without a weapon currently equipped (unarmed, disarmed, or weapon removed via script/console `removeallitems` / `unequipitem`).
- **T1:** `HighProcess::Update` (`HighProcess.cpp:8144`) calls `ProcessUseItemAt(apActor)`.
- **T2:** Execution enters `case POTYPE_AMMO:` (`9027`) and reaches line `9068`. `GetCurrentWeapon(true)` returns `nullptr`.
- **T3:** Line `9068` reads `((ItemChange*)0)->pContainerObj` -> immediate `0xC0000005` read AV.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `HighProcess.cpp:8939` (`POTYPE_WEAP`) and `HighProcess.cpp:9113-9114` (`POTYPE_AMMO` post-fire) both properly check `GetCurrentWeapon(true) != nullptr`; `HighProcess.cpp:8853` (`POTYPE_WEAP_RANGED`) also checks `if (GetCurrentWeapon(true))`. Only line `9068` omits the check.
- **Sink Call-Site Siblings:** None in `HighProcess.cpp:5713-11434`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Vanilla archery-practice NPCs usually spawn with an equipped bow via `InitDefaultWorn`, masking the bug in casual play unless the NPC is unarmed/disarmed or a mod assigns a `POTYPE_AMMO` `UseItemAt` package to an NPC carrying an unequipped bow in inventory (the exact case line `9075` `GetBestWeapon(WEAPON_MARKSMAN_BOW)` was written to handle).

---

## EVIDENCE_PACKET: PKT-w81c4hpb-07

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpb-07`
- **Merged Stage-1 Leads:** `["w8_1c4_hpb-L10"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:6818-6826` (`HighProcess::ProcessTravel`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by open PRs or tracked `G-*`/`S-*` issues. Note: Stage-1's second sub-claim on `7028,7031` `pExtraObjectList->GetItem()` is refuted because `GetCurrentWeapon(true)`/`GetCurrentAmmo(true)` call `ItemChange::GetWorn(0)` at `InventoryChanges.cpp:1549-1565`, which guarantees `pExtraObjectList != nullptr`.)*

### Block 2: Defect Claim & Violated Engine Invariant
In `HighProcess::ProcessTravel`, when starting a new travel package (`abNewpackage == true`) whose location reference `plocref` is furniture (`plocref->IsFurniture()`) while `!bCompleteMovement` and `pCurrentFurniture == nullptr`, line `6737` takes the `if` branch and skips the `this->pCurrentFurniture = plocref;` assignment at line `6742`. Execution then enters `if ((UInt8)abNewpackage || ...)` at line `6811` and `if (plocref && plocref->IsFurniture())` at line `6818`, where line `6822` calls `((TESObjectREFR*)this->pCurrentFurniture)->GetClosestFreeMarker(...)` **before** line `6826` assigns `this->pCurrentFurniture = (TESObjectREFR*)plocref;`. Because `TESObjectREFR::GetClosestFreeMarker` immediately dereferences `this` (`GetObjectReference()->GetFormType()`, not `FP-011`), this triggers an immediate `0xC0000005` null dereference.

### Block 3: Verbatim Primary & Multi-Hop Code Slices
```cpp
// src/Oblivion/AI/HighProcess.cpp:8135-8139 (Caller in HighProcess::Update)
                switch (Procedure_Action[uiProcedure][GetProcedureIndexPackingRunning()])
                {
                case 0:
                    ProcessTravel(apActor, changed, 1, -1);
                    break;
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:6732-6743, 6809-6831
        if (plocref->IsFurniture() && !this->bCompleteMovement && !this->pCurrentFurniture && cCurrentFurnitureIndex != 0x7F)
        {
            this->bCompleteMovement = 1;
            this->cCurrentFurnitureIndex = 0x7F;
        }
        if (!plocref->IsFurniture() || !this->bCompleteMovement)
            batRef = pPack->IsActorAtLocation(apActor, bIgnoreDistance, -1.0f);
        else
        {
            if (!this->pCurrentFurniture)
                this->pCurrentFurniture = (TESObjectREFR*)plocref;
            // ...
        }
    }
    // ...
    if (!batRef && !DidPathingFail())
    {
        if ((UInt8)abNewpackage || (this->bCompleteMovement && !pPack->IsActorAtLocation(apActor, bIgnoreDistance, -1.0f) && !DidPathingFail()))
        {
            if (!apActor->GetHorse() && (GetSitSleepState() == SIT_SLEEP_IS_SITTING || GetSitSleepState() == SIT_SLEEP_IS_SLEEPING))
            {
                apActor->InitiateGetUpPackage();
                return;
            }
            if (plocref && plocref->IsFurniture())
            {
                NiPoint3 point = apActor->GetLocationOnReference();
                UInt32 inum = 0;
                if (((TESObjectREFR*)this->pCurrentFurniture)->GetClosestFreeMarker(point, 1, 1, FurnitureMarker, inum))
                {
                    if (!SetupPathFinding(apActor, FurnitureMarker.Position, pPack->GetLocationCell(apActor), pPack->GetLocationWorld(apActor)))
                        return;
                    this->pCurrentFurniture = (TESObjectREFR*)plocref;
                    this->cCurrentFurnitureIndex = (UInt8)inum;
```
```cpp
// src/TESShared/TESObjectREFR.cpp:6723-6726
bool TESObjectREFR::GetClosestFreeMarker(const NiPoint3& aLocation, bool abSitOK, bool abSleepOK, FurnitureMark& aOutMarker, UInt32& aiOutMarkerIndex)
{
    bool bretval = false;
    if (GetObjectReference()->GetFormType() == FURN_ID)
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller | `HighProcess::Update` (`HighProcess.cpp:8138`) | Passes `changed` | Calls `ProcessTravel(apActor, changed, 1, -1)` on new package activation (`changed == true`). |
| Guard Bypass | `HighProcess::ProcessTravel` (`HighProcess.cpp:6732-6742`) | `NO` | If `!bCompleteMovement` and `cCurrentFurnitureIndex == 0x7F` (default standing state), line `6732` is false and line `6737` skips the `else` block that assigns `pCurrentFurniture = plocref`. |
| Crash Site | `HighProcess::ProcessTravel` (`HighProcess.cpp:6822`) | `NO` | Calls `this->pCurrentFurniture->GetClosestFreeMarker(...)` 4 lines before assigning `this->pCurrentFurniture = plocref` at line `6826`. |
| Callee | `TESObjectREFR::GetClosestFreeMarker` (`TESObjectREFR.cpp:6723-6726`) | `NO` (Not `FP-011`) | Immediately reads `this->data.pObjectReference` via `GetObjectReference()->GetFormType()`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** A standing `HighProcess` NPC (`pCurrentFurniture == nullptr`, `cCurrentFurnitureIndex == 0x7F`) is currently moving (`bCompleteMovement == false`) on an earlier package.
- **T1:** The NPC transitions to a new package (`changed == true`, e.g., via schedule hour change or `AddScriptPackage`) whose `PackageLocation` is a furniture reference (`plocref->IsFurniture() == true`, e.g., a chair or bed in another spot) and the NPC is not already at that furniture (`!batRef`).
- **T2:** `HighProcess::Update:8138` calls `ProcessTravel(apActor, true, 1, -1)`. Line `6732` is false (`cCurrentFurnitureIndex == 0x7F`); line `6737` takes the `if` branch (`!bCompleteMovement`), leaving `this->pCurrentFurniture == nullptr`.
- **T3:** Line `6811` enters because `abNewpackage == true`; line `6818` enters because `plocref->IsFurniture()`; line `6822` invokes `((TESObjectREFR*)0)->GetClosestFreeMarker(...)` -> immediate `0xC0000005` in `TESObjectREFR.cpp:6726`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** Line `6822` should call `plocref->GetClosestFreeMarker(...)` (matching line `6826` `this->pCurrentFurniture = plocref;`).
- **Sink Call-Site Siblings:** `MiddleHighProcess::ProcessTravel` (`MiddleHighProcess.cpp:5443`, to be checked in `w8_1c5_mh`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- `HighProcess::CheckforNewPackage` (`HighProcess.cpp:1714-1735`) does NOT set `bCompleteMovement = 1` (unlike `EndMoveMessage`). Whenever a moving NPC switches packages directly to a furniture-targeted Travel procedure (`changed == true`, `bCompleteMovement == false`, `pCurrentFurniture == nullptr`, `cCurrentFurnitureIndex == 0x7F`), line `6822` is unconditionally reached with `pCurrentFurniture == nullptr`. (Even if `bCompleteMovement` were reset by `EndMoveMessage` on some paths, `EndMoveMessage` sets `bCompleteMovement = 1` only if called; `CheckforNewPackage` does not call `EndMoveMessage`.)

---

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

## EVIDENCE_PACKET: PKT-w81c4hpb-09

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpb-09`
- **Merged Stage-1 Leads:** `["w8_1c4_hpb-L12"]`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:5935-5936` (`HighProcess::ProcessFollow`), `HighProcess.cpp:6069` (`HighProcess::Update(MobileObject*, float)`), `HighProcess.cpp:6640-6641` (`HighProcess::ProcessEscort`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by open PRs or tracked `G-*`/`S-*` issues.)*

### Block 2: Defect Claim & Violated Engine Invariant
All three mounted-actor dismount checks (`HighProcess.cpp:5936`, `6069`, `6641`) call `!this->pCurrentPackage->GetHorseFlag()` immediately after `CheckforNewPackage(apActor, ...)` without checking `this->pCurrentPackage != nullptr`. In `ProcessFollow:5932-5936`, `pCurrentPackage` is explicitly zeroed before `CheckforNewPackage(apActor, false)` (ignoring its return value); in `ProcessEscort:6640-6641`, `CheckforNewPackage`'s return value is also ignored; and in `Update:6069`, `LowProcess::CheckforNewPackage` (`LowProcess.cpp:2690-2707`) returns `true` even when `SetCurrentPackage(apActor)` transitions a non-null finished `ppack` to `this->pCurrentPackage = 0`! Whenever a mounted actor (`apActor->GetHorse() != nullptr`) finishes a package with no next valid package, all three sites crash with `0xC0000005` dereferencing `nullptr` `pCurrentPackage`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices
```cpp
// src/Oblivion/AI/HighProcess.cpp:5927-5945 (ProcessFollow)
        if (pPack->GetIsCreated())
        {
            if (pRunOncePackage)
                this->pRunOncePackage = 0;
            else
                this->pCurrentPackage = 0;
            delete pPack;
            apActor->RemoveChange(CHANGE_ACTOR_NONSAVED_PACKAGE | CHANGE_ACTOR_INTERRUPT_PACKAGE);
            CheckforNewPackage(apActor, false);
            if (apActor->GetHorse() && !this->pCurrentPackage->GetHorseFlag())
            {
                if (!apActor->GetHorse()->IsMountPointClear())
                {
                    apActor->GetHorse()->InitiateClearMountPositionPackage();
                    fTalkTimer = 0.0f;
                }
                apActor->InitiateDisMountHorsePackage();
            }
            return;
        }
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:6069-6078 (Update)
    if (CheckforNewPackage(apActor, ended) && apActor->GetHorse() && !this->pCurrentPackage->GetHorseFlag())
    {
        if (!apActor->GetHorse()->IsMountPointClear())
        {
            apActor->GetHorse()->InitiateClearMountPositionPackage();
            fTalkTimer = 0.0f;
        }
        apActor->InitiateDisMountHorsePackage();
        return;
    }
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:6640-6650 (ProcessEscort)
                CheckforNewPackage(apActor, false);
                if (apActor->GetHorse() && !this->pCurrentPackage->GetHorseFlag())
                {
                    if (!apActor->GetHorse()->IsMountPointClear())
                    {
                        apActor->GetHorse()->InitiateClearMountPositionPackage();
                        fTalkTimer = 0.0f;
                    }
                    apActor->InitiateDisMountHorsePackage();
                }
                return;
```
```cpp
// src/Oblivion/AI/LowProcess.cpp:2690-2707, 3765-3774
        SetCurrentPackage(apActor);
        if (!ppack || ppack == this->pCurrentPackage)
        {
            bflag = false;
            return bflag;
        }
        if (ppack->GetPCContinue() && pPlayer->GetParentCell() == apActor->GetParentCell())
        {
            if (this->iCurrentProcedureIndex)
                SetContinuingPackage(1);
            this->pCurrentPackage = ppack;
            return false;
        }
        this->fPackageStartTime = fHour;
        this->iCurrentProcedureIndex = 0;
        if (!bflag)
            return bflag;
    }
// ...
void LowProcess::SetCurrentPackage(Actor* apActor)
{
    UInt32 uiFormID;
    TESPackage* pnewPackage = apActor->GetPackage();
    if (pCurrentPackage && pnewPackage != pCurrentPackage && (!pnewPackage || !(uiFormID = pnewPackage->GetFormID(), pDataHandler->IsFormIDCreated(uiFormID))))
        apActor->RemoveChange(CHANGE_ACTOR_NONSAVED_PACKAGE | CHANGE_ACTOR_INTERRUPT_PACKAGE);
    this->pCurrentPackage = pnewPackage;
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Package Selector | `LowProcess::SetCurrentPackage` (`LowProcess.cpp:3765-3771`) | Can set `0` | Assigns `this->pCurrentPackage = apActor->GetPackage()`, which is `nullptr` when no package in the actor's list passes schedule/conditions. |
| Package Eval | `LowProcess::CheckforNewPackage` (`LowProcess.cpp:2617-2630`, `2690-2707`) | Returns `true` with `pCurrentPackage == 0` | When transitioning from non-null `ppack` to `pCurrentPackage == nullptr`, `2691` (`!ppack || ppack == pCurrentPackage`) is false and `CheckforNewPackage` returns `true` (`bflag == true`) with `this->pCurrentPackage == nullptr`. |
| Crash Site 1 | `HighProcess::ProcessFollow` (`HighProcess.cpp:5935-5936`) | `NO` | Ignores `CheckforNewPackage` return value and dereferences `this->pCurrentPackage->GetHorseFlag()`. |
| Crash Site 2 | `HighProcess::Update` (`HighProcess.cpp:6069`) | `NO` | `CheckforNewPackage` can return `true` with `pCurrentPackage == nullptr`; dereferences `this->pCurrentPackage->GetHorseFlag()`. |
| Crash Site 3 | `HighProcess::ProcessEscort` (`HighProcess.cpp:6640-6641`) | `NO` | Ignores `CheckforNewPackage` return value and dereferences `this->pCurrentPackage->GetHorseFlag()`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** A mounted NPC (`apActor->GetHorse() != nullptr`, e.g., a mounted guard/legion forester or mod companion) runs a created Follow/Escort package or a scheduled package whose duration expires, with no other qualifying package in its package list (`apActor->GetPackage() == nullptr`).
- **T1:** Either `ProcessFollow` (`5932-5935`), `ProcessEscort` (`6640`), or `Update` (`6069`) invokes `CheckforNewPackage(apActor, ...)`.
- **T2:** `LowProcess::SetCurrentPackage` (`3771`) sets `this->pCurrentPackage = nullptr` (and on `Update:6069`, `LowProcess::CheckforNewPackage:2691-2707` returns `true` because old `ppack != nullptr`).
- **T3:** Lines `5936`, `6069`, or `6641` evaluate `!this->pCurrentPackage->GetHorseFlag()` with `this->pCurrentPackage == nullptr` -> immediate `0xC0000005` read AV.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** All three sites in `HighProcess.cpp` (`5936`, `6069`, `6641`) share the exact same missing `this->pCurrentPackage &&` check (compare `HighProcess.cpp:8501` which properly checks `if (pCurrentPackage && ...)`).
- **Sink Call-Site Siblings:** Check `HighProcess.cpp:1680-1750` and `MiddleHighProcess.cpp` for any other `GetHorseFlag()` calls after `CheckforNewPackage`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Most vanilla mounted NPCs (e.g., Imperial Legion Foresters) have a fallback wander/patrol package in their package list so `apActor->GetPackage()` returns non-null. However, any mounted NPC whose fallback packages have unmet conditions, or any mounted NPC with only a single timed/created package (e.g., `AddScriptPackage` Follow/Escort or scripted mount), hits `this->pCurrentPackage == nullptr` deterministically.

---

## EVIDENCE_PACKET: PKT-w81c4hpb-10

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpb-10`
- **Merged Stage-1 Leads:** `["w8_1c4_hpb-L14"]`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:10946-10949` (`HighProcess::RunDetection`), plus 6 console-selected sites (`8455`, `9523`, `9551`, `9750`, `9893`, `9935`)
- **Impact Class:** `HEAP_STACK_OVERFLOW`
- **`pr_relation`:** `NONE` *(Untouched by open PRs or tracked `G-*`/`S-*` issues; sibling class to confirmed `/GS` crashes `G-174` / `G-188`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`TESFullName::SetFullName` (`TESFullName.h:43`) stores unbounded `BSStringT<char>` strings populated from plugin `.esp` `FULL` subrecords, `SetActorFullName` console/script commands (`TESScriptFunctions.cpp:7323`), or OBSE `SetName`. Seven `HighProcess.cpp` sites format one or two unrestricted `GetFullName()` strings plus static text into fixed 300-byte stack buffers (`char string[300]`) using unbounded `sprintf`. Critically, `HighProcess::RunDetection:10946-10949` runs **unconditionally in normal gameplay without console target selection** whenever any NPC speaks a detection comment (`DT_DETECTION`), deterministically smashing the stack (`0xC0000409` `/GS` security cookie fault) whenever the combined actor + target names exceed ~280 bytes.

### Block 3: Verbatim Primary & Multi-Hop Code Slices
```cpp
// src/TESShared/TESFullName.h:43 & src/TESShared/TESScriptFunctions.cpp:7323
void SetFullName(const char* apName) { this->cFullName.Set(apName, 0); }
// ...
pactor->GetActorBase(false)->SetFullName(pMessage);
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:10942-10951 (RunDetection — NO console selection required!)
                    if (!apActor->IsAlarmed() && !apActor->IsFleeing(false) && !apActor->IsInCombat(true)
                        && pTopic && !pTopic->m_listQuestInfo.IsEmpty())
                    {
                        ProcessGreet(apActor, pTopic, 0, 0, 1);
                        char string[300];
                        sprintf(string, "%s sees %s at %d ", apActor->GetFullName(), pTarget->GetFullName(),
                            elevel);
                        Interface::PrintLine(string);
                        pTarget->pCurrentProcess->SetDetectionTimer(*fDetectionCommentTimer.GetFloatPtr());
                    }
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:9519-9526, 9548-9553 (ProcessWanderOneHour)
        if (Interface::GetTargetREFR() == apActor)
        {
            char string[300];
            float* pObjectPos = ((float*)&pObject->GetLocationOnReference());
            sprintf(string, "%s is wandering to object %s at x %.02f and y %.02f", apActor->GetFullName(),
                pObject->GetFullName(), (double)pObjectPos[0], (double)pObject->GetLocationOnReference().y);
            Interface::PrintLine(string);
        }
// ...
    if (Interface::GetTargetREFR() == apActor)
    {
        char string[300];
        sprintf(string, "%s is wandering to point x %.02f and y %.02f", apActor->GetFullName(), (double)pointB.x, (double)pointB.y);
        Interface::PrintLine(string);
    }
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:9747-9752, 9889-9896, 9932-9938 (ProcessWander) & 8453-8458 (Update)
                if (Interface::GetTargetREFR() == apActor)
                {
                    char string[300];
                    sprintf(string, "%s wants to talk to  %s ", apActor->GetFullName(), ptalkactor->GetFullName());
                    Interface::PrintLine(string);
                }
// ...
            if (Interface::GetTargetREFR() == apActor)
            {
                char string[300];
                float* pObjectPos = ((float*)&pObject->GetLocationOnReference());
                sprintf(string, "%s is wandering to object %s at x %.02f and y %.02f", apActor->GetFullName(),
                    pObject->GetFullName(), (double)pObjectPos[0], (double)pObject->GetLocationOnReference().y);
                Interface::PrintLine(string);
            }
// ...
            if (Interface::GetTargetREFR() == apActor)
            {
                char string[300];
                sprintf(string, "%s is wandering to point x %.02f and y %.02f", apActor->GetFullName(), (double)pointB.x,
                    (double)pointB.y);
                Interface::PrintLine(string);
            }
// ... line 8455:
                        sprintf(string, "%s is done with %s", apActor->GetFullName(), PackageTypeNames[pCurrentPackage->GetPackType()]);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Input Source | `TESFullName::SetFullName` (`TESFullName.h:43`), `.esp` `FULL`, `SetActorFullName` (`TESScriptFunctions.cpp:7323`) | `NO` | Arbitrary-length `BSStringT<char>` (verified in `G-174` / `G-188`). |
| Unconditional Sink | `HighProcess::RunDetection` (`HighProcess.cpp:10946-10948`) | `NO` | `char string[300]` + `sprintf("%s sees %s at %d ")`; runs without console target selection. |
| Console-Selected Sinks | `HighProcess.cpp:8455, 9523, 9551, 9750, 9893, 9935` | `NO` | Six `char string[300]` `sprintf` calls when `Interface::GetTargetREFR() == apActor`; 4 format two full names + coordinates/prose. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** Load a plugin defining an NPC (or run console `SetActorFullName` / OBSE `SetName`) with a >= 160-char name on both an NPC and the player (or a single >= 290-char name on either).
- **T1 (Normal gameplay):** Sneak near the NPC until detection state changes and triggers a `DT_DETECTION` comment in `HighProcess::RunDetection` (`HighProcess.cpp:10942-10949`).
- **T2:** `sprintf(string, "%s sees %s at %d ", ...)` writes >300 bytes past `char string[300]`, overwriting the x64 `/GS` stack cookie and saved frame -> immediate `0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`) crash.
- **T3 (Console-selected alternate):** Select any wandering NPC with a >= 260-char name in console (`prid`); on its next wander step (`9893`/`9935`), `sprintf` overflows `char string[300]` -> `0xC0000409`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** Same confirmed vulnerability class as `G-174` (`Main::DisplayDebugText`, `acText[200]`), `G-188` (`PrintActorInfo`, `acBuffer[200]`), `S-98` (`TESObjectREFR.cpp:7798`), and `S-146` (`PlayerCharacter.cpp`).
- **Sink Call-Site Siblings:** All 7 sites in `HighProcess.cpp:5713-11434` (`8455, 9523, 9551, 9750, 9893, 9935, 10947`) are enumerated here.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- `SetActorFullName` console argument parsing caps single script string args (typically 255/512 bytes), so a single console `SetActorFullName` of 160 chars on two actors (`apActor` + `pPlayer` -> 320+ bytes) or a `.esp` `FULL` subrecord of 320 bytes effortlessly exceeds 300 bytes in `RunDetection:10947` without needing any debug/console selection flags.

---

## EVIDENCE_PACKET: PKT-w81c4hpb-11

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpb-11`
- **Merged Stage-1 Leads:** `["w8_1c4_hpb-L13"]`
- **Playbook Rule & Axes:** `PB-008` (`CONCURRENCY_LOCKFREE`, `RENDER_RESOURCE`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:7792-7796` (`HighProcess::~HighProcess`) & `src/Oblivion/AI/HighProcess.cpp:5028, 5047` (`HighProcess::UpdateHealthBar`)
- **Impact Class:** `DATA_RACE_CRASH`
- **`pr_relation`:** `OVERLAPS_OPEN_PR(#115, gnarlyman/viblivion#16)_STILL_PRESENT` *(PR `#16` adds `RenderThreadTouch(RT_TOUCH_GRASS_WATER)` to `HighProcess::UpdateWadingWater:2354` but does NOT guard `UpdateHealthBar` or `~HighProcess`. Also distinct from `S-143` / `RIP-351`, which tracks `PlayerCharacter::Resurrect` destroying live player `HighProcess`; note `~HighProcess:7809` `pDetectedActorList` null-deref sub-claim is refuted by unconditional allocation at `HighProcess.cpp:429`.)*

### Block 2: Defect Claim & Violated Engine Invariant
In `Oblivion64.exe` (`VIBLIVION` with async `RenderThread`), main-thread AI ticks (`UpdateProcessLists`) run concurrently with `RenderThread` culling and drawing the previous frame's world scenegraph; main-thread mutations to live world `NiNode::m_kChildren` arrays must call `RenderThreadTouch(...)` first (as `HighProcess::UpdateWadingWater:2358` does). When `Oblivion.ini` enables `bHealthBarShowing=1` (`Actor.cpp:10740, 15735`), `HighProcess::UpdateHealthBar` (`5028, 5047`) attaches/detaches `spHealthBarNode` on `apActor->Get3D()` and `HighProcess::~HighProcess` (`7795`) detaches `spHealthBarNode` from its parent `NiNode`, calling `NiNode::AttachChild` / `NiNode::DetachChild` (`NiNode.cpp:172-230`, no internal lock or `RenderThreadTouch`). Concurrent `RenderThread` traversal of the actor's `m_kChildren` array races `RemoveAt`/reallocation, risking `0xC0000005` UAF/crash.

### Block 3: Verbatim Primary & Multi-Hop Code Slices
```cpp
// src/Oblivion/AI/Actor.cpp:10735-10748
bool Actor::GetShowHealthBar()
{
    bool bflag = false;
    if (this == pPlayer)
        return false;
    if (!bHealthBarShowing.uValue.b || GetHealth() >= (SInt32)GetActorBase(false)->GetHealth())
        return false;
    {
    {
    if (!IsDead(false) && pCurrentProcess && !pCurrentProcess->GetProcessLevel())
    {
    NiCamera* pcam = Main::spWorldRoot->GetCamera();
    NiNode* pp = (NiNode*)NiObject::DynamicCast(&NiNode::ms_RTTI, Get3D());
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:5016-5048 (UpdateHealthBar)
void HighProcess::UpdateHealthBar(Actor* apActor)
{
    fActorHealthPercentage = (float)(apActor->GetHealth() / (SInt32)apActor->GetActorBase(false)->GetHealth());
    bool bshowHealthBar = apActor->GetShowHealthBar();
    if (!bshowHealthBar)
    {
        if (!spHealthBarNode)
            return;
        float fdelta = fHealthBarAlphaValue - appTimer.GetSeconds() / fHealthBarFadeOutSpeed.uValue.f;
        fHealthBarAlphaValue = fdelta;
        if (fdelta < 0.0f)
        {
            this->spHealthBarNode->GetParent()->DetachChild(this->spHealthBarNode);
            spHealthBarNode = 0;
            return;
        }
    }
    else
    {
        this->fHealthBarAlphaValue += appTimer.GetSeconds() / fHealthBarFadeOutSpeed.uValue.f;
        if (this->fHealthBarAlphaValue > 1.0f)
            this->fHealthBarAlphaValue = 1.0f;
        if (!spHealthBarNode)
        {
            if (!apActor->Get3D())
                return;
            spHealthBarNode = new NiBillboardNode();
            spHealthBarNode->m_kLocal.m_Rotate.MakeRotation(1.5707964f, 1.0f, 0.0f, 0.0f);
            float z = (float)(apActor->GetHeight() + 2.0);
            spHealthBarNode->SetTranslate(NiPoint3(0.0f, 0.0f, z));
            spHealthBarNode->SetName("HealthBar");
            ((NiNode*)apActor->Get3D())->AttachChild(spHealthBarNode, true);
```
```cpp
// src/Oblivion/AI/HighProcess.cpp:7787-7797 (~HighProcess)
HighProcess::~HighProcess()
{
    BaseProcess* playerProcess = pPlayer->GetCurrentAIProcess();
    if (playerProcess == this && !pDataHandler->GetClearingData())
        Warning("Don't kill the PlayerCharacter HighProcess until we exit the game. The game will now crash.");
    if (spHealthBarNode)
    {
        if (this->spHealthBarNode->GetParent())
            spHealthBarNode->GetParent()->DetachChild(spHealthBarNode);
        spHealthBarNode = 0;
    }
```
```cpp
// src/Gamebryo2.0/CORELIBS/NiMain/NiNode.cpp:216-230 (No RenderThreadTouch or lock)
NiPointer<NiAVObject> NiNode::DetachChild(NiAVObject* pkChild)
{
    for (unsigned int i = 0; i < m_kChildren.GetSize(); i++)
    {
        NiPointer<NiAVObject> spChild(m_kChildren.m_pBase[i]);
        if (spChild && spChild == pkChild)
        {
            spChild->DetachParent();
            m_kChildren.RemoveAt(i);
            return spChild;
        }
    }

    return 0;
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| INI Gate | `Actor::GetShowHealthBar` (`Actor.cpp:10740`) & `Actor.cpp:15735` | `bHealthBarShowing` | Enabled whenever `bHealthBarShowing=1` in `Oblivion.ini`. |
| Main-Thread Mutator 1 | `HighProcess::UpdateHealthBar` (`HighProcess.cpp:5028, 5047`) | `NO` | Calls `AttachChild` / `DetachChild` on live `apActor->Get3D()` without `RenderThreadTouch` (plus line `5028` omits `if (GetParent())` null check!). |
| Main-Thread Mutator 2 | `HighProcess::~HighProcess` (`HighProcess.cpp:7795`) | `NO` | Calls `spHealthBarNode->GetParent()->DetachChild(spHealthBarNode)` during process demotion/teardown without `RenderThreadTouch`. |
| Concurrent Reader | `RenderThread` world cull/draw | Unlocked | Walks actor `NiNode::m_kChildren` concurrently with main-thread `UpdateProcessLists` (confirmed by `HighProcess.cpp:2358` needing `RenderThreadTouch(RT_TOUCH_GRASS_WATER)`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** User sets `bHealthBarShowing=1` in `Oblivion.ini` and runs `Oblivion64.exe` with async `RenderThread` enabled at high FPS.
- **T1:** A damaged `HighProcess` NPC is in the camera frustum within 700 units; `UpdateHealthBar` (`5047`) attaches `spHealthBarNode` to `apActor->Get3D()`, potentially reallocating `m_kChildren.m_pBase` while `RenderThread` culls the actor's `NiNode`.
- **T2:** When the NPC heals/dies/leaves frustum (`5028`) or demotes/disables (`~HighProcess:7795`), `DetachChild` mutates `m_kChildren` and drops the last refcount on `spHealthBarNode` (deleting it) while `RenderThread` traverses `m_kChildren` -> `0xC0000005` UAF under `--guard-heap 1`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `S-53` (`ShadowSceneNode::AddLight`), `S-54` (`FpsUnlock::DrawStats` mutating `m_kChildren` without `RenderThreadTouch`); `HighProcess.cpp:5028` also lacks the `if (this->spHealthBarNode->GetParent())` null guard present at `7794`.
- **Sink Call-Site Siblings:** `HighProcess::UpdateWadingWater` (`HighProcess.cpp:2358`) already has `RenderThreadTouch(RT_TOUCH_GRASS_WATER)` on `origin/main` / PR `#16`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- `bHealthBarShowing` defaults to `0` in vanilla `Oblivion.ini` (so default-INI sessions never allocate `spHealthBarNode`), and `Actor::MovetoMiddleHigh` / `~Actor` may call `RenderThreadTouch` higher up on some teardown paths—though `UpdateHealthBar` (`5028, 5047`) runs directly inside the normal HighProcess AI update tick while `RenderThread` is actively drawing the world scenegraph. Stage-3 should weigh severity accordingly (MEDIUM due to non-default INI gate `bHealthBarShowing=1`).