## EVIDENCE_PACKET: PKT-w81c5mh-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c5mh-05`
- **Merged Stage-1 Leads:** `["w8_1c5_mh-L09"]`
- **Playbook Rule & Axes:** `PB-001`, `PB-002` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`)
- **Primary Location & Symbol:** `src/Oblivion/AI/MiddleHighProcess.h:605, 650`, `src/Oblivion/AI/ProcessLists.cpp:3492-3625`, `src/Oblivion/AI/MiddleHighProcess.cpp:1915-1916` (`MiddleHighProcess::pCurrentFurniture`, `MiddleHighProcess::RefListChairBed`)
- **Impact Class:** `UAF_CRASH`
- **`pr_relation`:** `NONE` *(Same `ReferDestructorNullOut` missing-`pPlayer` / unlisted-actor pattern as `S-108` and `S-126`, but on distinct fields `pCurrentFurniture` and `RefListChairBed`.)*

### Block 2: Defect Claim & Violated Engine Invariant
`MiddleHighProcess::pCurrentFurniture` (raw `TESObjectREFR*`) and `MiddleHighProcess::RefListChairBed` (`BSSimpleList<TESObjectREFR*>`) store non-refcounted furniture references. `ProcessLists::ReferDestructorNullOut(TESObjectREFR* apActor)` scrubs `pCurrentFurniture` only for actors inside process lists `0..4`, completely skipping: (1) **`pPlayer`** (not in `ProcessLists` `0..4`, and the `pPlayer` block at `ProcessLists.cpp:3494-3507` is gated by `if (apActor->IsActor())` and never touches `pCurrentFurniture`), (2) disabled/unlisted actors, and (3) **`RefListChairBed`** on EVERY actor (never scrubbed anywhere in `ReferDestructorNullOut`). Destroying a dynamic/created (`0xFFxxxxxx`) furniture reference leaves `pPlayer->pCurrentProcess->pCurrentFurniture` (and NPC `RefListChairBed` entries) dangling, causing deterministic `0xC0000005` UAF in `SaveGame`, `ProcessGetUp`, `Actor.cpp:12800`, or `HighProcess.cpp:2478`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

`src/Oblivion/AI/MiddleHighProcess.h:605, 650`
```cpp
    BSSimpleList<TESObjectREFR*> RefListChairBed;          // B0. Name src: OR PDB
```
```cpp
    TESObjectREFR* pCurrentFurniture;                      // 120. Name src: OR PDB
```

`src/Oblivion/AI/ProcessLists.cpp:3492-3522, 3616-3624` (`pPlayer` skipped when `!apActor->IsActor()`, `RefListChairBed` never scrubbed)
```cpp
void ProcessLists::ReferDestructorNullOut(TESObjectREFR* apActor)
{
    if (apActor->IsActor())
    {
        if (pPlayer->GetExtra()->GetFollowerExtra() && pPlayer->GetExtra()->GetFollowerExtra()->pActorlist)
            pPlayer->GetExtra()->GetFollowerExtra()->pActorlist->Remove((Actor*)apActor);
        if (pPlayer->GetCurrentAIProcess())
        {
            pPlayer->GetCurrentAIProcess()->RemoveDetectionActor((Actor*)apActor);
#if OBLIVION_VERSION >= OBLIVION_1_2_0214  // 1.2 also forgets the actor in dead-detection lists
            pPlayer->GetCurrentAIProcess()->RemoveActorFromDeadList((Actor*)apActor);
#endif
        }
        if (pPlayer->GetDialogueItemTarget() == apActor)
            pPlayer->SetDialogueItemTarget(0);
    }
    for (SInt32 i = 0; i < 5; i++)
    {
        ...
```
```cpp
            if (pproc->GetCurrentFurniture() == apActor)
            {
                pproc->GetFurnitureMarker()->SetHeading(0.0f);
                pproc->GetFurnitureMarker()->SetNumber(0);
                pproc->GetFurnitureMarker()->SetPosition(NiPoint3::ZERO);
                pproc->SetFurniture(0, 0x7F, pactor->GetCurrentAIProcess()->GetFurnitureMarker());
            }
        }
    }
    RemoveActorCloseToPlayer((Actor*)apActor);
}
```

`src/Oblivion/AI/MiddleHighProcess.cpp:1914-1917, 5900-5906` (deref sinks)
```cpp
        UInt32 ifurnitureID = 0;
        if (pCurrentFurniture)
            ifurnitureID = ((TESForm*)this->pCurrentFurniture)->GetFormID();
        pSaveLoadGame->SaveNumericID(&ifurnitureID, 4);
```
```cpp
    if (!pCurrentFurniture)
    {
        SetSitSleepState(apActor, SIT_SLEEP_NORMAL, 0, 0x7F);
        AddToProcedureIndexRunning(apActor, 1);
        return false;
    }
    bool bSleep = ((TESFurniture*)((TESObjectREFR*)pCurrentFurniture)->GetObjectReference())->IsSleepMarker(FurnitureMarker.QNumber());
```

`src/Oblivion/AI/HighProcess.cpp:2477-2481` (`RefListChairBed` deref sink)
```cpp
                this->pCurrentFurniture = (TESObjectREFR*)plist->m_item;
                while (this->pCurrentFurniture && !((TESObjectREFR*)this->pCurrentFurniture)->HasFreeMarker())
                {
                    plist->Remove((TESObjectREFR*)this->pCurrentFurniture);
                    this->pCurrentFurniture = (TESObjectREFR*)plist->m_item;
                }
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Write Site | `MiddleHighProcess::SetFurniture` (`:476-478`), `Character.cpp:897`, `HighProcess.cpp:2477` | `NO` | Stores raw `TESObjectREFR*` into `pCurrentFurniture` and `RefListChairBed`. |
| Teardown Scrub | `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3492-3625`) | `PARTIAL` | Scrubs `pCurrentFurniture` for lists `0..4`, but **skips `pPlayer`**, skips unlisted/processless actors, and **never scrubs `RefListChairBed`**. |
| Deref Sinks | `MiddleHighProcess::SaveGame:1916`, `ProcessGetUp:5905`, `Actor.cpp:12800,14328`, `HighProcess.cpp:2478,5209` | `NO` | Unconditionally dereferences `pCurrentFurniture` / `RefListChairBed` items. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** In `Oblivion64.exe --guard-heap 1`, spawn a dynamic furniture reference via console (`player.PlaceAtMe <chairFormID> 1`, creating a `0xFFxxxxxx` `TESObjectREFR`) and sit on it as the player (`Character.cpp:897` sets `pPlayer->pCurrentProcess->pCurrentFurniture = chairRef`).
- **T1:** While sitting (or after a cell transition/disable interrupts sitting without clearing `pCurrentFurniture`), delete/purge the `0xFFxxxxxx` chair (`disable` + `coc` + `pcb` / `UnLoadAllTempData`, or script `DeleteReference` + `pcb`). `~TESObjectREFR` calls `ReferDestructorNullOut(chairRef)`.
- **T2:** `ReferDestructorNullOut` skips `pPlayer` (`apActor->IsActor()` is false and `pPlayer` is absent from lists `0..4`), leaving `pPlayer->pCurrentProcess->pCurrentFurniture` pointing to freed `chairRef`.
- **T3:** Player saves (`MiddleHighProcess::SaveGame:1916`), stands up (`Actor.cpp:12800`), or ticks `ProcessGetUp:5905` -> deterministic `0xC0000005` UAF under `--guard-heap 1`.
- **T3 (`RefListChairBed` variant):** Any NPC running a Sit/Sleep package populates `RefListChairBed` with a dynamic `0xFFxxxxxx` chair/bed that is subsequently deleted; next sit/sleep evaluation (`HighProcess.cpp:2478` / `MiddleHighProcess.cpp:832`) calls `HasFreeMarker()` on freed memory -> `0xC0000005`.

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `MiddleHighProcess::RefListChairBed` (`MiddleHighProcess.h:605`, never scrubbed in `ReferDestructorNullOut`); `S-108` (`ExtraPackage::pTarg` / `ExtraFollower` missing `pPlayer` scrub); `S-126` (`Actor::pMyKiller` missing disabled/unlisted actor scrub).
- **Sink Call-Site Siblings:** `Actor.cpp:9257,12800,14328,14366`, `HighProcess.cpp:2478,3488,5209,6715,6744,6789,6928,9683,9953`, `MiddleHighProcess.cpp:697,1448,1804,1916,5905`.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- Normally when `pPlayer` leaves a cell via `coc` while sitting, `PlayerCharacter::PositionPlayer` / `SetSitSleepState` may stand the player up first; however, if `chairRef` is deleted while `pPlayer` remains seated (via script `DeleteReference` + `pcb`, or if `chairRef` is in an exterior cell evicted on grid detach, or via the `RefListChairBed` NPC path where the NPC never needs to stay seated!), `ReferDestructorNullOut` demonstrably fails to scrub both `pPlayer`'s `pCurrentFurniture` and every NPC's `RefListChairBed`.

---
