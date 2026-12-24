## EVIDENCE_PACKET: PKT-w81c4hpa-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpa-02`
- **Merged Stage-1 Leads:** `["w8_1c4_hpa-L02", "w8_1c4_hpa-L12"]`
- **Playbook Rule & Axes:** `PB-001`, `PB-003` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.h:765, 806, 876` & `src/Oblivion/AI/HighProcess.cpp:1964-2096, 4510-4520, 11283, 11365` & `src/Oblivion/AI/ProcessLists.cpp:3495-3630` (`HighProcess::SaveGame` / `FadeUpdate` / `Revert` / `InitLoadGame` / `ProcessLists::ReferDestructorNullOut`)
- **Impact Class:** `UAF_CRASH` (`SAVE_CORRUPTION`, `STATE_CORRUPTION`)
- **`pr_relation`:** `NONE` *(Neither PR `#115` nor `fork#16` touches these fields; distinct from `S-4`/`G-167` `EXTRA_HEAD_TRACK_TARGET`, `S-108` `ExtraPackage`/`ExtraFollower`, `S-126` `Actor::pMyKiller`/`pDialogueItemTarget`, and `S-136` `PlayerCharacter` raw pointers.)*

### Block 2: Defect Claim & Violated Engine Invariant
Every non-owning raw `TESObjectREFR*` stored on `HighProcess` and dereferenced during `SaveGame` or AI ticks MUST be scrubbed when the referenced form is destroyed (`~TESObjectREFR` -> `ProcessLists::ReferDestructorNullOut`) and cleared on world `Revert`. Three serialized `HighProcess` raw pointers — **`pGreetActor`** (`0x218`), **`plastDetected`** (`0x1A4`), and **`pTeleportFadeRef`** (`0x2C4`) — have **zero** scrub paths in `ProcessLists::ReferDestructorNullOut` (or anywhere else during ref deletion) AND are **never cleared** in `HighProcess::Revert`. When a dynamic (`0xFFxxxxxx`, e.g., `PlaceAtMe`/summoned/leveled) or deleted pointee is freed, `HighProcess::SaveGame` (`4510-4520`) immediately dereferences the freed pointer via `((TESForm*)ptr)->GetFormID()` (`0xC0000005` UAF under `--guard-heap 1` or garbage FormID in `.ess`), and `HighProcess::FadeUpdate` (`11365-11368`) calls virtual `ptempref->Activate(...)` on freed `pTeleportFadeRef`. Compounding this, `HighProcess::Revert` omits clearing `pDialogTarget`, `pDetectedActorList`, and `TempDetectList` (and leaks `pgreettopic`, `pLipSynicAnim`, and the `pLeveledSpellList` container shell), while `HighProcess::InitLoadGame` (`2004-2009`) leaves `HeadTrackingTargetFlags[i] == true` when `GetFormByNumericID` resolves a deleted/missing-plugin ref to `nullptr`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **Raw pointer declarations (`src/Oblivion/AI/HighProcess.h:759-766, 806, 875-878`):**
```cpp
    BSSimpleList<DetectionState*>* pDetectedActorList; // 18C. Name src: OR PDB
    BSSimpleList<TESObjectREFR*> TempDetectList; // 190. Name src: OR PDB
    float fDetectListTimer;                       // 198. Name src: OR PDB
    float fIdleChatterTimer;                       // 19C. Name src: OR PDB
    bool bSayGoodByePlayer;                       // 1A0. Name src: OR PDB
    UInt8 pad1A1[0x3];                  // 1A1. Name src: inferred
    TESObjectREFR* plastDetected;                      // 1A4. Name src: OR PDB
```
```cpp
    TESObjectREFR* pGreetActor;                      // 218. Name src: OR PDB
```
```cpp
    float fFadeAlpha;                       // 2C0 fade timer. Name src: OR PDB
    TESObjectREFR* pTeleportFadeRef;                      // 2C4. Name src: OR PDB
    TESObjectREFR* HeadTrackingTargets[5]; // 2C8. Name src: OR PDB
    bool HeadTrackingTargetFlags[5];    // 2DC. Name src: OR PDB
```

2. **Write sites (`HighProcess.cpp:342-345`, `4368-4369`, `10724-10725`, `11278-11284`):**
```cpp
void HighProcess::SetLastGreeted(TESObjectREFR* apRef)
{
    pGreetActor = apRef;
}
```
```cpp
            if (ptarget && !ptarget->GetDisabled())
                ((Actor*)ptarget)->GetCurrentAIProcess()->SetLastGreeted(apActor);
```
```cpp
            if (EnterCombat(apActor, ptargetact, abflag, 0, 0, abflag, 0, 0, 0, 1))
                plastDetected = (TESObjectREFR*)ptargetact;
```
```cpp
void HighProcess::FadeOut(Actor* apActor, TESObjectREFR* apRef, bool abTeleport)
{
    if (eFadeState == 6 || eFadeState == 5)
        return;
    eFadeState = (BaseProcess::FADE_STATE)((abTeleport != 0) * 2 + 2);
    if (apRef)
        pTeleportFadeRef = (TESObjectREFR*)apRef;
```

3. **Teardown sink omits all three pointers (`src/Oblivion/AI/ProcessLists.cpp:3554-3616`):**
```cpp
            if (i < 2)
            {
                pproc->RemoveDetectionActor((Actor*)apActor);
                SpectatorPackage* pspecpack = dynamic_cast<SpectatorPackage*>(pactor->GetCurrentAIProcess()->GetPackageThatIsRunning());
                if (pspecpack && pspecpack->pSpecEvent && pspecpack->pSpecEvent->GetLookAtActor() == (TESForm*)apActor)
                    pspecpack->pSpecEvent->SetLookAtActor(0);
...
                pactor->CheckDeletedCaster(apActor->GetMagicCaster());
                if (i < 1)
                    pproc->RemoveHeadTrackTarget(apActor);
            }
...
            if (pactor->GetCurrentAIProcess() && apActor->IsActor())
            {
                if (pactor->GetCurrentAIProcess()->GetDesiredTarget() == static_cast<MagicTarget*>((Actor*)apActor))
                    pactor->GetCurrentAIProcess()->SetDesiredTarget(0);
                if (!pactor->GetCurrentAIProcess()->GetProcessLevel() && ((HighProcess*)pactor->GetCurrentAIProcess())->GetDialogTarget() == (Actor*)apActor)
                    ((HighProcess*)pactor->GetCurrentAIProcess())->pDialogTarget = 0;
            }
```
*(No reference to `pGreetActor`/`SetLastGreeted`, `plastDetected`, or `pTeleportFadeRef` exists anywhere in `ProcessLists.cpp` or `~TESObjectREFR`.)*

4. **UAF dereference sinks (`src/Oblivion/AI/HighProcess.cpp:4509-4520` and `11361-11368`):**
```cpp
    UInt32 igreetActorID = 0;
    if (pGreetActor)
        igreetActorID = ((TESForm*)this->pGreetActor)->GetFormID();
    pSaveLoadGame->SaveNumericID(&igreetActorID, 4);
    UInt32 ilastDetectedID = 0;
    if (plastDetected)
        ilastDetectedID = ((TESForm*)this->plastDetected)->GetFormID();
    pSaveLoadGame->SaveNumericID(&ilastDetectedID, 4);
    UInt32 iteleportFadeRefID = 0;
    if (pTeleportFadeRef)
        iteleportFadeRefID = ((TESForm*)pTeleportFadeRef)->GetFormID();
    pSaveLoadGame->SaveNumericID(&iteleportFadeRefID, 4);
```
```cpp
        if (fAlpha < 0.0f)
        {
            fFadeAlpha = 0.0f;
            TESObjectREFR* ptempref = (TESObjectREFR*)pTeleportFadeRef;
            pTeleportFadeRef = 0;
            if (ptempref)
                ptempref->Activate(apActor, 0, 0, 1);
```

5. **Paired `InitLoadGame` flag-wedge & `Revert` missing clears (`src/Oblivion/AI/HighProcess.cpp:2002-2096`):**
```cpp
    if (pSaveLoadGame->GetCurrentVersion() >= 0x5A)
    {
        for (SInt32 i = 0; i < 5; i++)
        {
            UInt32 itargetID = (UInt32)(uintptr_t)HeadTrackingTargets[i];
            if (itargetID)
                HeadTrackingTargets[i] = dynamic_cast<TESObjectREFR*>(TESForm::GetFormByNumericID(itargetID));
        }
        UInt32 ilastTargetID = (UInt32)(uintptr_t)pLastTarget;
        if (ilastTargetID)
            this->pLastTarget = (TESObjectREFR*)dynamic_cast<TESObjectREFR*>(TESForm::GetFormByNumericID(ilastTargetID));
    }
```
```cpp
void HighProcess::Revert(UInt32 aiFlags, MobileObject* pmob)
{
    ...
    if (pSaveLoadGame->GetRevertBefore())
    {
        ...
        pgreettopic = 0;
        ...
        pLipSynicAnim = 0;
        ...
        for (SInt32 i = 0; i < 5; i++)
        {
            HeadTrackingTargets[i] = 0;
            HeadTrackingTargetFlags[i] = false;
        }
        ...
        pLastTarget = 0;
        bForceRotate = 0;
        BSSimpleList<SpellItem*>* list = pLeveledSpellList;
        if (list)
        {
            list->RemoveAll();
            this->pLeveledSpellList = 0;
        }
        pArraylastFourObjects[0] = 0;
        pArraylastFourObjects[1] = 0;
        pArraylastFourObjects[2] = 0;
        pArraylastFourObjects[3] = 0;
        if (pactor)
            FreeUpSpecialIdle(pactor);
    }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Write | `HighProcess::ProcessGreet` -> `SetLastGreeted` (`HighProcess.cpp:4369, 4402, 344`) | `NO` | Sets `ptarget->pGreetActor = apActor`; line `4459` only clears `pHeadingTarget`'s `pGreetActor` on normal greet finish, never if `apActor` dies/deletes/turns away. |
| Write | `HighProcess::DetectActor` / `RunDetection` (`HighProcess.cpp:10725, 11029`) | `NO` | Sets `plastDetected = ptargetact` / `pPlayer`; only reset if `RunDetection` runs again (`11247`), which does not run when detection is paused, actor is dead/unconscious, or before immediate `save`. |
| Write | `HighProcess::FadeOut` (`HighProcess.cpp:11283`) | `NO` | Stores raw `pTeleportFadeRef = apRef`. |
| Sink (Delete) | `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3495-3630`) | `NO` | Scrubs `pDetectedActorList`, `HeadTrackingTargets` (non-player only), `pDialogTarget`, `pTarget`, `pCurrentFurniture`, but **never** scrubs `pGreetActor`, `plastDetected`, or `pTeleportFadeRef`. |
| Sink (Revert) | `HighProcess::Revert` (`HighProcess.cpp:2024-2096`) | `NO` | Never clears `pGreetActor`, `plastDetected`, `pTeleportFadeRef`, `pDialogTarget`, `pDetectedActorList`, or `TempDetectList`; nulls `pgreettopic`, `pLipSynicAnim`, `pLeveledSpellList` without `delete`. |
| Deref | `HighProcess::SaveGame` (`HighProcess.cpp:4510-4520`) | `NO` | Calls `((TESForm*)ptr)->GetFormID()` on all three pointers. |
| Deref | `HighProcess::FadeUpdate` (`HighProcess.cpp:11365-11368`) | `NO` | Calls virtual `ptempref->Activate(apActor, 0, 0, 1)` on `pTeleportFadeRef`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (`pGreetActor` UAF on `pPlayer` or NPC):** A dynamic `0xFFxxxxxx` NPC (spawned via `PlaceAtMe` or leveled spawn) greets `pPlayer` (or another persistent NPC) in `HighProcess::ProcessGreet` (`HighProcess.cpp:4369` / `4402`), setting `pPlayer->GetCurrentAIProcess()->pGreetActor = pSpawnedNPC`.
- **T1:** Before `pSpawnedNPC` completes its greeting cleanly while still head-tracking `pPlayer`, `pSpawnedNPC` is killed/disabled and purged via `pcb` (`UnLoadAllTempData`) or cell eviction, invoking `~TESObjectREFR` -> `ProcessLists::ReferDestructorNullOut(pSpawnedNPC)`.
- **T2:** `ReferDestructorNullOut` (`ProcessLists.cpp:3495-3630`) never clears `pGreetActor` on `pPlayer` (or any other actor). `pSpawnedNPC` is freed and its guard-heap page unmapped (`--guard-heap 1`).
- **T3 (Fault):** The player executes `save` -> `PlayerCharacter::SaveGame` -> `HighProcess::SaveGame` (`HighProcess.cpp:4510-4511`) executes `((TESForm*)this->pGreetActor)->GetFormID()` -> immediate `0xC0000005` UAF crash (or corrupt `.ess` FormID without guard heap).
- **T0'–T3' (`plastDetected` / `pTeleportFadeRef`):** Identical sequence when an NPC enters combat with a `0xFFxxxxxx` summoned/placed actor via `DetectActor` (`10725`, setting `plastDetected`) or begins fading through a dynamic door/marker via `FadeOut` (`11283`, setting `pTeleportFadeRef`), the pointee is destroyed, and `SaveGame` (`4514-4519`) or `FadeUpdate` (`11368`) dereferences the freed pointer.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3495-3510`) also omits `pPlayer->GetCurrentAIProcess()->RemoveHeadTrackTarget(apActor)` and `pPlayer->GetCurrentAIProcess()->pDialogTarget = 0` (`pPlayer` is removed from `HighReferenceProcessList` at `PlayerCharacter.cpp:4446`, overlapping `S-108`/`RIP-007`). `HighProcess::TempDetectList` and `pArraylastFourObjects[4]` are also never scrubbed in `ReferDestructorNullOut`, though they are only compared by pointer equality (`IsInList`, `==`), risking ABA pointer-reuse logic bugs rather than direct deref UAFs.
- **Sink Call-Site Siblings:** `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3495-3630`), `HighProcess::Revert` (`HighProcess.cpp:2024-2096`), and `HighProcess::InitLoadGame` (`HighProcess.cpp:2004-2009`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Counter-argument 1 (`plastDetected` reset cadence):** `HighProcess::RunDetection` resets `this->plastDetected = 0;` at `HighProcess.cpp:11247` each time it runs. However, if the actor detects a `0xFFxxxxxx` actor (`10725`), enters combat/dies/becomes unconscious/disabled or `bRunDetection` is off, or the pointee is deleted/evicted before the actor's next `RunDetection` tick (or on the same frame via script/console `pcb` + `save`), `plastDetected` remains dangling into `SaveGame`.
- **Counter-argument 2 (`pGreetActor` on `pPlayer`):** `pPlayer` is permanently in `PROCESS_TYPE_HIGH` (`HighProcess`) and NEVER downgraded to `MiddleHigh`/`Low`, so a stale `pGreetActor` on `pPlayer` persists indefinitely across cells, `pcb`, and hours of play until another actor greets `pPlayer` cleanly — making the `pGreetActor` `SaveGame` UAF trivial to trigger reliably!
- **Counter-argument 3 (`HighProcess::Revert` without `LoadGame`):** During `LoadGame`, persistent actors that were changed in the current session have `Revert` called; if the target save does NOT have a change record for that actor, `HighProcess::LoadGame` does NOT run after `Revert`, leaving pre-load pointers in `pGreetActor`, `plastDetected`, `pTeleportFadeRef`, `pDialogTarget`, and `pDetectedActorList` dangling into destroyed pre-load dynamic refs.

---
