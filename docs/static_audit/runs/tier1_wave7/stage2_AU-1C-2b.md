### DECISIONS_JSON
```json
{
  "slice_id": "AU-1C-2b",
  "audit_unit_id": "AU-1C-2-2",
  "killed_leads": [
    {
      "lead_id": "L-w7-1c2b-01",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "dup_of": null,
      "kill_proof": "Actor.cpp:15532-15550 guarantees phorse != 0 implies pPlayer->pLastRiddenHorse != 0 whenever pActor == pPlayer (GetOffHorseQuick at Actor.cpp:8898-8935 does not clear pLastRiddenHorse); therefore once line 15627 sets bNextDoor = true (requiring phorse != 0), re-iteration always takes line 15612 or 15622 break, making lines 15623-15624 unreachable. TES::IsCellLoaded (TES.cpp:505-521) explicitly checks if (apCell). PathLow::FillReferenceListFromLowPathTargets (PathLow.cpp:615-629) emits only linked teleport doors placed into LowPathTargets by BuildLowPath."
    },
    {
      "lead_id": "L-w7-1c2b-02",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": null,
      "dormant_shunt": false,
      "dup_of": null,
      "kill_proof": "Unlike Actor::Resurrect (G-156) and TESObjectREFR::Disable (TESObjectREFR.cpp:6072-6085), Actor::Kill (Actor.cpp:14496-14503) does NOT remove this from ProcessLists before delete pCurrentProcess->pCurrentPackage (nor does DoDeathStuff at Actor.cpp:8543-8602). ~TESPackage (Package.cpp:343) calls g_processManager.NullOutActorsPackage(this), which scans PROCESS_TYPE_HIGH..LOW (ProcessLists.cpp:800-845) and clears pactor->GetExtra()->SetPackageExtra(0,0,0,0,0) on line 844 when GetPackageExtra() == apPackage. Disabled actors already have pCurrentProcess == 0 (TESObjectREFR.cpp:6085) and skip Actor.cpp:14496."
    },
    {
      "lead_id": "L-w7-1c2b-04",
      "status": "KILLED_STAGE2",
      "reason": "DUP_EXISTING",
      "fp_filter_id": null,
      "dormant_shunt": false,
      "dup_of": "S-86",
      "kill_proof": "Actor::RemoveWornItem (Actor.cpp:11935-11958) is a 24-line forwarding wrapper to InventoryChanges::RemoveWorn (line 11948) with no independent defect; S-86 already owns the InventoryChanges::RemoveWorn SInt16 wrap + missing unlink UAF and explicitly cites Actor::RemoveWornItem in witness step T1."
    },
    {
      "lead_id": "L-w7-1c2b-09",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "dup_of": null,
      "kill_proof": "Sole caller Actor::Update (Actor.cpp:15700-15705, 15813, 15835) guarantees Get3D() != 0 and GetAnimation() != 0 before calling ProcessTracking. Actor.cpp:13310 gates entry on GetFaceAnimationData(this) != 0 (TESObjectREFR.cpp:2378-2384), restricting execution to NPCs with BSFaceGenNiNode on humanoid Bip01 skeletons (never creatures). TESObjectREFR::GetDistanceFromReference (TESObjectREFR.cpp:4266-4269) null-checks apRef."
    },
    {
      "lead_id": "L-w7-1c2b-10",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "dup_of": null,
      "kill_proof": "At Actor.cpp:14970, InventoryChanges::RemoveWorn (InventoryChanges.cpp:5585-5590) calls apActor->RemoveAmmo() before SetCurrentAmmo(0); TESObjectREFR::RemoveAmmo (TESObjectREFR.cpp:2051-2065) calls BipedAnim::RemoveBipedAmmo() (BipedAnim.cpp:1068-1071) on both 3rd- and 1st-person bipeds, detaching the quiver and 'Arrow:0' so line 14959 (!parrow) skips line 14970. At lines 15068 and 15119, all SetCurrentWeapon callers (InventoryChanges::GetWornItem(BO_WEAPON, false) at InventoryChanges.cpp:4489) only install WEAP_ID items, guaranteeing pbow/pweapon != 0."
    },
    {
      "lead_id": "L-w7-1c2b-15",
      "status": "KILLED_STAGE2",
      "reason": "DUP_EXISTING",
      "fp_filter_id": "FP-010",
      "dormant_shunt": false,
      "dup_of": "G-162",
      "kill_proof": "Three sub-claims closed: (1) RIP-068 CancelLipFile under if (!GetTemporary()) (Actor.cpp:11043, 11061) is safe per FP-010 + FP-004: GetTemporary() tests FORM_Temporary (0x4000), not 0xFFxxxxxx refs, and the sole Actor SetTemporary() caller in src/ is PathBuilder::CreateLocalActorCopy (PathBuilder.cpp:364-451), a private background-pathing scratch clone never added to ProcessLists or LipBackgroundManager; (2) missing ArrowProjectile::ClearShooter(this) is DUP_EXISTING of G-162 (fork#43); (3) pDataHandler->GetClearingData() is only set during full global teardown (TESDataHandler.cpp:1815, 2818, 3314)."
    }
  ],
  "survived_packets": [
    "PKT-w71c2b-01",
    "PKT-w71c2b-02",
    "PKT-w71c2b-03",
    "PKT-w71c2b-04",
    "PKT-w71c2b-05",
    "PKT-w71c2b-06",
    "PKT-w71c2b-07"
  ],
  "ripple_checks": [
    {
      "ripple_id": "RIP-068",
      "status": "SAFE",
      "ref": "FP-010 + FP-004: GetTemporary() tests FORM_Temporary (0x4000), not 0xFFxxxxxx refs; sole Actor SetTemporary() caller PathBuilder::CreateLocalActorCopy (PathBuilder.cpp:374) is an isolated pathfinding clone never added to ProcessLists or LipBackgroundManager."
    },
    {
      "ripple_id": "RIP-179",
      "status": "DEFERRED",
      "ref": "DUP_EXISTING of S-86: Actor::RemoveWornItem (Actor.cpp:11935-11958) has no independent bug and is already covered in S-86 witness T1; fix belongs in InventoryChanges::RemoveWorn."
    },
    {
      "ripple_id": "RIP-235",
      "status": "COVERED_BY_PKT",
      "ref": "PKT-w71c2b-01 (lines 10556-10560 ExtraPackage UAF is DUP_EXISTING of G-156 / COVERED_BY_OPEN_PR(fork#41); PKT-w71c2b-01 covers the distinct unpatched abGetupResurect GetCharController()/pCurrentProcess null dereference at Actor.cpp:10541-10542)."
    }
  ],
  "new_ripples": [
    {
      "kind": "HORIZONTAL_SIBLING",
      "target": "src/TESShared/TESObjectREFR.cpp:6072-6085 (TESObjectREFR::Disable)",
      "reason": "Calls g_processManager.RemoveReference(this) BEFORE delete pCurrentProcess (~LowProcess deletes created pCurrentPackage), reproducing the exact G-156 / fork#41 ExtraPackage UAF pattern on Disable().",
      "parent_pkt": "PKT-w71c2b-01"
    },
    {
      "kind": "HORIZONTAL_SIBLING",
      "target": "src/Oblivion/AI/Actor.cpp:3870-3875 & src/TESShared/TESObjectREFR.cpp:4873-4878",
      "reason": "Sibling unbounded BSstrcpy(wavFileName, pResponse->GetVoice().m_data) into fixed stack buffers.",
      "parent_pkt": "PKT-w71c2b-03"
    },
    {
      "kind": "HORIZONTAL_SIBLING",
      "target": "src/Oblivion/AI/HighProcess.cpp:3521-3526 (HighProcess::ProcessVampireFeed)",
      "reason": "Dereferences wornShield->GetExtraDataList()->m_item without null-checking wornShield (contrast line 3529 which checks if (wornTorch)).",
      "parent_pkt": "PKT-w71c2b-04"
    },
    {
      "kind": "SINK_CALLSITE_SIBLING",
      "target": "src/Oblivion/AI/HighProcess.cpp:9148 & PlayerCharacter.cpp:3388 & QuickKeysMenu.cpp:807 & SpellPurchaseMenu.cpp:513",
      "reason": "Sibling unchecked GetCostliestEffect((MagicSystem::Range)3, false)->... dereferences crashing on 0-effect / all-disabled-effect spells.",
      "parent_pkt": "PKT-w71c2b-07"
    }
  ]
}
```

---

## EVIDENCE_PACKET: PKT-w71c2b-01

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2b-01`
- **Source Leads:** `L-w7-1c2b-03` (also resolves `RIP-235`)
- **Primary File / Symbol:** `src/Oblivion/AI/Actor.cpp:10526-10578` (`Actor::Resurrect`)
- **Rule / Axes:** `PB-012` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`)
- **Severity:** `HIGH`
- **PR Relation:** `OVERLAPS_OPEN_PR(fork#41)_STILL_PRESENT`
  - `gnarlyman/viblivion#41` patches ONLY `G-156` / `RIP-235` (`ExtraPackage` UAF at `Actor.cpp:10555-10560`) and does **not** touch the `abGetupResurect` null dereferences at `Actor.cpp:10541-10542`.
- **Dedup Check:** Distinct from `G-156` (which is the `ExtraPackage` UAF at lines 10556-10560) and distinct from all `S-1..S-108` / `G-154..G-183`.

### (2) Defect Claim & Violated Invariant
- **Defect:** On the `abGetupResurect` branch of `Actor::Resurrect()` (`Actor.cpp:10534-10551`), line `10541` unconditionally executes `GetCharController()->SetPosition(GetLocationOnReference());` and line `10542` executes `pCurrentProcess->SetCharController(0);` without null checks—even though line `10544` immediately checks `if (pCurrentProcess)`.
- **Violated Invariant:** An actor with `Get3D() != nullptr` in a loaded cell (`tes->IsCellLoaded(GetParentCell(), true)`) is **not** guaranteed to have a non-null `bhkCharacterController` (the engine itself acknowledges this in patch 1.2 at `ProcessLists.cpp:524` and `ProcessLists.cpp:3865`: `if (!pActor->GetCharController() && pActor->Get3D()) pActor->InitHavok();`).
- **Deterministic Witness (`T0..T2`):**
  - **T0 (`Actor.cpp:10555-10574`):** Calling `Actor::Resurrect(true, true, false)` (console `resurrect` with default `0`) on any loaded NPC deletes `pCurrentProcess` (`:10558`), installs a fresh `LowProcess` (`:10559`), queues 3D without clearing `m_spData3D`, and calls `MovetoHigh()` (`:10572`).
  - **T1 (`Actor.cpp:5921-5924`, `MiddleHighProcess.cpp:5409`):** `MovetoHigh()` allocates a new `HighProcess` (`spCharController = 0`), copies from `LowProcess` (which has no `spCharController`), and calls `MoveHavok(0)` (`MobileObject.cpp:632-634`), which returns early on `!pcon`. Thus `m_spData3D != nullptr`, `GetParentCell()` is loaded (`state == 6`), and `GetCharController() == nullptr` until a later `UpdateHighList` tick calls `InitHavok()` (and `UpdateHighList` even skips `InitHavok()` whenever `CanSkipActorUpdate()` is true at `ProcessLists.cpp:3855`).
  - **T2 (`Actor.cpp:10534-10541`):** Calling `resurrect 1` (`abGetupResurect = true`) before `InitHavok()` runs (e.g., two console/script lines `resurrect` then `resurrect 1`, or on a `MiddleHighProcess` actor in a loaded cell whose 0.15h tick has not fired) passes line `10534` and immediately faults dereferencing `((bhkCharacterController*)nullptr)->SetPosition(...)` at `Actor.cpp:10541` (`0xC0000005`).

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/Actor.cpp:10526-10578
void Actor::Resurrect(bool abResetInventory, bool abAttach3D, bool abGetupResurect)
{
    SetDelete(false);
    m_Extra.RemoveSavedMovementData();
    bSetOnDeath = 0;
#if OBLIVION_VERSION < OBLIVION_1_2_0214
    if (abGetupResurect && Get3D())
#else
    if (abGetupResurect && Get3D() && GetParentCell() && tes->IsCellLoaded(GetParentCell(), true))
#endif
    {
        SetLifeState(ACTOR_LIFE_STATE_ALIVE);
        float currentvalue = GetActorFloatValue(ActorValue::HEALTH);
        float fadd = GetBaseActorValue(ActorValue::HEALTH) - currentvalue;
        GameModActorValue(ActorValue::HEALTH, fadd, 0);
        GetCharController()->SetPosition(GetLocationOnReference());
        pCurrentProcess->SetCharController(0);
        InitHavok();
        if (pCurrentProcess)
            pCurrentProcess->SetKnockState(KNOCK_STATE_OUT);
#if OBLIVION_VERSION >= OBLIVION_1_2_0214
        Animation* panim = GetAnimation();
        if (panim)
            panim->ZeroGlobalTransform();
#endif
        return;
    }
    pScriptModifiers.DeleteAllModifiers();
    SetLifeState(ACTOR_LIFE_STATE_ALIVE);
    bDeadFlag = 0;
    if (this != pPlayer)
    {
        if (pCurrentProcess)
            g_processManager.RemoveReference(this, pCurrentProcess->GetProcessLevel());
        delete pCurrentProcess;
        pCurrentProcess = new LowProcess;
    }
    if (abResetInventory)
        ResetInventory(false);
    if (this == pPlayer)
        return;
    TESObjectCELL* pcell = GetParentCell();
    if (pcell && tes->IsCellLoaded(pcell, false) && abAttach3D)
    {
        pModelLoader->QueueReference(this, tes->GetCellPriority(pcell, 0));
        if (pcell->GetAttached())
            MovetoHigh();
        else
            MovetoMiddleHigh();
        return;
    }
```
```cpp
// src/TESShared/TESScriptFunctions.cpp:3733-3743
bool Script::ResurrectActorFunction(SCRIPT_FUNCTION_ARGS)
{
    Actor* pActor = dynamic_cast<Actor*>(apRefObject);
    SInt32 iGetupResurect = 0;
    if (!ParseParameters(apParameters, apCompiledParams, auiOffset, apRefObject,
            apContainer, apScript, apScriptLocals, &iGetupResurect))
        return false;
    if (pActor)
        pActor->Resurrect(true, pActor->m_spData3D != 0, iGetupResurect == 1);
    return true;
}
```
```cpp
// src/Oblivion/AI/Actor.cpp:5921-5926 (Actor::MovetoHigh)
    HighProcess* pNewProcess = new HighProcess;
    pNewProcess->Copy(GetCurrentAIProcess());
    delete pCurrentProcess;
    pCurrentProcess = pNewProcess;

// src/Oblivion/AI/MiddleHighProcess.cpp:5409 (MiddleHighProcess ctor)
    spCharController = 0;

// src/Oblivion/AI/MobileObject.cpp:630-634 (MobileObject::MoveHavok)
void MobileObject::MoveHavok(bool abForceRec)
{
    bhkCharacterController* pcon = GetCharController();
    if (!pcon)
        return;

// src/Oblivion/AI/ProcessLists.cpp:3855-3867 (ProcessLists::UpdateHighList)
                if (pActor->CanSkipActorUpdate())
                {
                    ...
                }
#if OBLIVION_VERSION >= OBLIVION_1_2_0214 // 1.2 change: an updated actor with 3D and no character controller sets up Havok.
                else if (!pActor->GetCharController() && pActor->Get3D())
                    pActor->InitHavok();
#endif
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003`:** Active on Windows x64 (`OBLIVION_VERSION >= OBLIVION_1_2_0214`).
- **`FP-004`:** `Script::ResurrectActorFunction` (`TESScriptFunctions.cpp:3741`) does not check `IsDead()`, `GetCharController()`, or `pCurrentProcess`; `Actor.cpp:4892` calls `Resurrect(false, false, true)` on dying essential actors. Furthermore, `MobileObject::DetachCharController()` (`MobileObject.cpp:615-626`) does NOT null `spCharController` (it only calls `SetWorld(0)`), so simple `kill; resurrect 1` on a HighProcess NPC does not crash — the proven crash path is `GetCharController() == nullptr` (e.g., `resurrect` followed by `resurrect 1`, or `MiddleHighProcess`/uninitialized Havok actor).
- **`FP-011`:** `bhkCharacterController::SetPosition` is not `bhkUnaryAction::operator*`; dereferencing `nullptr` faults immediately on Windows x64.
- **`RIP-235` / `G-156`:** Lines `10556-10560` are `DUP_EXISTING` of `G-156` (addressed by `fork#41`); this packet strictly claims the unpatched lines `10541-10542`.

### (5) Minimal Stage-4 Runtime Repro Sketch
- **Flags / Fixture:** Standalone `Oblivion64.exe` (any save, `--guard-heap 0` or `1`, no `.esp`).
- **Steps:** Load any save with a loaded NPC nearby (e.g. `coc TestingHall` or Weynon Priory / Weye, e.g., `00033907` or any visible NPC ref), open console (game paused), and execute:
  ```
  prid <loaded_npc_refid>
  resurrect
  resurrect 1
  ```
- **Oracle:** Immediate `0xC0000005` null dereference in `Actor::Resurrect` (`Actor.cpp:10541` `GetCharController()->SetPosition(...)`). Fix: guard `if (bhkCharacterController* pcon = GetCharController()) pcon->SetPosition(GetLocationOnReference());` and `if (pCurrentProcess) pCurrentProcess->SetCharController(0);`.

---

## EVIDENCE_PACKET: PKT-w71c2b-02

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2b-02`
- **Source Leads:** `L-w7-1c2b-05`
- **Primary File / Symbol:** `src/Oblivion/AI/Actor.cpp:9375-9423` (`Actor::AddDeathItems`)
- **Rule / Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `RAW_PTR_LIFETIME`)
- **Severity:** `HIGH`
- **PR Relation:** `NONE`
- **Dedup Check:** Distinct from `S-84` (`InventoryChanges::InitScripts` `tmpcount` underflow) and all other `S-1..S-108` / `G-154..G-183`.

### (2) Defect Claim & Violated Invariant
- **Defect:** `Actor::AddDeathItems()` (`Actor.cpp:9375-9423`) has three compounded bugs in its leveled-death-item loop (`9392-9419`):
  1. **Stale loop-invariant `pcont` pointer (`9392`):** `ContainerObject* pcont = tempcont.objectList.m_item;` is initialized once before the `for (pList = &tempcont.objectList; pList; pList = pList->m_pkNext)` loop and is never reassigned to `pList->GetItem()` inside the loop. Every subsequent item (`pItem = pList->GetItem()->pObj`) uses item #0's `pcont->pObj` for the script check (`9400-9402`) and item #0's `pcont->i_count` (`9406, 9418`). When item #0 is scripted and item #1 is unscripted (or differently scripted), item #1 is added with item #0's `Script*` and `ScriptLocals*` attached to its `ExtraDataList` (corrupting script/item binding and `ScriptLocals` variable layout).
  2. **Heap leak & dropped item copies (`9405-9415`):** When `pScript != nullptr`, the inner loop `for (UInt32 n = 0; n < (UInt32)pcont->i_count; n++)` allocates `pExtra = new ExtraDataList` and `CloneLocals()` on every iteration, overwriting `pExtra` without adding it to the container, and only passes the final `pExtra` to `AddObjecttoContainer(pItem, pExtra, 1)` after the loop—leaking `i_count - 1` `ExtraDataList` + `ScriptLocals` objects and dropping `i_count - 1` copies.
  3. **Signed-to-unsigned `SInt32` -> `UInt32` wrap (`9406`):** `TESContainer::MultiplyContainerCounts(SInt32 aiMult)` (`TESContainer.cpp:354-362`) performs unchecked signed 32-bit multiplication (`pcont->i_count *= aiMult`). Nested `TESLevItem` death lists (`TESLeveledList.cpp:222-269`, `LVLO.sCount` up to `65,535`) can overflow `pcont->i_count` negative (e.g., `50000 * 50000 = -1,794,967,296`); casting `(UInt32)pcont->i_count` wraps to `>= 2,147,483,648` iterations of `new ExtraDataList` + `CloneLocals()`, causing deterministic OOM/hang on actor death.

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/Actor.cpp:9375-9423
void Actor::AddDeathItems()
{
    TESActorBase* pBase = GetActorBase(true);
    TESLevItem* plevitem = (TESLevItem*)pBase->GetDeathItem();
    if (!plevitem)
    {
        pBase = GetActorBase(false);
        plevitem = (TESLevItem*)pBase->GetDeathItem();
    }
    if (plevitem)
    {
        BSSimpleList<ContainerObject*>* pList;
        Script* pScript;
        TESContainer tempcont;
        pBase = GetActorBase(false);
        plevitem->CalculateCurrentFormList(pBase->GetLevel(), 1, &tempcont);
        ContainerObject* pcont = tempcont.objectList.m_item;
        for (pList = &tempcont.objectList; pList; pList = pList->m_pkNext)
        {
            if (!pList->GetItem())
                break;
            if (pList->GetItem()->pObj && pList->GetItem()->pObj->IsBoundObject())
            {
                TESBoundObject* pItem = pList->GetItem()->pObj;
                if (pItem)
                {
                    TESForm*pObj = pcont->pObj;
                    TESScriptableForm* pScriptable = dynamic_cast<TESScriptableForm*>(pObj);
                    pScript = pScriptable ? pScriptable->GetFormScript() : 0;
                    if (pScript)
                    {
                        ExtraDataList* pExtra = 0;
                        for (UInt32 n = 0; n < (UInt32)pcont->i_count; n++)
                        {
                            pExtra = new ExtraDataList;
                            pExtra->SetCount(1);
                            if (pExtra && !pExtra->GetScript())
                            {
                                pExtra->SetScript(pScript);
                                pExtra->SetScriptLocals(pExtra->GetScript()->CloneLocals());
                            }
                        }
                        AddObjecttoContainer(pItem, pExtra, 1);
                    }
                    else
                        AddObjecttoContainer(pItem, 0, pcont->i_count);
                }
            }
        }
    }
    InventoryChanges* pinventory = m_Extra.GetContainerChanges();
    if (pinventory)
        pinventory->InitScripts();
}
```
```cpp
// src/TESShared/TESLeveledList.cpp:242-271 (TESLeveledList::CalculateCurrentFormList)
    if (GetMultCalc())
    {
        for (int i = 0; i < asCount; i++)
        {
            TESForm* pcalcform = 0;
            UInt16 icalccount = 0;
            CalculateCurrentForm(icalclevel, pcalcform, icalccount, false);
            if (!pcalcform || !icalccount)
                continue;
            if (TESLeveledList* plev = dynamic_cast<TESLeveledList*>(pcalcform))
                plev->CalculateCurrentFormList(asLevel, icalccount, &tempcont);
            else if (TESBoundObject* pcalcobj = dynamic_cast<TESBoundObject*>(pcalcform))
                tempcont.AddObject(pcalcobj, icalccount, false);
        }
    }
    else
    {
        TESForm* pcalcform = 0;
        UInt16 icalccount = 0;
        CalculateCurrentForm(icalclevel, pcalcform, icalccount, false);
        if (pcalcform && icalccount)
        {
            if (TESLeveledList* plev = dynamic_cast<TESLeveledList*>(pcalcform))
                plev->CalculateCurrentFormList(asLevel, icalccount, &tempcont);
            else if (TESBoundObject* pcalcobj = dynamic_cast<TESBoundObject*>(pcalcform))
                tempcont.AddObject(pcalcobj, icalccount, false);
            tempcont.MultiplyContainerCounts(asCount);
        }
    }
    apOutCont->AddContainerContents(&tempcont);

// src/TESShared/TESContainer.cpp:354-362
void TESContainer::MultiplyContainerCounts(SInt32 aiMult)
{
    for (BSSimpleList<ContainerObject*>* plist = &objectList; plist; plist = plist->m_pkNext)
    {
        ContainerObject* pcont = plist->m_item;
        if (pcont)
            pcont->i_count *= aiMult;
    }
}
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003`:** Unconditional Windows x64 code called on every non-essential actor kill (`Actor.cpp:14367`).
- **`FP-004`:** `CalculateCurrentFormList` (`TESLeveledList.cpp:222`) has no overflow guard on `MultiplyContainerCounts` and routinely populates multi-item `tempcont.objectList` when `GetMultCalc()` is set (producing multiple distinct items on death).
- **`FP-005`:** Not an exit-only leak—fires per actor death mid-session, corrupts wrong-item `ExtraScript` attachment, drops items, and spins/OOMs on signed-overflow counts.

### (5) Minimal Stage-4 Runtime Repro Sketch
- **Flags / Fixture:** Standalone `Oblivion64.exe` + minimal `.esp` defining an NPC/creature whose `INAM` death item is a nested `LVLI` (`sCount = 50000` -> inner `LVLI` with `sCount = 50000` of a scripted item, or a `GetMultCalc()` `LVLI` returning a scripted item + unscripted item).
- **Steps:** Spawn the test actor (`player.placeatme <test_actor> 1`) and execute `kill`.
- **Oracle:** (1) On negative-overflow scripted death item: immediate hang + unbounded memory spike inside `Actor::AddDeathItems` (`Actor.cpp:9406-9414`) until OOM crash; (2) on multi-item `GetMultCalc` death list: inspect corpse inventory / `.ess` save to confirm item #1 receives item #0's `ExtraScript` and count, and only 1 copy of item #0 is added despite `i_count > 1`.

---

## EVIDENCE_PACKET: PKT-w71c2b-03

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2b-03`
- **Source Leads:** `L-w7-1c2b-06`, `L-w7-1c2b-07`, `L-w7-1c2b-08` (merged: sibling unbounded `sprintf`/`strcpy` stack buffer overflows in `src/Oblivion/AI/Actor.cpp`)
- **Primary File / Symbols:**
  - `src/Oblivion/AI/Actor.cpp:14164-14181` (`PrintActorInfo`, invoked via `sdt 9` at `Main.cpp:2318`)
  - `src/Oblivion/AI/Actor.cpp:14338-14340` (`Actor::Kill` essential knockdown notification)
  - `src/Oblivion/AI/Actor.cpp:14680-14692` (`Actor::SpeakSoundFunction`)
- **Rule / Axes:** `PB-004` (`BUFFER_ARITHMETIC`)
- **Severity:** `HIGH`
- **PR Relation:** `NONE`
- **Dedup Check:** Explicitly **distinct** from `G-174` / `S-51` (`Main::DisplayDebugText` `acText[200]` via `sdt 0`/`1` in `Main.cpp`), `S-93` (`InventoryChanges`), `S-98` (`TESObjectREFR`), and `S-103` (`TESObjectCELL`).

### (2) Defect Claim & Violated Invariant
- **Defect:** Three functions in `src/Oblivion/AI/Actor.cpp` write unbounded actor-name or sound-filename strings into fixed stack buffers via `sprintf`/`strcpy`, causing deterministic `/GS` stack buffer overrun crashes (`0xC0000409`):
  1. **`PrintActorInfo` (`Actor.cpp:14166, 14180`):** `char acBuffer[200]; sprintf(acBuffer, "ACTOR INFO: %s", apActor->GetFullName());` overflows `acBuffer[200]` whenever `strlen(apActor->GetFullName()) >= 188`. Reached via console `sdt 9` + `tdt` (`Main.cpp:2318`). Actor names up to ~480 bytes can be set directly in vanilla console via `SetActorFullName` (`TESScriptFunctions.cpp:7314-7325`, `char pMessage[0x200]`) or unboundedly via mod `.esp` `FULL` chunks (`TESFullName.cpp:28-32`).
  2. **`Actor::Kill` essential knockdown (`Actor.cpp:14338-14340`):** `char acBuffer[200]; sprintf(acBuffer, "%s %s", GetFullName(), sEssentialCharacterDown.uValue.str);` overflows `acBuffer[200]` whenever `strlen(GetFullName()) + 1 + strlen(sEssentialCharacterDown) >= 200` (with vanilla `"is unconscious."` = 15 bytes, any essential NPC name `>= 184` bytes). Reproducible in 3 pure-vanilla console commands (`SetActorFullName` + `kill` on an essential NPC).
  3. **`Actor::SpeakSoundFunction` (`Actor.cpp:14690-14691`):** `char wavFileName[512]; strcpy(wavFileName, apSoundFile);` overflows `wavFileName[512]` whenever `strlen(apSoundFile) >= 512`. Reached via: (a) modded creature combat `TESSound` `FNAM` (`TESSound::Load` `TESSound.cpp:179-184` reads arbitrary chunk length -> `CreatureSounds::PickCreatureSoundFile` `CreatureSounds.cpp:245` -> `SpeakCombatTopic` `CombatController.cpp:5406-5410`), and (b) compiled `SCDA` `SpeakSound` script bytecode (`Script::SpeakSoundFunction` `TESScriptFunctions.cpp:8680-8701` allocates `char input[0x400]` = 1024 bytes and passes it directly to `Actor::SpeakSoundFunction`).

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/Actor.cpp:14164-14183 (PrintActorInfo)
void PrintActorInfo(Actor* apActor, SInt32 aiLineHeight, SInt32* apY, SInt32* apY2)
{
    char acBuffer[200];
    char acFormat[12];
    float fLeft = (float)iDebugTextLeftRightOffset.uValue.i;
    float fRight = (float)(0x500 - iDebugTextLeftRightOffset.uValue.i);
    SInt32 iY = *apY;
    SInt32 iY2 = *apY2;
    float fMid = (fRight - fLeft) * 0.5 + fLeft;
    if (!apActor || !apActor->IsActor())
    {
        Interface::Print("ACTOR INFO: Current ref is not an actor.", fLeft, (float)iY, 1, -1);
        iY += aiLineHeight;
    }
    else
    {
        sprintf(acBuffer, "ACTOR INFO: %s", apActor->GetFullName());
        Interface::Print(acBuffer, fLeft, (float)iY, 1, -1);
        iY += aiLineHeight;

// src/Oblivion/Misc/Main.cpp:2317-2319
    case 9:
        PrintActorInfo((Actor*)Main::pDebugTextReference, iLine, &iYLeft, &iYRight);
        break;
```
```cpp
// src/Oblivion/AI/Actor.cpp:14313-14341 (Actor::Kill essential path)
    if (bEssentialTakeNoDamage.uValue.b && GetEssential())
    {
        ...
        char acBuffer[200];
        sprintf(acBuffer, "%s %s", GetFullName(), sEssentialCharacterDown.uValue.str);
        Interface::ShowText(acBuffer, 0, 1, -1.0f);
    }

// src/TESShared/TESScriptFunctions.cpp:7314-7327 (SetActorFullName)
bool Script::SetActorFullNameFunction(SCRIPT_FUNCTION_ARGS)
{
    char pMessage[0x200];
    Actor* pactor = dynamic_cast<Actor*>(apRefObject);
    if (!ParseParameters(apParameters, apCompiledParams, auiOffset, apRefObject,
            apContainer, apScript, apScriptLocals, pMessage))
        return false;
    if (pactor)
    {
        pactor->GetActorBase(false)->SetFullName(pMessage);
        pactor->GetActorBase(false)->TESForm::AddChange(0x80);
    }
    return true;
}
```
```cpp
// src/Oblivion/AI/Actor.cpp:14680-14693 (Actor::SpeakSoundFunction)
float Actor::SpeakSoundFunction(const char* apSoundFile, TESGameSoundHandle*& apSoundHand, DIALOGUE_EMOTION aeEmotiontype, UInt32 aiEmotionValue, SInt32 aiStringLength, bool abSetEmotion, bool ab2D,
    bool abQueue, bool abLip)
{
    float fdelay = 0.0f;
    BSStringT<char> tempstring(apSoundFile);
    LipSynchAnim* panim = (LipSynchAnim*)pCurrentProcess->GetLipAnim();
#if OBLIVION_VERSION >= OBLIVION_1_2_0214
    if (!apSoundFile)
        return 0.0f;
#endif
    {
        char wavFileName[512];
        strcpy(wavFileName, apSoundFile);
```
```cpp
// src/TESShared/TESSound.cpp:179-185 (unbounded FNAM load)
        case 'MANF':
            {
                char* pmessage = (char*)_alloca(apFile->GetChunkSize());
                apFile->GetChunkData(pmessage, 0);
                SetSoundFile(pmessage);
            }
            break;

// src/Oblivion/AI/CombatController.cpp:5406-5411 (Creature sound -> SpeakSoundFunction)
        const char* pSound = pCreature->PickCreatureSoundFile((CREATURE_SOUND_TYPE)uiType);
        if (!pSound)
            return;
        BSStringT<char> kSound(pSound);
        apActor->SpeakSoundFunction(kSound.m_data, *appHandle, DE_NEUTRAL, 0, 0, 0, 0, 0, 0);

// src/TESShared/TESScriptFunctions.cpp:8678-8702 (Script::SpeakSoundFunction)
bool Script::SpeakSoundFunction(SCRIPT_FUNCTION_ARGS)
{
    char input[0x400];
    BSStringT<char> filename;
    ...
    filename.SPrintF("%s", input);
    TESGameSoundHandle* phandle;
    float fdelay = pactor->SpeakSoundFunction(filename.m_data, phandle, (DIALOGUE_EMOTION)iemotion, iemotionValue, 0, 0, 0, 0, 1);
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003`:** All three functions are active on Windows x64.
- **`FP-004` / Scope Precision:**
  - In `Actor::SpeakSoundFunction`, `BSStringT<char> tempstring(apSoundFile)` (`:14683`) is **null-safe** (`BSStringT::Set` checks `if (!apString)` at `BSString.h:221`), `TESResponse` dialogue voice paths are capped to 260 bytes (`TESResponse.cpp:436`), and `TESScriptCompiler.cpp:569` caps uncompiled script lines at 511 bytes (and `OBSEHooks::ResolveStringArg` caps `$var` expansion at `< 256` bytes at `OBSE/GameAPI.cpp:336`). Thus the `SpeakSoundFunction` overflow is reachable strictly via modded `TESSound` `FNAM >= 512` bytes (`CombatController.cpp:5406-5410`) or compiled `SCDA` bytecode (`TESScriptFunctions.cpp:8680-8701`), NOT via dialogue `TESResponse` or `BSStringT(nullptr)`.
  - In `PrintActorInfo`, the `ActorValue::GetActorValueName` and `%.20s` inventory lines cannot exceed 200 bytes; only line `14180` (`GetFullName()`) overflows.
  - Both `PrintActorInfo` (`:14180`) and `Actor::Kill` (`:14339`) are 100% reachable with **zero mods** via `SetActorFullName`.

### (5) Minimal Stage-4 Runtime Repro Sketch
- **Flags / Fixture:** Standalone `Oblivion64.exe` (any save, `--guard-heap 0`, no `.esp`).
- **Steps (Repro A — `PrintActorInfo` `sdt 9`):**
  ```
  player.SetActorFullName "AAAA...<220 'A' chars>...AAAA"
  prid 14
  sdt 9
  tdt
  ```
  Close console / let 1 frame render.
- **Steps (Repro B — `Actor::Kill` essential knockdown):**
  ```
  player.moveto 00033907
  prid 00033907
  SetActorFullName "AAAA...<220 'A' chars>...AAAA"
  kill
  ```
  (Or any essential NPC such as Baurus `00033907` / Jauffre `00023999` / Martin `00033908`.)
- **Oracle:** Immediate `0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`) in both Repro A and Repro B. Fix: use `snprintf` (and enlarge buffers) in `PrintActorInfo`, `Actor::Kill`, and `Actor::SpeakSoundFunction`.

---

## EVIDENCE_PACKET: PKT-w71c2b-04

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2b-04`
- **Source Leads:** `L-w7-1c2b-11`
- **Primary File / Symbol:** `src/Oblivion/AI/Actor.cpp:9796-9855` (`Actor::DropAddOnObjects`)
- **Rule / Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Severity:** `HIGH`
- **PR Relation:** `NONE`
- **Dedup Check:** Distinct from all `S-1..S-108` / `G-154..G-183`.

### (2) Defect Claim & Violated Invariant
- **Defect:** In `Actor::DropAddOnObjects()` (`Actor.cpp:9796-9855`), both the shield-drop branch (`9802-9804`) and the torch-drop branch (`9825-9827`) unconditionally dereference `NiNode* pnode = pCurrentProcess->GetShieldBone(GetBiped())` and `NiAVObject* pnode = pCurrentProcess->GetTorchBone(GetBiped())` without checking `if (pnode)`—in direct contrast to the weapon-drop branch right below (`9847`: `if (pnode)`). In addition, `pinventory` and `pchange` (`9806-9808`, `9820-9827`) are dereferenced without null checks.
- **Violated Invariant:** `Creature` does **not** override `GetBiped()`, inheriting `TESObjectREFR::GetBiped()` (`TESObjectREFR.cpp:6119-6122`) which returns `0` (`nullptr`). Therefore `MiddleHighProcess::GetShieldBone(0)` (`MiddleHighProcess.cpp:349-354`) returns `pShieldBone`, and `GetTorchBone(0)` (`340-345`) returns `pTorchBone`. However, `MiddleHighProcess::SetCurrentWeapon()` (`MiddleHighProcess.cpp:1049-1064`) explicitly zeroes `pShieldBone = 0; pTorchBone = 0;` whenever `!pWeapon` (and `StoreBonePointers` at `5875-5876` leaves them `0` on any creature skeleton lacking `"Shield"` or `"Torch"` bones). Consequently, killing any `Creature` that has a shield or torch equipped while unarmed (or after weapon disarm/unequip, or on a creature skeleton lacking those bones) returns `pnode == nullptr` and immediately crashes at `Actor.cpp:9803` or `Actor.cpp:9826`.

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/Actor.cpp:9796-9854
void Actor::DropAddOnObjects()
{
    ItemChange* pshieldItem = pCurrentProcess->GetCurrentShield(true);
    if (pshieldItem && !pshieldItem->IsFirstExtraLeveledCreature())
    {
        NiNode*pnode = pCurrentProcess->GetShieldBone(GetBiped());
        NiPoint3 point = pnode->GetWorldTranslate();
        NiPoint3 rotate;
        pnode->GetWorldRotate().ToEulerAnglesXYZ(rotate.x, rotate.y, rotate.z);
        InventoryChanges* pinventory = m_Extra.GetContainerChanges();
        ItemChange* pchange = pinventory->GetWornItem(BO_SHIELD, false);
        TESObjectREFR::SetDroppedItemData(this, DropObject(pshieldItem->GetContainerObject(), pchange->GetExtraDataList()->m_item, 1, &point, &rotate));
        delete pchange;
    }
    bool btorchNotWorn = false;
    ItemChange* ptorchItem = pCurrentProcess->GetCurrentTorch(true);
    if (!ptorchItem)
    {
        ptorchItem = pCurrentProcess->GetCurrentTorch(false);
        btorchNotWorn = true;
    }
    if (ptorchItem)
    {
        InventoryChanges* pinventory = this->m_Extra.GetContainerChanges();
        ItemChange* pchange = pinventory->GetWornItem(BO_TORCH, false);
        if (btorchNotWorn)
            UnEquipObject(pchange->GetContainerObject(), 1, 0, 0, 0, 0);
        else
        {
            NiAVObject* pnode = pCurrentProcess->GetTorchBone(GetBiped());
            NiPoint3 point = pnode->GetWorldTranslate();
            NiPoint3 rotate;
            pnode->GetWorldRotate().ToEulerAnglesXYZ(rotate.x, rotate.y, rotate.z);
            TESObjectREFR::SetDroppedItemData(this, DropObject(ptorchItem->GetContainerObject(), pchange->GetExtraDataList()->m_item, 1, &point, &rotate));
        }
        delete pchange;
    }
    ItemChange* pweaponItem = pCurrentProcess->GetCurrentWeapon(true);
    TESObjectWEAP* pboundWeapon = pCurrentProcess->GetLastBoundWeapon();
    if (pweaponItem && IsWeaponDrawn() && !pweaponItem->IsFirstExtraLeveledCreature()
        && pweaponItem->GetContainerObject() != pboundWeapon)
    {
        ...
        if (pnode)
        {
            NiPoint3 point = pnode->GetWorldTranslate();
            ...
```
```cpp
// src/TESShared/TESObjectREFR.cpp:6119-6122 (inherited by Creature)
BipedAnim* TESObjectREFR::GetBiped()
{
    return 0;
}

// src/Oblivion/AI/MiddleHighProcess.cpp:340-354
NiNode* MiddleHighProcess::GetTorchBone(BipedAnim* apBiped)
{
    if (!apBiped)
        return pTorchBone;
    return ((BipedAnim*)apBiped)->GetParentBone(BIPED_BONE_TORCH);
}
NiNode* MiddleHighProcess::GetShieldBone(BipedAnim* apBiped)
{
    if (!apBiped)
        return pShieldBone;
    return ((BipedAnim*)apBiped)->GetParentBone(BIPED_BONE_SHIELD);
}

// src/Oblivion/AI/MiddleHighProcess.cpp:1049-1064 (SetCurrentWeapon)
    if (pAnimation && pWeapon)
    {
        ...
        StoreBonePointers(...);
    }
    else
    {
        pWeaponBone = 0;
        pTorchBone = 0;
        pShieldBone = 0;
        pSheathedWeaponBone = 0;
        pQuiverBone = 0;
        pArrowBone = 0;
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003`:** Unconditional Windows x64 code.
- **`FP-004` / Scope Precision:**
  - All three callers of `DropAddOnObjects` (`Actor.cpp:4940`, `6002`, `14488`) guarantee `pCurrentProcess != nullptr` (HighProcess), so `pCurrentProcess` itself is not null.
  - Note that the `btorchNotWorn` branch (`9810-9823`) is **not** a guaranteed crash in normal `CheckShieldTorch` flow: `ItemChange::SetWorn(false, false, false)` (`InventoryChanges.cpp:1596-1623`) only unlinks `pExtra` from `pTorch->pExtraObjectList` without clearing `EXTRA_WORN` on the inventory's `ExtraDataList*`, so `pinventory->GetWornItem(BO_TORCH, false)` still finds `pchange`.
  - In contrast, `pnode == nullptr` at `9803` (`GetShieldBone`) and `9826` (`GetTorchBone`) is **100% reachable** on vanilla creatures (`Creature::GetBiped() == 0`) with a shield or torch equipped and no weapon equipped (`pShieldBone == 0` / `pTorchBone == 0`) or without shield/torch bones, whenever `Actor::Kill` (`Actor.cpp:14486-14488`, e.g., `iDeathDropWeaponChance = 100` or `!HasRagDoll()`) calls `DropAddOnObjects()`.

### (5) Minimal Stage-4 Runtime Repro Sketch
- **Flags / Fixture:** Standalone `Oblivion64.exe` (any save, `--guard-heap 0`, no `.esp`).
- **Steps:**
  ```
  setgs iDeathDropWeaponChance 100
  player.placeatme 0002370E 1
  ```
  (Select the spawned vanilla Rat `0002370E` or Goblin/Skeleton creature with no weapon equipped, or unequip its weapon, then:)
  ```
  additem 0001C60B 1
  equipitem 0001C60B
  kill
  ```
  (Iron Shield `0001C60B`, or Torch `0002CF9F`.)
- **Oracle:** Immediate `0xC0000005` null dereference in `Actor::DropAddOnObjects` at `Actor.cpp:9803` (shield) or `Actor.cpp:9826` (torch). Fix: add `if (pnode)` guards (matching line `9847`) plus null checks on `pinventory`, `pchange`, and `pchange->GetExtraDataList()`.

---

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

## EVIDENCE_PACKET: PKT-w71c2b-06

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2b-06`
- **Source Leads:** `L-w7-1c2b-13`
- **Primary File / Symbol:** `src/Oblivion/AI/Actor.h:1556` (`Actor::pAddMovementBlocked`) & `src/Oblivion/AI/Actor.cpp:2077-2111, 3500-3501, 4869-4870`
- **Rule / Axes:** `PB-001` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Severity:** `HIGH`
- **PR Relation:** `NONE`
- **Dedup Check:** Distinct from `S-4`/`G-167`, `S-5`, `S-8`, `S-12`, `S-106`/`G-183`, `S-107`/`G-182`, and `S-108`.

### (2) Defect Claim & Violated Invariant
- **Defect:** `Actor::pAddMovementBlocked` (`Actor.h:1556`) is a raw `TESObjectREFR*` member persisted in `.ess` saves (`Actor.cpp:3500-3501`: `pAddMovementBlocked->GetFormID()`) and consumed on `Actor::Process` (`Actor.cpp:4869-4870` -> `InitiateMovementBlockedPackage(this->pAddMovementBlocked, 1)` -> `PackageTarget::SetTargReference(pBlocker)` at `Actor.cpp:2102`), yet `ProcessLists::ReferDestructorNullOut()` (`ProcessLists.cpp:3492-3629`) **never** scrubs `pactor->pAddMovementBlocked` when the blocking reference is destroyed.
- **Violated Invariant:** Every raw `TESObjectREFR*` stored on a live `Actor` must be nulled across reference destruction (`~TESObjectREFR` / `~Actor` -> `ReferDestructorNullOut`).
- **Chronological Witness (`T0..T3`):**
  - **T0 (`PathLow.cpp:700` -> `Actor.cpp:2084`):** An NPC `A` walking a low-level path fails to activate a blocking teleport door `D` (`0xFFxxxxxx` dynamic/Oblivion-gate/modded door), calling `A->InitiateMovementBlockedPackage(D, false)`, which stores `A->pAddMovementBlocked = D;`.
  - **T1 (`Actor.cpp:2079, 4862-4870`):** Before `A` consumes `pAddMovementBlocked`, `A` enters combat (`InitiateMovementBlockedPackage` returns early at `:2079` `if (IsInCombat(true)) return;` *before* `:2089` `this->pAddMovementBlocked = 0;`), dies, becomes essential-down, or is disabled/unloaded. Thus `A->pAddMovementBlocked` remains `D`.
  - **T2 (`TESObjectREFR::~TESObjectREFR` -> `ProcessLists::ReferDestructorNullOut`):** Dynamic door `D` is deleted (cell temp-data eviction `pcb` / `UnLoadAllTempData`, Oblivion gate teardown, or script/OBSE `DeleteReference`). `ReferDestructorNullOut(D)` (`ProcessLists.cpp:3492-3629`) scrubs `pMyKiller`, `pDialogueItemTarget`, `pCurrentFurniture`, `pTarg`, etc., but never touches `pactor->pAddMovementBlocked`.
  - **T3 (`Actor.cpp:3500-3501` or `Actor.cpp:4870 -> 2102`):** Saving the game executes `this->pAddMovementBlocked->GetFormID()` on freed `D`, or leaving combat calls `InitiateMovementBlockedPackage(D, 1)` -> `SetTargReference(D)` (writing `D->SetTargeted(true)` on freed memory), causing `0xC0000005` UAF under `--guard-heap 1` or writing garbage FormID bytes into `.ess`.

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/Actor.h:1556
    TESObjectREFR* pAddMovementBlocked;           // CC. Name src: OR PDB

// src/Oblivion/Pathfinding/PathLow.cpp:697-701
            else
            {
                LowPathTargets.AddHead(ptarg);
                apActor->InitiateMovementBlockedPackage(pdoorref, false);
            }

// src/Oblivion/AI/Actor.cpp:2077-2106
void Actor::InitiateMovementBlockedPackage(TESObjectREFR* pBlocker, bool abAddpackage)
{
    if (IsInCombat(true))
        return;
    if (!abAddpackage)
    {
        if (pBlocker)
            pAddMovementBlocked = pBlocker;
        else
            this->pAddMovementBlocked = this;
        return;
    }
    this->pAddMovementBlocked = 0;
    ...
    if (pBlocker)
    {
        PackageTarget* pnew = new PackageTarget;
        ppack->SetPackageTarget(pnew);
        ppack->GetPackageTarget()->SetTargType(PTT_REFERENCE);
        ppack->GetPackageTarget()->SetTargReference(pBlocker);
        delete pnew;
    }

// src/Oblivion/AI/Actor.cpp:3497-3503 (Actor::SaveGame)
    if (pSaveLoadGame->GetCurrentVersion() >= 0x45)
    {
        pSaveLoadGame->SaveGameData(&bMurderAlarm, 1);
        UInt32 iaddMovementBlockedID = 0;
        if (pAddMovementBlocked)
            iaddMovementBlockedID = this->pAddMovementBlocked->GetFormID();
        pSaveLoadGame->SaveNumericID(&iaddMovementBlockedID, 4);
    }

// src/Oblivion/AI/Actor.cpp:4862-4871 (Actor::Process)
    if (!IsDead(false) && !bDeadFlag && g_processManager.bRunScheduals && eLifeState != ACTOR_LIFE_STATE_ESSENTIAL_DOWN)
    {
        ...
        if (pAddMovementBlocked)
            InitiateMovementBlockedPackage(this->pAddMovementBlocked, 1);
```
- **Absence of scrub verified across full codebase (`15` total occurrences of `pAddMovementBlocked`):** Only `Actor.cpp` lines `802, 840` (ctors), `2084, 2086, 2089` (`InitiateMovementBlockedPackage`), `3500-3501` (`SaveGame`), `3604` (`Revert`), `3709-3713` (`InitLoadGame`), `4869-4870` (`Process`), `6193` (`LoadGame`), and `Actor.h:1556`. Zero occurrences in `ProcessLists::ReferDestructorNullOut` (`ProcessLists.cpp:3492-3629`).

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-001`:** Not a LoadGame/InitLoadGame swizzle issue (`InitLoadGame` at `Actor.cpp:3709-3713` resolves it properly); the bug is live-session dangling pointer after `pBlocker` destruction.
- **`FP-003`:** Unconditional Windows x64 code.
- **`FP-004`:** Even though `Actor::Process` normally consumes `pAddMovementBlocked` on the next tick, `IsInCombat(true)` returns before clearing it (`Actor.cpp:2079`), and dead/disabled/unloaded actors skip `4869` completely—allowing `pAddMovementBlocked` to persist indefinitely across `pBlocker` deletion and into `SaveGame`. Note also that `TESObjectREFR::~TESObjectREFR` (`TESObjectREFR.cpp:3240`) only calls `ReferDestructorNullOut` if `GetTargeted()` is set, and `InitiateMovementBlockedPackage(pBlocker, false)` never calls `pBlocker->SetTargeted(true)`!

### (5) Minimal Stage-4 Runtime Repro Sketch
- **Flags / Fixture:** Standalone `Oblivion64.exe` with `--guard-heap 1` + minimal `.esp` (or OBSE `DeleteReference` on a locked `0xFFxxxxxx` teleport door blocking an NPC's low-path travel package).
- **Steps:** Have an NPC fail to pass a locked `0xFFxxxxxx` teleport door `D` (`PathLow::MoveActorToNextLowPathStep` sets `pAddMovementBlocked = D`), immediately engage the NPC in combat (or `kill` / `disable` the NPC), destroy `D` (`DeleteReference` / cell eviction + `pcb`), and run `save repro_movblocked`.
- **Oracle:** Deterministic `0xC0000005` UAF AV at `Actor.cpp:3501` (`pAddMovementBlocked->GetFormID()`) under `--guard-heap 1`. Fix: set `pBlocker->SetTargeted(true)` when storing `pAddMovementBlocked`, and scrub `if (pactor->pAddMovementBlocked == apActor) pactor->pAddMovementBlocked = 0;` in `ProcessLists::ReferDestructorNullOut` (and on `Actor::Kill` / `Disable`).

---

## EVIDENCE_PACKET: PKT-w71c2b-07

### (1) Header & Dedup Metadata
- **Packet ID:** `PKT-w71c2b-07`
- **Source Leads:** `L-w7-1c2b-14`
- **Primary File / Symbol:** `src/Oblivion/AI/Actor.cpp:10166-10265` (`Actor::FindASpellToUse`)
- **Rule / Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Severity:** `MEDIUM-HIGH`
- **PR Relation:** `NONE`
- **Dedup Check:** Distinct from all `S-1..S-108` / `G-154..G-183`.

### (2) Defect Claim & Violated Invariant
- **Defect:** `Actor::FindASpellToUse()` (`Actor.cpp:10166-10265`) calls `EffectItem* peffectitem = pspell->GetCostliestEffect((MagicSystem::Range)3, false);` (`10206`) and unconditionally dereferences `peffectitem` (`peffectitem->GetEffectSetting()->data.iMagicSchool` or `peffectitem->data.iRange`) in all 9 non-`POTYPE_SPELL` switch cases (`10214, 10218, 10222, 10226, 10230, 10234, 10238, 10242, 10258`) with no `if (!peffectitem)` guard.
- **Violated Invariant:** `EffectItemList::GetCostliestEffect()` (`EffectItemList.cpp:152-177`) returns `0` (`nullptr`) whenever a `SpellItem` has zero effect items (`plist->IsEmpty()`) or all of its effects are disabled (`IsDisabled()`). `Actor::CheckCast()` (`Actor.cpp:5035-5115`) returns `true` for a 0-effect `SpellItem` on any NPC (cost `0.0f <= magicka`, `this != pPlayer` skips `GetAssociatedSkill()`, and the empty effect loop does not reject empty spells). Moreover, `Actor.cpp:11679` (`FindASpellToUse(POTYPE_SPELL_SELF, MagicSystem::RESTORE_HEALTH, 0)`) passes `abCheckCast = false`, bypassing `CheckCast` altogether for racial/leveled spells. Any NPC carrying a 0-effect mod spell—or any vanilla spell emptied via integrated x64 OBSE `RemoveAllEffectItems`—crashes immediately with `0xC0000005` when `FindASpellToUse` runs (e.g., combat heal / invisibility / water-breathing / UseMagic package).

### (3) Verbatim Primary & Multi-Hop Code Slices (`var\audit_tree\`)
```cpp
// src/Oblivion/AI/Actor.cpp:10201-10261
    for (BSSimpleList<SpellItem*>* pAlltemp = pallSpells; pAlltemp && pAlltemp->m_item; pAlltemp = pAlltemp->m_pkNext)
    {
        if (pAlltemp && pAlltemp->m_item)
        {
        SpellItem* pspell = pAlltemp->m_item;
        EffectItem* peffectitem = pspell->GetCostliestEffect((MagicSystem::Range)3, false);
        EffectItemList* plist = pspell;
        switch (eSpellType)
        {
        case POTYPE_SPELL:
            pspells->AddHead(pspell);
            break;
        case POTYPE_SPELL_MYSTICISM:
            if (peffectitem->GetEffectSetting()->data.iMagicSchool == MagicSystem::MYSTICISM)
                pspells->AddHead(pspell);
            break;
        ...
        case POTYPE_SPELL_SELF:
            if (peffectitem->data.iRange != 0)
                break;
            ...
            break;
        case POTYPE_SPELL_TOUCH:
            if (peffectitem->data.iRange == 1)
                pspells->AddHead(pspell);
            break;
        }
        }
    }

// src/TESShared/Magic/EffectItemList.cpp:152-177
EffectItem* EffectItemList::GetCostliestEffect(MagicSystem::Range aeRange, bool abAreaOnly)
{
    EffectItem* pcostliestItem = 0;
    EffectItemList* plist = this;
    if (plist->IsEmpty())
        return 0;
    SInt32 imaxCost = -1;
    for (; plist; plist = static_cast<EffectItemList*>(plist->m_pkNext))
    {
        EffectItem* pitem = plist->m_item;
        SInt32 ithisCost = (SInt32)pitem->GetCost(0);
        if (pitem->GetEffectSetting()->IsDisabled())
            continue;
        ...
    }
    return pcostliestItem;
}

// src/Oblivion/AI/Actor.cpp:5035-5115 (Actor::CheckCast — returns true for 0-effect NPC spell)
    if (this != pPlayer || !pPlayer->IsGodMode())
    {
        bsilenced = GetActorValue(ActorValue::SILENCE) > 0;
        brangedUnderwater = (IsSwimming() && puseSpell) ? puseSpell->HasTargetEffect() : false;
        float cost = GetSpellCost(puseSpell);
        benoughMagicka = cost <= (abUseBaseMagicka ? (double)GetBaseActorValue(ActorValue::MAGICKA) : (double)GetActorValue(ActorValue::MAGICKA));
        if (this == pPlayer && puseSpell->GetSpellType() != MagicSystem::POWER && puseSpell->GetSpellType() != MagicSystem::LESSER_POWER)
            bskillCheck = GetSkillLevel(puseSpell->GetAssociatedSkill()) >= (SInt32)puseSpell->GetLevel();
    }
    ...
    case MagicSystem::SPELL:
    case MagicSystem::POISON:
        return benoughMagicka && bskillCheck && !bsilenced && !bmultipleBoundEffects && !brangedUnderwater;

// src/OBSE/Commands_Magic.cpp:1297, 2453 (native x64 OBSE console command)
static bool Cmd_RemoveAllEffectItems_Execute(COMMAND_ARGS)
```

### (4) Defense-Counsel Counter-Evidence Check (`FP-001..FP-013`)
- **`FP-003`:** Unconditional Windows x64 code.
- **`FP-004` / Scope Precision:**
  - Note on drill-down question: `HighProcess::GetLeveledSpells()` (`HighProcess.cpp:687-725`) caches and returns `this->pLeveledSpellList`, so `Actor::FindASpellToUse` (`Actor.cpp:10190`) does **not** leak `pleveledSpells`.
  - Zero-effect `SpellItem` records are trivially reachable both from modded `.esp` placeholder spells and at runtime via native x64 OBSE `RemoveAllEffectItems`, and pass `Actor::CheckCast()` on NPCs (plus `Actor.cpp:11679` passes `abCheckCast = false`). Note `MagicMenu.cpp:1031` and `OBSE/Commands_Player.cpp:204` explicitly guard `GetCostliestEffect(...) != nullptr`, proving empty spells are an expected edge case.

### (5) Minimal Stage-4 Runtime Repro Sketch
- **Flags / Fixture:** Standalone `Oblivion64.exe` (any save, `--guard-heap 0`, no `.esp` — uses integrated OBSE `RemoveAllEffectItems`).
- **Steps:** Select any loaded non-essential NPC (e.g. a guard or bandit) and execute in console:
  ```
  eval RemoveAllEffectItems 00000136
  prid <npc_refid>
  addspell 00000136
  modav health -50
  startcombat player
  ```
  (Alternatively, damage an NPC with a 0-effect spell from a minimal `.esp` so combat healing calls `Actor.cpp:11679` -> `FindASpellToUse(POTYPE_SPELL_SELF, RESTORE_HEALTH, 0)`.)
- **Oracle:** Deterministic `0xC0000005` null dereference at `Actor.cpp:10242` (`peffectitem->data.iRange`) in `Actor::FindASpellToUse`. Fix: `if (!peffectitem || !peffectitem->GetEffectSetting()) continue;` immediately after line `10206` (and check `pList->m_item && pList->m_item->GetEffectSetting()` at line `10253`).