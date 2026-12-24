## EVIDENCE_PACKET: PKT-w81c6a-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c6a-05`
- **Merged Stage-1 Leads:** `["w8_1c6_a-L08", "w8_1c6_a-L09"]`
- **Playbook Rule & Axes:** `PB-012`, `PB-003` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/Oblivion/AI/Character.cpp:1606-1701` (`Character::EndDialogue`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Untouched by all open PRs and absent from `G-154..G-189` / `S-1..S-151`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`Character::EndDialogue` tears down a shared `DialoguePackage` between two actors (`pconact` = conversation starter, `ptaract` = conversation target) and must (a) null-check both participant `Actor*` pointers and their `GetCurrentAIProcess()` pointers (since `DialoguePackage::InitLoadGame` resolves `pActor`/`pTargetActor` via `TESForm::GetFormByNumericID`, which returns `nullptr` on missing `.esp` plugins), and (b) restore each participant's interrupted `ExtraPackage` from that participant's own `ExtraDataList`. Instead:
1. **Null-deref crash (`:1628-1687`):** After treating `pconact` and `ptaract` as nullable at `:1628-1632` (while still dereferencing `->GetCurrentAIProcess()` without checking non-null at `:1629, 1631, 1634, 1635, 1638, 1639`), lines `1641, 1644, 1647, 1649, 1651-1656, 1667-1677` unconditionally dereference both `pconact` and `ptaract` and `pconact->GetCurrentAIProcess()`, causing an immediate `0xC0000005` when either actor fails to resolve in `DialoguePackage::InitLoadGame` (dropped `.esp`) or has a null `pCurrentProcess`.
2. **Cross-actor `this->m_Extra` package corruption (`:1654-1688`):** When restoring `pconact`'s saved `ExtraPackage`, lines `1659-1661` read `target`, `complete`, and `activate` from **`this->m_Extra`** instead of `pconact->GetExtra()` (and line `1657` calls `this->AddChangeFlagsForPackage`); when restoring `ptaract`, lines `1685-1686` read `complete` and `activate` from **`this->m_Extra`** AFTER line `1662` already deleted `this->m_Extra`'s `ExtraPackage` (when `this == pconact`) or from `this == ptaract` (corrupting `pconact`'s restored target pointer with `ptaract`'s target!).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

#### 1. `src/Oblivion/AI/Character.cpp:1606-1701` (`Character::EndDialogue`)
```cpp
void Character::EndDialogue()
{
    if (!pCurrentProcess || pSaveLoadGame->GetLoading())
        return;
    TESPackage* package = this->pCurrentProcess->pCurrentPackage;
    if (!package || package->GetPackType() != 0x12)
    {
        TESObjectREFR* pdialogHeadTarget = pCurrentProcess->GetCurrentHeadTrackTarget(BaseProcess::HEAD_TRACK_TYPE_DIALOG);
        pCurrentProcess->ClearDialogHeadTrackTarget();
        pCurrentProcess->SetDefaultHeadTrackTarget(pdialogHeadTarget);
        fUpdateTargetTimer = 1.0f;
        return;
    }
    DialoguePackage* pdpack = dynamic_cast<DialoguePackage*>(package);
    if (!pdpack)
        return;
    if (pdpack->phandle)
        pdpack->DeleteSoundHandle();
    Actor* pconact = pdpack->GetActorStartedConversation();
    Actor* ptaract = pdpack->GetTargetOfConversation();
    g_processManager.LipBackgroundManager.CancelLipFile(pconact);
    g_processManager.LipBackgroundManager.CancelLipFile(ptaract);
    if (pconact)
        pconact->GetCurrentAIProcess()->ClearDialogHeadTrackTarget();
    if (ptaract)
        ptaract->GetCurrentAIProcess()->ClearDialogHeadTrackTarget();
    if (pconact && ptaract)
    {
        pconact->GetCurrentAIProcess()->SetDefaultHeadTrackTarget(ptaract);
        ptaract->GetCurrentAIProcess()->SetDefaultHeadTrackTarget(pconact);
        pconact->fUpdateTargetTimer = 1.0f;
        ptaract->fUpdateTargetTimer = 1.0f;
        pconact->GetCurrentAIProcess()->SetLipFileFailed(0);
        ptaract->GetCurrentAIProcess()->SetLipFileFailed(0);
    }
    Animation* panim = pconact->GetAnimation();
    if (panim)
        panim->SpecialIdleFree(1, 0);
    panim = ptaract->GetAnimation();
    if (panim)
        panim->SpecialIdleFree(1, 0);
    if (pconact->GetCurrentAIProcess())
        pconact->GetCurrentAIProcess()->SetLastSpeakingEmotion(DE_NEUTRAL);
    if (ptaract->GetCurrentAIProcess())
        ptaract->GetCurrentAIProcess()->SetLastSpeakingEmotion(DE_NEUTRAL);
    ptaract->GetCurrentPackage();
    pconact->GetCurrentPackage();
    pconact->RemoveChange(CHANGE_ACTOR_NONSAVED_PACKAGE | CHANGE_ACTOR_INTERRUPT_PACKAGE);
    if (pconact->GetExtra()->GetPackageExtra())
    {
        pconact->GetCurrentAIProcess()->pCurrentPackage = pconact->GetExtra()->GetPackageExtra();
        AddChangeFlagsForPackage(pconact->GetCurrentAIProcess()->pCurrentPackage);
        pconact->GetCurrentAIProcess()->iCurrentProcedureIndex = pconact->GetExtra()->GetPackageExtraIndex();
        pconact->GetCurrentAIProcess()->SetTarget(this->m_Extra.GetPackageExtraTarget());
        pconact->SetActionComplete(m_Extra.GetPackageExtraComplete());
        pconact->GetCurrentAIProcess()->SetTargetActivated(m_Extra.GetPackageExtraActivate());
        pconact->GetExtra()->RemovePackageExtra();
        if (!pDataHandler->GetClearingData())
            pconact->GetCurrentAIProcess()->CheckforNewPackage(pconact, 1);
    }
    else
    {
        pconact->GetCurrentAIProcess()->pCurrentPackage = 0;
        pconact->GetCurrentAIProcess()->iCurrentProcedureIndex = 0;
        pconact->GetCurrentAIProcess()->SetTarget(0);
        pconact->SetActionComplete(0);
        pconact->GetCurrentAIProcess()->SetTargetActivated(0);
        if (!pDataHandler->GetClearingData())
            pconact->GetCurrentAIProcess()->CheckforNewPackage(pconact, 1);
    }
    if (ptaract->IsinDialogue())
    {
        ptaract->RemoveChange(CHANGE_ACTOR_NONSAVED_PACKAGE | CHANGE_ACTOR_INTERRUPT_PACKAGE);
        if (ptaract->GetExtra()->GetPackageExtra())
        {
            ptaract->GetCurrentAIProcess()->pCurrentPackage = ptaract->GetExtra()->GetPackageExtra();
            AddChangeFlagsForPackage(ptaract->GetCurrentAIProcess()->pCurrentPackage);
            ptaract->GetCurrentAIProcess()->iCurrentProcedureIndex = ptaract->GetExtra()->GetPackageExtraIndex();
            ptaract->GetCurrentAIProcess()->SetTarget(ptaract->GetExtra()->GetPackageExtraTarget());
            ptaract->SetActionComplete(m_Extra.GetPackageExtraComplete());
            ptaract->GetCurrentAIProcess()->SetTargetActivated(m_Extra.GetPackageExtraActivate());
            ptaract->GetExtra()->RemovePackageExtra();
        }
        else if (ptaract->GetCurrentAIProcess())
        {
            ptaract->GetCurrentAIProcess()->pCurrentPackage = 0;
            ptaract->GetCurrentAIProcess()->iCurrentProcedureIndex = 0;
            ptaract->GetCurrentAIProcess()->SetTarget(0);
            ptaract->SetActionComplete(0);
            ptaract->GetCurrentAIProcess()->SetTargetActivated(0);
        }
        if (ptaract->GetCurrentAIProcess() && !pDataHandler->GetClearingData())
            ptaract->GetCurrentAIProcess()->CheckforNewPackage(ptaract, 1);
    }
    if (pSaveLoadGame->GetLoading())
        pSaveLoadGame->DeleteForm(pdpack);
    else
        delete pdpack;
}
```

#### 2. `src/Oblivion/AI/DialoguePackage.cpp:238-249` (Nulls `pActor` / `pTargetActor` on missing `.esp` load)
```cpp
void DialoguePackage::InitLoadGame()
{
    TESPackage::InitLoadGame();
    UInt32 id1 = (UInt32)(uintptr_t)pTalkingActor;
    pTalkingActor = dynamic_cast<Actor*>(TESForm::GetFormByNumericID(id1));
    UInt32 id2 = (UInt32)(uintptr_t)pActor;
    pActor = dynamic_cast<Actor*>(TESForm::GetFormByNumericID(id2));
    UInt32 id3 = (UInt32)(uintptr_t)pTargetActor;
    pTargetActor = dynamic_cast<Actor*>(TESForm::GetFormByNumericID(id3));
```

#### 3. `src/Oblivion/AI/MiddleHighProcess.cpp:1195-1216` & `src/Oblivion/AI/ProcessLists.cpp:739-751` (Callers invoking `EndDialogue()` on either `pconact` or `ptaract`)
```cpp
void MiddleHighProcess::ProcessDialogue(Actor* apActor)
{
    DialoguePackage* pdpack = (DialoguePackage*)GetPackageThatIsRunning();
    Actor* ptargetcon = pdpack->GetTargetOfConversation();
    Actor* pconact = pdpack->GetActorStartedConversation();
    if (apActor == pconact)
        pconact = ptargetcon;
    if (pdpack->flistentimer > 0.0f)
    {
        pdpack->flistentimer -= appTimer.GetSeconds();
        return;
    }
    if (GetCurrentActionComplete())
    {
        apActor->EndDialogue();
        if (pconact->GetCurrentPackage() == apActor->GetCurrentPackage())
            pconact->EndDialogue();
        SetCurrentActionComplete(0);
        return;
    }
    pdpack->Speak(0);
}
```
```cpp
void ProcessLists::StopAllActorsInDialog()
{
    BSSimpleList<MobileObject*>* plist = GetReferenceProcessList(PROCESS_TYPE_HIGH)->GetHead();
    while (plist && plist->GetItem())
    {
        Actor* pactor = 0;
        if (plist->m_item->IsActor())
            pactor = (Actor*)plist->m_item;
        plist = plist->m_pkNext;
        if (pactor && pactor->IsinDialogue() && pactor->GetCurrentTarget() != pPlayer)
            pactor->EndDialogue();
    }
}
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Null Producer | `DialoguePackage::InitLoadGame` (`DialoguePackage.cpp:243-247`) | `NO` | Sets `pActor = nullptr` or `pTargetActor = nullptr` when one conversation participant's `.esp` plugin is removed; leaves `DialoguePackage` active on the surviving actor's `pCurrentProcess`. |
| Callers | `MiddleHighProcess::ProcessDialogue:1209`, `ProcessLists::StopAllActorsInDialog:749`, `ProcessLists::ReferDestructorNullOut:3564`, `Character::~Character:367`, `HighProcess.cpp:2854, 7277, 7367, 8087` | `NO` | Can invoke `EndDialogue()` on either `pconact` OR `ptaract` (whichever is processed/interrupted first). |
| Null Deref Sinks | `Character::EndDialogue` (`Character.cpp:1629, 1631, 1634-1639, 1641, 1644, 1647, 1649, 1651-1677`) | `NO` | Dereferences null `pconact`/`ptaract` (at `:1641, 1644, 1647, 1649, ...`) and null `GetCurrentAIProcess()` (at `:1629, 1631, 1656, 1667`). |
| Cross-Actor Corruption | `Character::EndDialogue` (`Character.cpp:1657, 1659-1661, 1682, 1685-1686`) | `NO` | Reads `this->m_Extra` instead of `pconact->GetExtra()` / `ptaract->GetExtra()` (and after `:1662` already removed `this->m_Extra`'s `ExtraPackage` when `this == pconact`). |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T4`)
- **Path A (Null-deref crash on dropped `.esp` save load):**
  - **T0:** Load a minimal `.esp` placing an NPC `ModNPC` next to a vanilla NPC `VanillaNPC`. Start a conversation between them (`ModNPC.StartConversation VanillaNPC` or radiant AI conversation); both hold the shared `DialoguePackage*` (`pActor = ModNPC`, `pTargetActor = VanillaNPC`).
  - **T1:** Run `save diag_esp` while the conversation is active, exit, uncheck the `.esp`, and load `diag_esp`.
  - **T2:** `DialoguePackage::InitLoadGame` (`DialoguePackage.cpp:245`) resolves `ModNPC` to `nullptr`, setting `pdpack->pActor = nullptr` while `VanillaNPC->pCurrentProcess->pCurrentPackage == pdpack`.
  - **T3:** On the first post-load AI tick or cell change/attack/stop-dialogue (`MiddleHighProcess::ProcessDialogue:1209`, `StopAllActorsInDialog:749`, etc.), `VanillaNPC->EndDialogue()` runs with `pconact == nullptr`.
  - **T4:** Line `1628` skips `if (pconact)`, then line `1641` executes `pconact->GetAnimation()` on `nullptr` -> immediate `0xC0000005` crash.
- **Path B (Cross-actor `ExtraPackage` target corruption in vanilla NPC-to-NPC dialogue):**
  - **T0:** Vanilla NPC A (running a package targeting Ref X) initiates dialogue with Vanilla NPC B (running a package targeting Ref Y, or no target). Both save their interrupted packages into their respective `m_Extra` (`Character.cpp:931`, `HighProcess.cpp:5412`, `TESNPC.cpp:1336`).
  - **T1:** Dialogue ends via `B->EndDialogue()` (e.g., `B` is processed first in `ProcessLists::StopAllActorsInDialog:749` or `MiddleHighProcess::ProcessDialogue:1209`).
  - **T2:** At `Character.cpp:1659`, `pconact` (A) receives `this->m_Extra.GetPackageExtraTarget()` (B's target Y or `nullptr` instead of A's target X), corrupting A's resumed package target and flags. Conversely, when `A->EndDialogue()` runs, line `1662` removes `A->m_Extra`'s `ExtraPackage` before lines `1685-1686` read `A->m_Extra` for `B`, silently zeroing `B`'s restored `ActionComplete` and `TargetActivated` flags.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `MiddleHighProcess::ProcessDialogue` (`MiddleHighProcess.cpp:1210`) also dereferences `pconact->GetCurrentPackage()` without null-checking `pconact` right after `apActor->EndDialogue()` (which also freed `pdpack`!). Audit `MiddleHighProcess.cpp:1195-1216` in `w8_1c5_mh`.
- **Sink Call-Site Siblings:** Notice `Character::EndDialogue:1689` guards `else if (ptaract->GetCurrentAIProcess())`, proving `EndDialogue`'s own author knew `GetCurrentAIProcess()` could be null — yet omitted the same guard at `:1629, 1631, 1634, 1635, 1638, 1639, 1656-1676, 1681-1686`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- For Path A, the dropped-`.esp` path (`DialoguePackage::InitLoadGame` nulling `pActor` or `pTargetActor`) is deterministic, though note that `MiddleHighProcess::ProcessDialogue:1215` calls `pdpack->Speak(0)` first if `GetCurrentActionComplete()` is false (which may also fault on null `pActor`/`pTargetActor` before reaching `EndDialogue`, whereas `ProcessLists::StopAllActorsInDialog` / `Actor::StartCombat` / `Character::~Character` / `HighProcess::Update` hit `Character::EndDialogue:1641` directly!).
- For Path B (`this->m_Extra` cross-corruption), `pconact->GetCurrentAIProcess()->CheckforNewPackage(pconact, 1)` at `:1664` may re-evaluate `pconact`'s package if conditions changed, but when the restored package remains current (`CheckforNewPackage` keeps it), the overwritten target (`this->m_Extra.GetPackageExtraTarget()`) and cleared `ActionComplete`/`TargetActivated` flags persist directly in `pconact`/`ptaract`'s live AI process.
