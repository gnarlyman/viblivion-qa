## EVIDENCE_PACKET: PKT-w71c2a-06

### 1. Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2a-06`
- **Source Lead(s):** `L-w7-1c2a-09`
- **Slice / Audit Unit:** `AU-1C-2a` / `AU-1C-2-1`
- **Primary Location:** `src/Oblivion/AI/Actor.cpp:3530-3614` (`Actor::Revert`), `3481-3511` (`Actor::SaveGame`), `src/Oblivion/AI/ProcessLists.cpp:3509-3600` (`ProcessLists::ReferDestructorNullOut`)
- **Bug Class & Severity:** `PB-001` (`HIGH`, also `PB-003`)
- **Invariant Axes:** `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`
- **Dedup / Open PR Status:** `NONE` (distinct from `S-108` which covers `ExtraPackage::pTarg` & `ExtraFollower::pActorlist`; `Actor::GetSaveSize` `:3360-3410` UInt16 wrap is noted as a sibling to `S-1`/`S-59`/`S-85`; untouched by `fork#16`, `fork#41`, `fork#43`, `#115`)

### 2. Defect Claim & Violated Invariant
`Actor` stores three raw non-refcounted form pointers — `Actor* pMyKiller` (`Actor.h:1533`), `Actor* pDialogueItemTarget` (`Actor.h:1568`), and `TESActorBase* pTemplateActorBase` (`Actor.h:1557`) — that are serialized directly in `Actor::SaveGame` (`Actor.cpp:3483-3484`, `:3490-3491`, `:3507-3508`) by dereferencing `->GetFormID()`. Two compounding lifetime flaws allow these raw pointers to dangle to freed heap memory:
1. **`Actor::Revert` (`Actor.cpp:3530-3614`) clears `pAddMovementBlocked = 0` (`:3607`) and calls `GetOffHorseQuick()` (`:3533`), but NEVER clears `pMyKiller`, `pDialogueItemTarget`, or `pTemplateActorBase`.**
2. **`ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3509-3600`) only scans actors currently linked into the 5 active process lists (`HIGH`, `MIDDLE_HIGH`, `MIDDLE_LOW`, `LOW`, `TempShouldMoveList`) — and for `pMyKiller`, also skips any actor with `!pproc` (`:3541`) — while NEVER scrubbing `pTemplateActorBase` at all.**

When a persistent actor `A` is killed by a dynamic `0xFFxxxxxx` actor `B` (setting `A->pMyKiller = B` at `Actor.cpp:14369`) — or has `A->pDialogueItemTarget = B` — and `A` is subsequently disabled (`TESObjectREFR::Disable()` unlinks `A` from all process lists and deletes `A->pCurrentProcess`), destroying `B` (via summon expiry, `B.disable` + `pcb`, or `TESSaveLoadGame::RevertForm` -> `DeleteForm(B)` during `LoadGame`) runs `ReferDestructorNullOut(B)` which completely misses `A`. Even if `LoadGame` reverts `A` via `TESSaveLoadGame::RevertForm(A)` -> `Actor::Revert`, `A->pMyKiller` / `A->pDialogueItemTarget` remains a dangling pointer to freed `B`. The next `save` executes `this->pMyKiller->GetFormID()` (`Actor.cpp:3484`) or `this->pDialogueItemTarget->GetFormID()` (`Actor.cpp:3508`), faulting immediately (`0xC0000005` UAF under `--guard-heap 1`).
*(Secondary note: `Actor::GetSaveSize` `:3360-3410` also accumulates `DispModifierList` and `CastPowers.ItemsInList() * 8` into unsaturated `UInt16 isize`, sibling to `S-1`/`S-59`/`S-85`.)*

### 3. Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
**Primary Site 1 (`src/Oblivion/AI/Actor.cpp:3580-3614`, `Actor::Revert`):**
```cpp
    MobileObject::Revert(aiFlags);
    if (aiFlags & CHANGE_ACTOR_DISPOSITION_MODIFIERS)
    {
        BSSimpleList<DispositionModifier*>* pmodlist = &DispModifierList;
        while (pmodlist && !pmodlist->IsEmpty())
        {
            delete pmodlist->m_item;
            pmodlist->RemoveHead();
        }
    }
    if (aiFlags & CHANGE_ACTOR_SCRIPT_MODIFIERS)
        pScriptModifiers.Revert();
    if (pSaveLoadGame->GetRevertBefore())
    {
        ResetFaceData();
        if (GetCurrentAIProcess())
        {
            BSFaceGenAnimationData* panimData = this->pCurrentProcess->GetFaceAnimationData(this);
            if (panimData)
                panimData->SetDead(0, 1);
        }
        DeleteCastPowers();
        bMurderAlarm = 0;
        pAddMovementBlocked = 0;
        iVisFlags = 0;
        bWasInFrustum = 1;
        bSetOnDeath = 0;
        bInWater = 0;
        bDeadFlag = 0;
    }
}
```

**Primary Site 2 (`src/Oblivion/AI/Actor.cpp:3481-3511`, `Actor::SaveGame`):**
```cpp
    if (pSaveLoadGame->GetCurrentVersion() >= 0x32)
    {
        UInt32 imyKillerID = 0;
        if (pMyKiller)
            imyKillerID = this->pMyKiller->GetFormID();
        SaveNumericID(&imyKillerID, 4);
    }
    if (pSaveLoadGame->GetCurrentVersion() >= 0x3C)
    {
        UInt32 itemplateActorBaseID = 0;
        if (pTemplateActorBase)
            itemplateActorBaseID = this->pTemplateActorBase->GetFormID();
        SaveNumericID(&itemplateActorBaseID, 4);
    }
...
    if (pSaveLoadGame->GetCurrentVersion() >= 0x61)
    {
        UInt32 idialogueItemTargetID = 0;
        if (pDialogueItemTarget)
            idialogueItemTargetID = this->pDialogueItemTarget->GetFormID();
        pSaveLoadGame->SaveNumericID(&idialogueItemTargetID, 4);
    }
```

**Multi-Hop Scrubbing Gap (`src/Oblivion/AI/ProcessLists.cpp:3509-3583`, `ReferDestructorNullOut`):**
```cpp
    for (SInt32 i = 0; i < 5; i++)
    {
        BSSimpleList<MobileObject*>* plist;
        if (i == 0) plist = GetReferenceProcessList(PROCESS_TYPE_HIGH)->GetHead();
        else if (i == 1) plist = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_HIGH)->GetHead();
        else if (i == 2) plist = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_LOW)->GetHead();
        else if (i == 3) plist = GetReferenceProcessList(PROCESS_TYPE_LOW)->GetHead();
        else plist = (BSSimpleList<MobileObject*>*)&TempShouldMoveList;
        for (; plist && !plist->IsEmpty(); plist = plist->m_pkNext)
        {
            ...
            BaseProcess* pproc = pactor->GetCurrentAIProcess();
            if (pactor->GetDialogueItemTarget() == apActor)
                pactor->SetDialogueItemTarget(0);
            ...
            if (!pproc)
                continue;
            ...
            if (pactor->pMyKiller == apActor)
                pactor->pMyKiller = 0;
```
- `TESObjectREFR::Disable()` (`TESObjectREFR.cpp:6075-6089`) unlinks `this` from `g_processManager` and sets `pCurrentProcess = 0`, permanently hiding disabled persistent actors from `ReferDestructorNullOut`.

### 4. Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-001` (Valid two-phase FormID swizzle):** Disproven — this is a live raw `Actor*` dangling across `Disable()` + `~Actor()` and across `Actor::Revert()` (when `A` has no change record in the loaded save, `LoadGame`/`InitLoadGame` never run on `A`, leaving the stale raw pointer intact).
- **`FP-003` (Dead preprocessor branch):** Active unconditional code in `Oblivion64.exe`.
- **`FP-004` (Caller-enforced invariant):** Disproven — disabling a dead persistent NPC (standard quest cleanup) and purging or expiring its `0xFFxxxxxx` killer (summoned creature / `PlaceAtMe` NPC) is completely legal gameplay.
- **`FP-009` / `FP-010`:** Checked and not applicable (`pMyKiller` / `pDialogueItemTarget` live directly on `Actor`, not `ActiveEffectList`, and `0xFFxxxxxx` actors are freed on summon expiry / `pcb` / `RevertForm`).

### 5. Minimal Stage-4 Runtime Repro Sketch
1. Launch `Oblivion64.exe --guard-heap 1` from any save; create an early baseline save (`save base_clean`).
2. Locate a persistent non-essential NPC `A` (e.g., an Imperial City NPC) and spawn a dynamic `0xFFxxxxxx` actor `B` via `player.placeatme <NPC_or_Creature_BaseID> 1`.
3. Have `B` kill `A` (e.g., `B.startcombat A`, or console `A.kill B`), setting `A->pMyKiller = B`.
4. Disable `A` (`A.disable` — unlinks `A` from `g_processManager` and clears `A->pCurrentProcess`).
5. Destroy `B` (`B.disable`, `coc TestingHall`, `pcb` — frees `B` while `ReferDestructorNullOut(B)` misses disabled `A`).
6. Execute `save uaf_test` (or `load base_clean` — which calls `RevertForm(A)` -> `Actor::Revert` without clearing `pMyKiller` — then trigger a change on `A` and `save uaf_test`).
7. Observe deterministic `0xC0000005` UAF read AV at `Actor::SaveGame` (`Actor.cpp:3484` `this->pMyKiller->GetFormID()`).

---
