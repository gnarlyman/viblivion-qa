## EVIDENCE_PACKET: PKT-w81c4hpa-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpa-05`
- **Merged Stage-1 Leads:** `["w8_1c4_hpa-L08"]`
- **Playbook Rule & Axes:** `PB-003`, `PB-012` (`SAVELOAD_SYMMETRY`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:4713-4722` (`HighProcess::LoadGame`) & `src/TESShared/TESSaveLoadGame.cpp:4155-4196` (`TESSaveLoadGame::LoadAnimationForReference`)
- **Impact Class:** `UAF_CRASH` (`NULL_DEREF_CRASH`)
- **`pr_relation`:** `NONE` *(Untouched by PR `#115`/`fork#16`; distinct from `S-71` `m_pBuffer` race in `RestoreSavedAnimationData`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Two-phase pointer-sentinel serialization (`FP-001`) is ONLY safe when `InitLoadGame` unconditionally resolves or clears the sentinel on every load path and nothing can dereference the sentinel (or fail to resolve it). `HighProcess::LoadGame` (`4713-4722`) stores a raw low-address integer sentinel `this->pAnimSeq = (BSAnimGroupSequence*)(csequenceIndex + 5)` (`0x5..0x9`, or sign-extended negative value for `signed char` `>= 0x80`) when `CHANGE_REFR_ANIMATION` is set, and `HighProcess::InitLoadGame` **never** resolves it — deferring resolution to `ExtraDataList::RestoreSavedAnimationData` -> `TESSaveLoadGame::LoadAnimationForReference` (`TESSaveLoadGame.cpp:4170-4196`). That deferred swizzle breaks in two concrete ways:
1. If `Animation::LoadAnimation` (`Animation.cpp:3655-3660`) reads `isize == 0` (no queued animation buffer), `LoadAnimationForReference` **never runs**, leaving `pAnimSeq == (BSAnimGroupSequence*)(csequenceIndex + 5)` permanently until `Actor.cpp:14850` dereferences `pCurrentProcess->GetAnimActionAnimSeq()->GetState()` (`0xC0000005` on low-VA `0x5..0x9`).
2. When `LoadAnimationForReference` *does* run, line `4186` guards `if (panimation) panimation->LoadGame(apRef);`, yet line `4192` unconditionally dereferences `panimation->GetCurrentSequence(...)` when `uiSequence != 0` (`0xC0000005` on null `panimation`, plus unchecked OOB `ANIM_GROUP_SECTION` index if `csequenceIndex` is outside `0..4`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **Sentinel write in `HighProcess::LoadGame` (`src/Oblivion/AI/HighProcess.cpp:4713-4722`):**
```cpp
    pAnimSeq = 0;
    if (aiFlags & CHANGE_REFR_ANIMATION)
    {
        char csequenceIndex;
        pSaveLoadGame->LoadGameData(&csequenceIndex, 1);
        if ((UInt8)csequenceIndex == 0xFF)
            this->pAnimSeq = 0;
        else
            this->pAnimSeq = (BSAnimGroupSequence*)(csequenceIndex + 5);
    }
```

2. **`MiddleHighProcess::LoadGame` (`src/Oblivion/AI/MiddleHighProcess.cpp:2078-2079`) -> `Animation::LoadAnimation` (`src/TESShared/Animation.cpp:3655-3661`):**
```cpp
    if (aiFlags & CHANGE_REFR_ANIMATION)
        Animation::LoadAnimation((Actor*)pmob, pAnimation);
```
```cpp
void Animation::LoadAnimation(TESObjectREFR* apRef, Animation* apAnimation)
{
    UInt16 isize;
    pSaveLoadGame->LoadGameData(&isize, 2);
    if (isize)
        pSaveLoadGame->QueueAnimationLoad(apRef, isize);
}
```

3. **Deferred swizzle omits `if (panimation)` guard (`src/TESShared/TESSaveLoadGame.cpp:4155-4196`):**
```cpp
{
    Animation* panimation;
    if (apRef == (TESObjectREFR*)pPlayer)
    {
        if (aiFormID)
            panimation = pPlayer->GetAnimation(false);
        else
            panimation = pPlayer->GetAnimation(true);
    }
    else
    {
        panimation = apRef->GetAnimation();
    }
    MobileObject* pmob = dynamic_cast<MobileObject*>(apRef);
    HighProcess* phighProcess = 0;
    SInt32 sanimAction = -1;
    uintptr_t uiSequence = 0;
    if (pmob && aiFormID)
    {
        phighProcess = dynamic_cast<HighProcess*>(pmob->GetCurrentAIProcess());
        if (phighProcess)
        {
            sanimAction = phighProcess->GetAnimAction();
            uiSequence = (uintptr_t)phighProcess->GetAnimActionAnimSeq();
        }
    }
    UInt8* ptempBuffer = (UInt8*)m_pBuffer;
    m_pBuffer = (UInt8*)apBuffer;
    QueuedBufferHeader header;
    pSaveLoadGame->LoadGameData(&header, 2);
    if (panimation)
        panimation->LoadGame(apRef);
    if ((UInt8*)apBuffer + header.iSize + 2 != m_pBuffer)
        MessageHandler::pHandler->Assert("LoadAnimations() call did not properly empty buffer.");
    m_pBuffer = ptempBuffer;
    if (phighProcess)
    {
        if (uiSequence)
            uiSequence = (uintptr_t)panimation->GetCurrentSequence((ANIM_GROUP_SECTION)((char)(uiSequence - 5)));
        BSAnimGroupSequence* pseq = (BSAnimGroupSequence*)uiSequence;
        phighProcess->SetAnimAction((ANIMATION_ACTION)sanimAction, pseq);
    }
}
```

4. **Crash dereference of unswizzled `pAnimSeq` (`src/Oblivion/AI/Actor.cpp:14848-14869`):**
```cpp
    if (GetAnimAction() != ANIM_ACTION_NONE)
    {
        if (!pCurrentProcess->GetAnimActionAnimSeq() || !pCurrentProcess->GetAnimActionAnimSeq()->GetState())
        {
...
        }
        else
        {
            switch (GetAnimAction())
            {
            case ANIM_ACTION_ATTACK:
            {
                UInt32 uiType =
                    animGroupInfo[pCurrentProcess->GetAnimActionAnimSeq()->GetAnimGroup()->GetType()].eSectionLayer;
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Write | `HighProcess::LoadGame` (`HighProcess.cpp:4721`) | `NO` | Stores raw integer `(BSAnimGroupSequence*)(csequenceIndex + 5)` (signed `char`, unchecked range). |
| Swizzle (`InitLoadGame`) | `HighProcess::InitLoadGame` (`HighProcess.cpp:1964-2018`) | `NO` | Never resolves or clears `pAnimSeq`. |
| Queue Gate | `Animation::LoadAnimation` (`Animation.cpp:3655-3660`) | `NO` | Skips `QueueAnimationLoad` when `isize == 0`, permanently stranding `pAnimSeq` as `0x5..0x9`. |
| Deferred Swizzle | `TESSaveLoadGame::LoadAnimationForReference` (`TESSaveLoadGame.cpp:4186-4195`) | `NO` | Checks `if (panimation)` at `:4186`, then dereferences `panimation->GetCurrentSequence(...)` unchecked at `:4192` with unchecked `ANIM_GROUP_SECTION` cast. |
| Deref | `Actor::PickAnimations` (`Actor.cpp:14850, 14867`) | `NO` | Calls `pCurrentProcess->GetAnimActionAnimSeq()->GetState()` directly on `pAnimSeq`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (Stranded sentinel / `isize == 0` or pre-3D tick):** A savegame has `CHANGE_REFR_ANIMATION` set on a `HighProcess` actor with `csequenceIndex` in `0..4` (e.g., saved mid-attack/block) and either `isize == 0` in the animation chunk or `RestoreSavedAnimationData` delayed/uninvoked (missing `pAnimationBuffer` or actor without `panimation`).
- **T1:** `HighProcess::LoadGame` (`4721`) writes `pAnimSeq = (BSAnimGroupSequence*)(csequenceIndex + 5)` (`0x5..0x9`). `HighProcess::InitLoadGame` leaves it untouched.
- **T2 (Fault A — `panimation == nullptr`):** When 3D load triggers `ExtraDataList::RestoreSavedAnimationData` -> `LoadAnimationForReference` (`TESSaveLoadGame.cpp:4186-4192`) on an actor whose `GetAnimation()` returned `nullptr` (e.g., failed/missing skeleton), line `4192` dereferences `panimation->GetCurrentSequence(...)` -> `0xC0000005`.
- **T2' (Fault B — stranded sentinel):** If `isize == 0` skipped `QueueAnimationLoad`, `LoadAnimationForReference` never runs; on the next animation update with `sAnimAction != ANIM_ACTION_NONE`, `Actor.cpp:14850` calls `((BSAnimGroupSequence*)0x5)->GetState()` -> `0xC0000005`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `HighProcess::SaveGame` (`HighProcess.cpp:4543-4554`) safely writes `csequenceIndex = 0xFF` when `!GetAnimation() || !pAnimSeq`, so benign vanilla saves only write `0..4` when `GetAnimation()` was non-null at save time; however, modified/corrupted `.ess` saves (or saves loaded after a skeleton/mod change causes `GetAnimation() == nullptr`) hit both Failure A and Failure B.
- **Sink Call-Site Siblings:** `ExtraDataList::RestoreSavedAnimationData` (`ExtraDataList.cpp:3894-3910`, already linked to `S-71` for unlocked `m_pBuffer` mutation from `BackgroundCloneThread`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Counter-argument 1 (Vanilla save symmetry):** In an uncorrupted vanilla `.ess`, `HighProcess::SaveGame` (`4546`) only writes `csequenceIndex != 0xFF` if `GetAnimation() != nullptr`, in which case `MiddleHighProcess::SaveGame` (`MiddleHighProcess.cpp:3111`) also writes a non-empty animation block (`isize > 0`), so `QueueAnimationLoad` normally fires. Thus Failure A (`isize == 0`) primarily triggers on crafted/corrupted `.ess` files or if `Load3D`/background animation restore fails or races `Actor::PickAnimations`, while Failure B (`panimation == nullptr` at `TESSaveLoadGame.cpp:4192`) triggers whenever an actor's skeleton/animation fails to load on reload (e.g., missing mod skeleton).
- **Counter-argument 2 (`Actor.cpp:14850` precondition):** `Actor::PickAnimations` (`14842`) dereferences `panim` before line `14850`, so `Actor::PickAnimations` only executes once `panim != nullptr`; if `Load3D` attaches `Animation*` cleanly via `RestoreSavedAnimationData`, `pAnimSeq` is swizzled before `PickAnimations` runs unless `isize == 0` or `ExtraSavedMovementData` was purged.

---
