## EVIDENCE_PACKET: PKT-w71c2b-05

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2b-05`
- **Source Leads:** `L-w7-1c2b-12`
- **Primary File / Symbol:** `src/Oblivion/AI/Actor.cpp:9243-9287` (`Actor::MoveActorAndFollowers`)
- **Rule / Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Severity:** `HIGH`
- **PR Relation:** `NONE`
- **Dedup Check:** Distinct from `S-108` (`ExtraFollower` UAF in `SaveGame` after actor deletion). Here the crash occurs on live disabled or unloaded-cell followers inside `Actor::MoveActorAndFollowers`.

### (2) Defect Claim & Violated Invariant
- **Defect:** `Actor::MoveActorAndFollowers(TESObjectREFR* apMarker)` (`Actor.cpp:9243-9287`) walks `this` and every actor in `m_Extra.GetFollowerExtra()->pActorlist` and dereferences two nullable pointers without guards:
  1. **Unchecked `pactor->pCurrentProcess` (`Actor.cpp:9254`):** `if (pactor->pCurrentProcess->GetSitSleepState() && !pactor->GetHorse())`. When a follower `F` stored in leader `L`'s `ExtraFollower::pActorlist` is disabled (`F.disable`), `TESObjectREFR::Disable()` (`TESObjectREFR.cpp:6072-6086`) deletes `F->pCurrentProcess` and sets `F->pCurrentProcess = 0` without calling `RemoveFollower(F)` on `L`. When `L->MoveActorAndFollowers(...)` runs (on fast travel via `ProcessLists::MoveActorsToReference` at `ProcessLists.cpp:896`, or `MoveFollowersOnToPlayer` at `ProcessLists.cpp:731`), `pactor` advances to `F` (`9279`) and crashes dereferencing `((BaseProcess*)nullptr)->GetSitSleepState()` at line `9254` (note `!F->IsDead(false)` is true for a living disabled follower!).
  2. **Unchecked `pactor->GetAnimation()` (`Actor.cpp:9258`) and `pProcess->GetCurrentFurniture()` (`9257`):** `ProcessLists::MoveActorsToReference()` (`ProcessLists.cpp:866-898`) iterates all four process lists (`HIGH`, `MIDDLE_HIGH`, `MIDDLE_LOW`, `LOW`). An actor in `PROCESS_TYPE_MIDDLE_HIGH` (unloaded/detached 3D -> `GetAnimation() == nullptr`) retains `cSitSleepState` (`MiddleHighProcess::GetSitSleepState()` returns `cSitSleepState` at `MiddleHighProcess.cpp:583-586`, set while sitting/sleeping in an unloaded cell). Entering `if (pactor->pCurrentProcess->GetSitSleepState() && !pactor->GetHorse())` immediately dereferences `pactor->GetAnimation()->cSkipNextBlend = 1;` (`Actor.cpp:9258`) on `nullptr`.

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/Actor.cpp:9243-9287
void Actor::MoveActorAndFollowers(TESObjectREFR* apMarker)
{
    Actor* pactor = this;
    BSSimpleList<Actor*>* plist = 0;
    while (pactor)
    {
        if (!pactor->IsDead(false) && (PathAvoider::GetActorUsesSmartAvoidance(pactor) || !pPlayer->bTravelUseDoor))
        {
            NiPoint3 point;
            float fdist;
            pactor->PlaceHorseAtMarker(apMarker, fdist, point);
            if (pactor->pCurrentProcess->GetSitSleepState() && !pactor->GetHorse())
            {
                BaseProcess* pProcess = pactor->pCurrentProcess;
                ((TESObjectREFR*)pProcess->GetCurrentFurniture())->SetMarkerUsed(pProcess->GetFurnitureMarkerID(), false);
                pactor->GetAnimation()->cSkipNextBlend = 1;
                pactor->GetCurrentAIProcess()->SetSitSleepState(pactor, SIT_SLEEP_NORMAL, pactor->GetCurrentAIProcess()->GetCurrentFurniture(), 0x7F);
                pProcess = pactor->pCurrentProcess;
                TESObjectREFR* pFurniture = (TESObjectREFR*)pProcess->GetCurrentFurniture();
                FurnitureMark* pMark = pProcess->GetFurnitureMarker();
                pactor->ModHeading(-((TESFurniture*)pFurniture->GetObjectReference())->GetMarkerHeadingOffset(pMark->QNumber()));
                ...
            }
            ...
        }
        if (pactor == this)
        {
            ExtraFollower* pfollow = m_Extra.GetFollowerExtra();
            if (!pfollow)
                return;
            pactor = pfollow->pActorlist->m_item;
            plist = pfollow->pActorlist->m_pkNext;
        }
```
```cpp
// src/Oblivion/AI/ProcessLists.cpp:866-899 (MoveActorsToReference)
    for (SInt32 i = 0; i < 4; i++)
    {
        ReferenceProcessList* pList;
        if (i == 0)
            pList = GetReferenceProcessList(PROCESS_TYPE_HIGH);
        else if (i == 1)
            pList = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_HIGH);
        else if (i == 2)
            pList = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_LOW);
        else
            pList = GetReferenceProcessList(PROCESS_TYPE_LOW);
        ...
            if (!pactor->IsDead(false) && pPlayer->IsActorFollowingEscortingPlayer(pactor, 0))
            {
                pactor->EndInterruptPackage();
                pactor->MoveActorAndFollowers(apMarker);
            }
    }

// src/TESShared/TESObjectREFR.cpp:6072-6086 (TESObjectREFR::Disable)
        g_processManager.RemoveReference((MobileObject*)this, ((MobileObject*)this)->GetCurrentProccesType());
        ...
            if (((MobileObject*)this)->GetCurrentAIProcess())
                delete ((MobileObject*)this)->GetCurrentAIProcess();
            ((MobileObject*)this)->pCurrentProcess = 0;

// src/Oblivion/AI/MiddleHighProcess.cpp:583-586
SIT_SLEEP_STATE MiddleHighProcess::GetSitSleepState()
{
    return (SIT_SLEEP_STATE)cSitSleepState;
}
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003`:** Unconditional Windows x64 code.
- **`FP-004` / Scope Precision:**
  - `pfollow->pActorlist` (`Actor.cpp:9279-9280`) is **not** nullable: `ExtraFollower::ExtraFollower()` (`ExtraDataObjects.cpp:1113-1116`) unconditionally executes `pActorlist = new BSSimpleList<Actor*>;`, and no code path ever nulls `pActorlist`. That sub-claim of `L-w7-1c2b-12` is dropped.
  - Both remaining dereferences (`pactor->pCurrentProcess` at `:9254` for a disabled follower in `ExtraFollower`, and `pactor->GetAnimation()` at `:9258` for a sitting/sleeping `MiddleHighProcess` follower without 3D loaded) are reachable via vanilla fast travel (`ProcessLists::MoveActorsToReference`) and `MoveFollowersOnToPlayer`.

### (5) Minimal Stage-4 Runtime Repro Sketch
- **Flags / Fixture:** Standalone `Oblivion64.exe` (any save, `--guard-heap 0`, no `.esp` for Case 2).
- **Steps (Case 2 — sitting/sleeping `MiddleHighProcess` follower):** Have a vanilla follower NPC (e.g., Adoring Fan / Martin / Jauffre) sit or sleep in an interior cell, exit the cell so the follower transitions to `PROCESS_TYPE_MIDDLE_HIGH` (3D unloaded, `cSitSleepState != 0`, `pAnimation == nullptr`), then fast-travel to another map marker (triggering `ProcessLists::MoveActorsToReference` -> `MoveActorAndFollowers`).
- **Steps (Case 1 — disabled follower in `ExtraFollower`):** With a leader `L` following `pPlayer` and follower `F` in `L`'s `ExtraFollower`, execute `<F>.disable` and fast-travel.
- **Oracle:** Deterministic `0xC0000005` null dereference at `Actor.cpp:9258` (`GetAnimation()`) or `Actor.cpp:9254` (`pCurrentProcess`). Fix: skip disabled/processless followers (`if (!pactor->pCurrentProcess) continue;` or guard `if (pactor->pCurrentProcess && pactor->pCurrentProcess->GetSitSleepState() && !pactor->GetHorse())`), null-check `GetCurrentFurniture()`, `GetAnimation()`, and `GetFurnitureMarker()`.

---
