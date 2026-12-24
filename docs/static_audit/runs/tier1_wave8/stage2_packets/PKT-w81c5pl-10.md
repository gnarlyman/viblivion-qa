## EVIDENCE_PACKET: PKT-w81c5pl-10

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5pl-10`
- **Merged Stage-1 Leads:** `["w8_1c5_pl-L06"]` *(related ripple `RIP-355`)*
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/ProcessLists.cpp:3337-3341, 3375` (`ProcessLists::MoveActorsToJailMarker`) & `src/Oblivion/AI/Actor.cpp:11555-11556` (`Actor::WaitforPlayerAtJailMarker`)
- **Impact Class:** `NULL_DEREF_CRASH`
- **`pr_relation`:** `NONE` *(Distinct from `S-144` (null `TESPackage*` in `PlayerCharacter::IsActorFollowingEscortingPlayer`) and `S-136` (freed `pLastRiddenHorse` UAF); not touched by PR `#115` or `fork#16`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Jail-entry and jail-exit transitions in `ProcessLists::MoveActorsToJailMarker` (and its helper `Actor::WaitforPlayerAtJailMarker`) must null-check nullable process pointers and door teleport links before dereferencing them. At `ProcessLists.cpp:3340`, the jail-exit branch (`apDoor == 0`) unconditionally dereferences `pPlayer->pLastRiddenHorse->GetCurrentAIProcess()->SetProcedureIndexRunning(0)` without checking whether `GetCurrentAIProcess()` is null (which occurs if the horse was marked deleted via `SetDelete` and its process was freed by `ChangeProcessLevel`/`RemoveReference`). At `ProcessLists.cpp:3375` (and `Actor.cpp:11555-11556`), `GetTeleport()->GetLinkedDoor()->GetTeleport()` dereferences `GetTeleport()` and `GetLinkedDoor()` without null guards even though `PlayerCharacter::AddJailMarker` never checks `GetLinkedDoor()`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

```cpp
// src/Oblivion/AI/ProcessLists.cpp:3305-3379
void ProcessLists::MoveActorsToJailMarker(TESObjectREFR* apDoor, TESObjectREFR* apMarkercheck, bool abSetWaiting)
{
    TESObjectREFR* pInsideprison = apDoor;
#if OBLIVION_VERSION >= OBLIVION_1_2_0214  // Shivering Isles (1.2)
    bool bInSEWorld = pPlayer->bInSEWorld;
    if (bInSEWorld)
        return;
#endif
    if (pPlayer->GetHorse() || pPlayer->pLastRiddenHorse)
    {
        if (pInsideprison)
        {
            ...
        }
        else if (pPlayer->pLastRiddenHorse)
        {
            pPlayer->pLastRiddenHorse->EndInterruptPackage();
            pPlayer->pLastRiddenHorse->GetCurrentAIProcess()->SetProcedureIndexRunning(0);
        }
    }
    for (SInt32 i = 0; i < 4; i++)
    {
        BSSimpleList<MobileObject*>* plist;
        if (i == 0)
            plist = GetReferenceProcessList(PROCESS_TYPE_HIGH)->GetHead();
        else if (i == 1)
            plist = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_HIGH)->GetHead();
        else if (i == 2)
            plist = GetReferenceProcessList(PROCESS_TYPE_MIDDLE_LOW)->GetHead();
        else
            plist = GetReferenceProcessList(PROCESS_TYPE_LOW)->GetHead();
        BSSimpleList<MobileObject*>* phead = plist;
        while (plist && plist->GetItem())
        {
            Actor* pactor = 0;
            if (plist->GetItem()->IsActor())
                pactor = (Actor*)plist->GetItem();
            plist = plist->m_pkNext;
            if (!pactor)
                continue;
            if (pPlayer->IsActorFollowingEscortingPlayer(pactor, 1) && pInsideprison)
            {
                pactor->WaitforPlayerAtJailMarker(pInsideprison, abSetWaiting);
                if (pactor->GetCurrentProccesType() != i)
                    plist = phead;
                continue;
            }
            if (!pactor->IsWaiting())
                continue;
            TESPackage* ppack = pactor->GetCurrentAIProcess()->GetPackageThatIsRunning();
            if (!((ppack->PackData.iPackFlags >> 16) & 1) || !apMarkercheck)
                continue;
            DoorTeleportData* ptel = apMarkercheck->GetTeleport()->GetLinkedDoor()->GetTeleport();
            if (ptel && pactor->GetDistanceFromPoint(ptel->GetTeleportPosition()) < 200.0f)
                ppack->SetWaiting(false);
        }
    }
}
```

```cpp
// src/Oblivion/AI/Actor.cpp:11551-11558 (Sibling unchecked GetTeleport()->GetLinkedDoor()->GetTeleport())
void Actor::WaitforPlayerAtJailMarker(TESObjectREFR* apPrisonMarker, bool abSetWaiting)
{
    if (!apPrisonMarker)
        return;
    TESObjectREFR* pInsideprison = apPrisonMarker->GetTeleport()->GetLinkedDoor();
    DoorTeleportData* ptel = pInsideprison->GetTeleport();
    if (!ptel)
        return;
```

```cpp
// src/Oblivion/AI/PlayerCharacter.cpp:3439-3459 & 7788 (Jail marker registration & callers)
void PlayerCharacter::AddJailMarker(TESObjectREFR* apJailMarker)
{
    if (!apJailMarker || apJailMarker->GetObjectReference() != pJailMarker || !apJailMarker->GetTeleport())
        return;
    if (apJailMarker->GetParentCell() && apJailMarker->GetParentCell()->GetInterior() && !apJailMarker->GetParentCell()->GetFakeExterior())
        return;
    if (!JailMarkerList.IsInList(apJailMarker))
        JailMarkerList.AddHead(apJailMarker);
}

void PlayerCharacter::SetEscaped(bool abflag)
{
    if (!abflag && !pSaveLoadGame->GetLoading())
    {
        g_processManager.MoveActorsToJailMarker(0, (TESObjectREFR*)pPrisonMarker, true);
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Callers (exit jail) | `PlayerCharacter::SetEscaped` (`PlayerCharacter.cpp:3456`), jail-release (`PlayerCharacter.cpp:7788`) | `NO` | Pass `apDoor = 0, apMarkercheck = pPrisonMarker`, reaching both `:3340` and `:3375`. |
| Callers (enter jail) | `PlayerCharacter.cpp:6779, 8222` | `PARTIAL` | `:8220` checks `pPrisonMarker->GetTeleport()`, not `GetLinkedDoor()`; passes `pPrisonMarker` as `apDoor` into `WaitforPlayerAtJailMarker`. |
| Guarded Check | `MoveActorsToJailMarker:3370-3373` + `Actor::IsWaiting` (`Actor.cpp:11008-11018`) | `YES` | `IsWaiting()` checks `GetCurrentPackage() != nullptr`, guaranteeing non-null `pCurrentProcess` and `ppack` at `:3372-3373`. |
| Null Deref 1 | `MoveActorsToJailMarker:3340` | `NO` | Unchecked `pPlayer->pLastRiddenHorse->GetCurrentAIProcess()->SetProcedureIndexRunning(0)`. |
| Null Deref 2 | `MoveActorsToJailMarker:3375` & `Actor::WaitforPlayerAtJailMarker:11555-11556` | `NO` | Unchecked `GetTeleport()->GetLinkedDoor()->GetTeleport()`; `AddJailMarker` never validates `GetLinkedDoor()`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0 (Null Deref 1):** Player rides a persistent/plugin horse (setting `pPlayer->pLastRiddenHorse`). That horse is later marked deleted (`SetDelete(true)` without `Disable()`), so `ChangeProcessLevel`/`RemoveReference` calls `DeleteCurrentProcess()` (`pCurrentProcess = nullptr`) while `pLastRiddenHorse` remains non-null.
- **T1:** Player serves jail time or clears escaped status (`PlayerCharacter.cpp:7788` or `:3456`), calling `g_processManager.MoveActorsToJailMarker(0, pPrisonMarker, true)`.
- **T2:** Line 3337 enters `else if (pPlayer->pLastRiddenHorse)` and line 3340 calls `pPlayer->pLastRiddenHorse->GetCurrentAIProcess()->SetProcedureIndexRunning(0)` on `nullptr` -> `0xC0000005` null-deref crash.
- **T0b (Null Deref 2):** A modded or unlinked jail marker (`pPrisonMarker`) has `DoorTeleportData` with `GetLinkedDoor() == nullptr` (or missing teleport after plugin removal). When the player enters/leaves jail with a follower (`WaitforPlayerAtJailMarker:11556`) or a waiting follower (`MoveActorsToJailMarker:3375`), `GetLinkedDoor()->GetTeleport()` immediately faults (`0xC0000005`).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `Actor::WaitforPlayerAtJailMarker` (`Actor.cpp:11555-11556`) has the exact same unchecked `GetTeleport()->GetLinkedDoor()->GetTeleport()` chain.
- **Sink Call-Site Siblings:** `TESObjectREFR::Disable()` (`TESObjectREFR.cpp:6067`) clears `pPlayer->pLastRiddenHorse = 0`, but `DeleteCurrentProcess()` / `SetDelete()` / `~Actor()` do not (freed-pointer UAF tracked in `S-136`).

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Refuted Stage-1 Sub-claims (explicitly dropped):**
  1. Stage-1 claimed `pactor->GetCurrentAIProcess()` and `ppack` at `:3372-3373` were unguarded. **Disproven:** `Actor::IsWaiting()` (`Actor.cpp:11008-11018`) guards both.
  2. Stage-1 claimed `phead` (`:3354`) could dangle after `WaitforPlayerAtJailMarker`. **Disproven:** `phead` is `&MobList` (embedded in `ReferenceProcessList`, never freed), `WaitforPlayerAtJailMarker` moves only `this` (not followers), and promoting `this` out of `i = 1..3` sets `GetCurrentProccesType() != i`, triggering `plist = phead` (`:3366-3367`) before the freed `plist` is ever read.
- For `:3340`, reaching a non-disabled, still-allocated `pLastRiddenHorse` with `pCurrentProcess == nullptr` requires `SetDelete` on a master-file horse (`GetFile(-1) != 0` so `ChangeProcessLevelTempList` deletes only its process, not the form itself) or an error path that leaves `pCurrentProcess == 0`. For `:3375`, vanilla Cyrodiil jail markers all have valid linked doors, so `:3375` triggers primarily on broken mod jail markers or removed-plugin door links.

---
