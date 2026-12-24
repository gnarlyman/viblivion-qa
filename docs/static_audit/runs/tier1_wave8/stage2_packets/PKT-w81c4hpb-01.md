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
