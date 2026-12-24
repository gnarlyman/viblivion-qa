## EVIDENCE_PACKET: PKT-w81c6b-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c6b-03`
- **Merged Stage-1 Leads:** `["w8_1c6_b-L06", "w8_1c6_b-L14"]`
- **Playbook Rule & Axes:** `PB-012`, `PB-001` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/Oblivion/AI/DialoguePackage.cpp:44-46` (`DialoguePackage::DialoguePackage`), `src/Oblivion/AI/DialoguePackage.cpp:241-251, 294-396` (`InitLoadGame`, `Speak`), `src/Oblivion/AI/ProcessLists.cpp:3553-3574` (`ReferDestructorNullOut`)
- **Impact Class:** `NULL_DEREF_CRASH` / `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Not tracked in `G-154..G-189` or `S-1..S-151`; no open PR touches `DialoguePackage.cpp`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`DialoguePackage` holds three raw `Actor*` pointers (`pTalkingActor`, `pActor`, `pTargetActor`) that are assumed non-null and live across `DialoguePackage::DialoguePackage`, `DialoguePackage::Speak`, `DialoguePackage::SaveGame`, and `Character::EndDialogue`. This invariant breaks on two paths:
1. **Missing-Plugin `InitLoadGame` Null Dereference (`PB-012`):** `DialoguePackage::InitLoadGame()` (`DialoguePackage.cpp:244-249`) resolves `pTalkingActor`, `pActor`, and `pTargetActor` via `TESForm::GetFormByNumericID`, which returns `nullptr` if a plugin-defined conversant is missing on load—yet leaves the `DialoguePackage` alive on `pPlayer->pClosesConversation` (`PlayerCharacter.cpp:2672-2674`) and on the surviving NPC's `pCurrentPackage`. Any subsequent NPC conversation within 800 units crashes immediately at `DialoguePackage.cpp:45` dereferencing `pPlayer->pClosesConversation->pTargetActor->GetDistanceFromReference(pPlayer, 0)` (`TESObjectREFR::GetDistanceFromReference` reads `this->pParentCell` at `:4278`), and `Speak()` (`:295-296, 307-308, 366, 395-396`) and `Character::EndDialogue()` (`:1641-1646`) also dereference `pActor`/`pTargetActor` unchecked.
2. **Incomplete Teardown Scrub (`PB-001`):** `ProcessLists::ReferDestructorNullOut()` (`ProcessLists.cpp:3553-3574`) only calls `EndDialogue()` inside `if (i < 2)` (`HIGH`/`MIDDLE_HIGH`) and only when `GetCurrentPackageTarget() == apActor`, missing `DialoguePackage` holders in `MIDDLE_LOW`/`LOW`, disabled/processless holders, or cases where the freed actor is `pActor`/`pTalkingActor` rather than `GetCurrentPackageTarget()`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/DialoguePackage.h:70-83
    TESGameSoundHandle* phandle;          // 3C. Name src: OR PDB
    TESTopic* ptopic;                     // 40. Name src: OR PDB
    float flistentimer;                        // 44. Name src: OR PDB
    Actor* pTalkingActor;                     // 48. Name src: OR PDB
    bool bWaitingforLipFile;                        // 4C. Name src: OR PDB
    UInt8 pad4D;                        // 4D. Name src: inferred
    UInt16 pad4E;                       // 4E. Name src: inferred
private:
    Conversation* pConversation;         // 50. Name src: OR PDB
    DialogueItem* pCurrentItem;        // 54. Name src: OR PDB
    DialogueResponse* pCurrentResponse;                        // 58. Name src: OR PDB
    Actor* pActor;               // 5C speaker. Name src: OR PDB
    Actor* pTargetActor;                       // 60 target. Name src: OR PDB
```

```cpp
// src/Oblivion/AI/DialoguePackage.cpp:30-48 (unchecked pClosesConversation->pTargetActor deref)
DialoguePackage::DialoguePackage(Conversation* apConversation, Actor* apact, Actor* aptarg)
{
    pConversation = apConversation;
    if (apConversation)
        apConversation->FirstItem();
    pCurrentItem = 0;
    pCurrentResponse = 0;
    flistentimer = 0.0f;
    pActor = apact;
    pTargetActor = aptarg;
    apact->SetActionComplete(0);
    phandle = 0;
    ptopic = 0;
    pTalkingActor = 0;
    float fdistance = apact->GetDistanceFromReference(pPlayer, 0);
    if (fdistance < 800.0f && (!pPlayer->pClosesConversation || pPlayer->pClosesConversation->pTargetActor->GetDistanceFromReference(pPlayer, 0) > fdistance))
        pPlayer->pClosesConversation = this;
    bWaitingforLipFile = 0;
}
```

```cpp
// src/Oblivion/AI/DialoguePackage.cpp:136-146 (SaveGame derefs raw Actor* pointers)
    UInt32 italkingActorID = 0;
    if (pTalkingActor)
        italkingActorID = pTalkingActor->GetFormID();
    SaveNumericID(&italkingActorID, 4);
    UInt32 iactorID = 0;
    if (pActor)
        iactorID = pActor->GetFormID();
    SaveNumericID(&iactorID, 4);
    UInt32 itargetActorID = 0;
    if (pTargetActor)
        itargetActorID = pTargetActor->GetFormID();
    SaveNumericID(&itargetActorID, 4);
```

```cpp
// src/Oblivion/AI/DialoguePackage.cpp:241-251 (InitLoadGame leaves nullptr in pActor/pTargetActor)
void DialoguePackage::InitLoadGame()
{
    TESPackage::InitLoadGame();
    UInt32 id1 = (UInt32)(uintptr_t)pTalkingActor;
    pTalkingActor = dynamic_cast<Actor*>(TESForm::GetFormByNumericID(id1));
    UInt32 id2 = (UInt32)(uintptr_t)pActor;
    pActor = dynamic_cast<Actor*>(TESForm::GetFormByNumericID(id2));
    UInt32 id3 = (UInt32)(uintptr_t)pTargetActor;
    pTargetActor = dynamic_cast<Actor*>(TESForm::GetFormByNumericID(id3));
    UInt8 version = pSaveLoadGame->GetCurrentVersion();
    if (version >= 0x20 && pConversation)
        pConversation->InitLoadGame();
```

```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:2672-2674 (retains pClosesConversation even with null target)
    UInt32 iconversationID = (UInt32)(uintptr_t)pClosesConversation;
    if (iconversationID)
        this->pClosesConversation = dynamic_cast<DialoguePackage*>(TESForm::GetFormByNumericID(iconversationID));
```

```cpp
// src/TESShared/TESObjectREFR.cpp:4266-4287 (GetDistanceFromReference dereferences `this->pParentCell`)
float TESObjectREFR::GetDistanceFromReference(TESObjectREFR* apRef, bool abDisabled)
{
    float fretval = g_fFloatMax;
    if (apRef)
    {
        UInt32 uiFlags = apRef->GetFormFlags();
        uiFlags >>= 11;
        if ((UInt8(uiFlags) & 1) && !abDisabled)
            return fretval;
        if (apRef->GetDelete())
            return fretval;
        bool bSame = false;
        bool bInterior = apRef->pParentCell && pParentCell && (apRef->pParentCell->GetInterior() || pParentCell->GetInterior());
```

```cpp
// src/Oblivion/AI/ProcessLists.cpp:3553-3574 (only checks i < 2 and GetCurrentPackageTarget())
            if (i < 2)
            {
                pproc->RemoveDetectionActor((Actor*)apActor);
                SpectatorPackage* pspecpack = dynamic_cast<SpectatorPackage*>(pactor->GetCurrentAIProcess()->GetPackageThatIsRunning());
                if (pspecpack && pspecpack->pSpecEvent && pspecpack->pSpecEvent->GetLookAtActor() == (TESForm*)apActor)
                    pspecpack->pSpecEvent->SetLookAtActor(0);
                if (pactor->GetCurrentPackageTarget() == apActor
                    || (pproc->GetRunOncePackage() && ((TESPackage*)pproc->GetRunOncePackage())->pPackTarg
                        && ((TESPackage*)pproc->GetRunOncePackage())->GetPackageTarget()->GetTargReference() == apActor))
                {
                    if (pactor->IsinDialogue())
                        pactor->EndDialogue();
                    else if (pactor->GetCurrentPackage()->GetIsCreated())
                        pactor->EndInterruptPackage();
                    else
                    {
                        pproc->pCurrentPackage = 0;
                        pproc->SetRunOncePackage(0);
                    }
                }
```

```cpp
// src/Oblivion/AI/Character.cpp:1624-1650 (EndDialogue also derefs null pconact/ptaract & unchecked processes)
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
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Load Swizzle | `DialoguePackage::InitLoadGame` (`DialoguePackage.cpp:241-251`) | `NO` | Sets `pTalkingActor`, `pActor`, `pTargetActor` to `nullptr` on missing `.esp` FormID without ending/canceling the package or clearing `pPlayer->pClosesConversation`. |
| Player Load Swizzle | `PlayerCharacter::InitLoadGame` (`PlayerCharacter.cpp:2672-2674`) | `NO` | Restores `pClosesConversation` to the `DialoguePackage*` whose `pTargetActor` is `nullptr`. |
| Ctor Deref | `DialoguePackage::DialoguePackage` (`DialoguePackage.cpp:45`) | `NO` | Calls `pPlayer->pClosesConversation->pTargetActor->GetDistanceFromReference(pPlayer, 0)` with no null check on `pTargetActor`; `GetDistanceFromReference` reads `this->pParentCell` (`TESObjectREFR.cpp:4278`). |
| Speak / EndDialogue Derefs | `DialoguePackage::Speak` (`DialoguePackage.cpp:295-396`), `Character::EndDialogue` (`Character.cpp:1628-1650`) | `NO` | Dereferences `pActor`, `pTargetActor`, and `GetCurrentAIProcess()` without null checks (note `EndDialogue` checks `if (pconact->GetCurrentAIProcess())` at `:1647` *after* already dereferencing it at `:1629` and `:1641`). |
| Teardown Scrub | `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3553-3574`) | `PARTIAL` | Only invokes `EndDialogue()` for `i < 2` (`HIGH`/`MIDDLE_HIGH`) and only when `GetCurrentPackageTarget() == apActor`; misses `i >= 2` / disabled actors or non-target `pActor`/`pTalkingActor`. |
| Thread | Main Thread only | `N/A` | Save/load, AI ticks, and conversation start all run on the Main Thread. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..T4`)
- **T0 (Save with active conversation):** With a minimal plugin `.esp` adding an NPC `ModNPC`, stand within 800 units while a vanilla NPC initiates a conversation targeting `ModNPC` (`Character::StartConversation` -> `new DialoguePackage(conv, VanillaNPC, ModNPC)`). `DialoguePackage.cpp:45-46` sets `pPlayer->pClosesConversation = pdpack`. Save the game (`save conv_test`).
- **T1 (Remove plugin & load):** Disable the `.esp` and load `conv_test.ess`.
- **T2 (Null swizzle):** `DialoguePackage::InitLoadGame()` (`DialoguePackage.cpp:248-249`) calls `TESForm::GetFormByNumericID(id3)` for `ModNPC` -> returns `nullptr`, leaving `pdpack->pTargetActor == nullptr`. `PlayerCharacter::InitLoadGame()` (`PlayerCharacter.cpp:2672-2674`) resolves `pPlayer->pClosesConversation = pdpack`.
- **T3 (Fault path A — AI tick / EndDialogue):** On the first AI frame where `VanillaNPC` ticks `ProcessDialogue` (`HighProcess.cpp:2818-2873` -> `pdpack->Speak(1)` or `EndDialogue`), dereferencing `pTargetActor` (`ptargetcon->GetLocationOnReference()` / `ptaract->GetAnimation()`) faults immediately with `0xC0000005`.
- **T4 (Fault path B — Ctor):** If `VanillaNPC` is not in the current cell (so `pdpack` stays in `pPlayer->pClosesConversation`), as soon as any two NPCs start a conversation within 800 units of the player, `DialoguePackage::DialoguePackage` (`DialoguePackage.cpp:45`) calls `pPlayer->pClosesConversation->pTargetActor->GetDistanceFromReference(pPlayer, 0)` -> immediate `0xC0000005` null read at `TESObjectREFR.cpp:4278` (`this->pParentCell`).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `HighProcess::ProcessDialogue` (`HighProcess.cpp:2816-2860`) and `MiddleHighProcess::ProcessDialogue` (`MiddleHighProcess.cpp:1200-1215`) also dereference `pconact` (`GetActorStartedConversation()`) and `ptargetcon` (`GetTargetOfConversation()`) without null checks.
- **Sink Call-Site Siblings:** `DialoguePackage::~DialoguePackage` (`DialoguePackage.cpp:101-102`) clears `pPlayer->pClosesConversation`, but only when the package is actually destroyed—not when `InitLoadGame` fails to resolve `pTargetActor` or `pActor`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- For the `PB-001` UAF sub-claim (`L06`): when both conversants are in `HIGH`/`MIDDLE_HIGH` and neither has been disabled/switched off `DialoguePackage`, `~Actor` calls `EndInterruptPackage()` -> `EndDialogue()`, which tears down `pdpack` for both actors and clears `pPlayer->pClosesConversation`. Thus the UAF path specifically requires one conversant to have lost its `DialoguePackage` or process (or dropped to `i >= 2` / disabled) before the other `0xFFxxxxxx` conversant is freed via `pcb`.
- By contrast, the `PB-012` missing-plugin `InitLoadGame` null-dereference (`L14` + `DialoguePackage::Speak` / `Character::EndDialogue`) is 100% deterministic with zero process-level timing dependency.

---
