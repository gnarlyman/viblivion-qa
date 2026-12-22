### DECISIONS_JSON
```json
{
  "slice_id": "AU-1B-4-1",
  "audit_unit_id": "AU-1B-4-1",
  "killed_leads": [
    {
      "lead_id": "L-w7-1b41-01",
      "status": "KILLED_STAGE2",
      "reason": "DUP_EXISTING",
      "fp_filter_id": null,
      "dormant_shunt": false,
      "dup_of": "S-30",
      "kill_proof": "Checked all IOTask/Queued* destructors (QueuedFile:3191, QueuedDistantLOD:3105, QueuedTreeBillboard:5818, QueuedMagicItem:7221, QueuedTree:7231, QueuedTreeModel:ModelLoader.h:1045, QueuedReference/Character/Helmet/Head/AnimIdle/AttachDistant3DTask/LipTask): none dereference TESForm*, TESObjectREFR*, BSTreeModel*, or pModelLoader in their dtors. The sole UAF at TES.cpp:4986-4989 (delete pModelLoader before delete (IOManager*)pIOManager) is ~NiPointer<Model>/~NiPointer<KFModel> running InterlockedDecrement on Model*/KFModel* freed by ModelLoader::~ModelLoader (ModelLoader.cpp:5499,5518,5531), which is already tracked verbatim in S-30 (PKT-au012-03 Witness T1/Tk: TES.cpp:4986-4989). PR #105 only adds FarDetail::Shutdown() at top of TES::~TES without changing IOManager teardown order."
    },
    {
      "lead_id": "L-w7-1b41-02",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": null,
      "dormant_shunt": false,
      "dup_of": null,
      "kill_proof": "Verified all 6 SSNCrit lock sites codebase-wide (ShadowSceneNode.cpp:760,787,850; TES.cpp:3840; TESLight.cpp:920; TESTerrainLODManager.cpp:1189) and Main::Swap (Main.cpp:3814) / RenderThreadMain (Main.cpp:843): RenderThread NEVER acquires ShadowSceneNode::SSNCrit on 81c0ecd, so holding SSNCrit across UpdateQueuedObjectLightingList -> RenderThreadTouch(RT_TOUCH_LIGHTS) (ShadowSceneNode.cpp:1129) cannot ABBA-deadlock on 81c0ecd (it is a fix-design constraint already documented in S-53). Additionally, ShadowSceneNode::bEnableSSNCrit is initialized true under #ifdef VIBLIVION (ShadowSceneNode.cpp:746) and never cleared (TES.cpp:1166,1315,1469 are #ifndef VIBLIVION dead code per FP-003), so AttachModel:3826/3840 always locks SSNCrit alongside TESLight.cpp:920; the BackgroundCloneThread AddLight vs RenderThread/MainThread race is already tracked by S-53 (PKT-au04-01)."
    },
    {
      "lead_id": "L-w7-1b41-03",
      "status": "KILLED_STAGE2",
      "reason": "DUP_EXISTING",
      "fp_filter_id": null,
      "dormant_shunt": false,
      "dup_of": "S-71",
      "kill_proof": "S-71 (PKT-au1a1b-09) explicitly tracks TESSaveLoadGame::LoadQueuedData unlocked m_pBuffer mutation racing BackgroundCloneThread RestoreSavedAnimationData and specifically cites TES.cpp:3945 (TES::GridArrayLoad -> pSaveLoadGame->LoadQueuedData(0), reached unpaused via TES::ReloadGridCells:1089,1120 <- InitGridCells <- Main.cpp:5145 and TES.cpp:4072). Main.cpp:5972 is inside #else of #ifndef XENON (dead Xbox branch per FP-003)."
    },
    {
      "lead_id": "L-w7-1b41-05",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": null,
      "dormant_shunt": false,
      "dup_of": null,
      "kill_proof": "Full lifecycle search of TESLandTexture / listLandTexts proves TESLandTexture forms are ONLY deleted in TESDataHandler::ClearData (TESDataHandler.cpp:1926), whose only two callers are TES::~TES (TES.cpp:4984, process exit) and TESSaveLoadGame::RevertCurrentChanges (TESSaveLoadGame.cpp:6423) gated by appMain->GameReload() (Main::bReloadContent, initialized 0 at Main.h:246 and Main.cpp:7001 and never set true anywhere). Exit-to-Main-Menu (bResetGame) does not call ClearData(). AttemptFreeAllLandTextures (TESLandTexture.cpp:350) only clears spImage, whereas TES::GetLandMaterialType (TES.cpp:2868) only reads inline HavokData.cMaterialType (TESLandTexture.cpp:369). Thus plasttex cannot dangle mid-session (no UAF/crash); ignoring ishiftedy/pWorldSpace only causes a benign vanilla footstep/material cache mismatch."
    },
    {
      "lead_id": "L-w7-1b41-08",
      "status": "KILLED_STAGE2",
      "reason": "DUP_EXISTING",
      "fp_filter_id": null,
      "dormant_shunt": false,
      "dup_of": "S-78",
      "kill_proof": "TES::TestAllCells (TES.cpp:4324-4332) contains no buffer overflow of its own; it dispatches pDataHandler->CheckModels(false) (line 4328) and pDataHandler->CheckIcons() (line 4330). Both sinks and the exact tac 1 -> TES.cpp:4328 -> TESDataHandler.cpp:3718/4216/4242/4261 trigger path are already explicitly tracked in S-78 (PKT-au1a2-05, Summary item 3 and Witness T2)."
    },
    {
      "lead_id": "L-w7-1b41-11",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "dup_of": null,
      "kill_proof": "Full codebase xref of ClearData() confirms TESPackage::~TESPackage (Package.cpp:339-351) deletes pPackLoc/pPackTarg directly and calls TESForm::ClearData() (not TESPackage::ClearData()), none of the 6 TESPackage subclasses call ClearData(), and the sole reachable caller dispatching TESPackage::ClearData() is TESDataHandler::ConstructObject (TESDataHandler.cpp:1286-1292: 'pnewform->ClearData(); pnewform->InitializeData();'), which immediately runs TESPackage::InitializeData (Package.cpp:355-366) resetting pPackLoc = 0 and pPackTarg = 0 before any other method or destructor can observe the form."
    },
    {
      "lead_id": "L-w7-1b41-12",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": null,
      "dormant_shunt": false,
      "dup_of": null,
      "kill_proof": "TESPackage inherits TESForm::GetFormEditorID() (TESForm.h:301: 'virtual const char* GetFormEditorID() { return \"\"; }') and neither TESPackage nor any of its 6 subclasses (AlarmPackage, CombatController, DialoguePackage, FleePackage, SpectatorPackage, TrespassPackage) overrides it. Thus Package.cpp:1857 sprintf into char message[MAX_PATH] (260 bytes) always receives \"\" and writes exactly 95 bytes including NUL; overflow is impossible in Oblivion64.exe."
    }
  ],
  "survived_packets": [
    "PKT-w71b41-01",
    "PKT-w71b41-02",
    "PKT-w71b41-03",
    "PKT-w71b41-04",
    "PKT-w71b41-05",
    "PKT-w71b41-06",
    "PKT-w71b41-07",
    "PKT-w71b41-08"
  ],
  "ripple_checks": [
    {
      "ripple_id": "RIP-047",
      "status": "COVERED_BY_PKT",
      "ref": "S-30 (PKT-au012-03 already covers TES.cpp:4986-4989; no other IOTask dtor dereferences pDataHandler/BSTreeManager/pModelLoader; PR #105 leaves teardown order unchanged)"
    },
    {
      "ripple_id": "RIP-105",
      "status": "SAFE",
      "ref": "RenderThread never acquires SSNCrit on 81c0ecd (verified all 6 SSNCrit sites and Main::Swap/RenderThreadMain); ABBA deadlock warning is already documented as a fix constraint on S-53 (PKT-au04-01)"
    },
    {
      "ripple_id": "RIP-149",
      "status": "COVERED_BY_PKT",
      "ref": "S-71 (PKT-au1a1b-09 explicitly covers TES.cpp:3945 LoadQueuedData(0) unpaused via ReloadGridCells/InitGridCells; Main.cpp:5972 is dead #ifdef XENON per FP-003)"
    },
    {
      "ripple_id": "RIP-163",
      "status": "COVERED_BY_PKT",
      "ref": "S-78 (PKT-au1a2-05 explicitly covers TES.cpp:4328 tac 1 -> TESDataHandler::CheckModels/CheckIcons and BuildFileList:1009-1010)"
    }
  ],
  "new_ripples": [
    {
      "kind": "HORIZONTAL_SIBLING",
      "target": "src/TESShared/Settings/XGameSetting.cpp:57-59 (GameSettingCollection::ReadSetting)",
      "reason": "Unclamped _alloca(pfile->GetChunkSize()) + GetChunkData(pmessage, 0) without NUL termination on ST_STRING GMST DATA chunks; feeds unbounded GMST strings into fixed stack buffers.",
      "parent_pkt": "PKT-w71b41-04"
    },
    {
      "kind": "HORIZONTAL_SIBLING",
      "target": "src/TESShared/TESLandTexture.cpp:190-192 (TESLandTexture::Load)",
      "reason": "Identical unclamped _alloca(apFile->GetChunkSize()) in 'DIDE' (EDID) chunk handler triggers 0xC00000FD stack exhaustion on 'XXXX'-extended LTEX records.",
      "parent_pkt": "PKT-w71b41-05"
    },
    {
      "kind": "SINK_CALLSITE_SIBLING",
      "target": "src/TESShared/PackageList.cpp:207, src/Oblivion/AI/Actor.cpp:10831, src/Oblivion/AI/HighProcess.cpp:8455, src/Oblivion/AI/LowProcess.cpp:3579,3587,3664, src/Oblivion/AI/MiddleHighProcess.cpp:5293,5337, src/Oblivion/AI/MiddleLowProcess.cpp:392,400,462",
      "reason": "All 10 live unchecked PackageTypeNames[(SInt8)GetPackType()] array-index sinks dereferencing wild pointers when TESPackage::Load accepts out-of-range PKDT cPackType.",
      "parent_pkt": "PKT-w71b41-08"
    }
  ]
}
```

---

## EVIDENCE_PACKET: PKT-w71b41-01

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w71b41-01`
- **Merged Stage-1 Leads:** `L-w7-1b41-04`
- **Playbook Rule & Axes:** `PB-002`, `PB-009` (`TEARDOWN_ORDER`, `ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/TESShared/TES.cpp:3603-3615` (`TES::RunScripts`) & `src/TESShared/TES.cpp:613-616` (`TES::RemoveRunScriptOnceRef`)
- **Impact Class:** Deterministic Use-After-Free (`0xC0000005` crash / virtual dispatch on freed `TESObjectREFR*`)
- **Severity Estimate:** `CRITICAL`
- **`pr_relation`:** `NONE` (PR `#105` does not touch `RunScripts` or `RemoveRunScriptOnceRef`)
- **Ripple Ref:** `NONE`
- **Dedup Check:** Distinct from `S-102` (`TESObjectCELL::RunScripts` pre-fetched `BSSimpleList` node UAF) and `S-108` (`ReferDestructorNullOut` / `ExtraPackage`/`ExtraFollower`). Not tracked in `S-1..S-108` or `G-154..G-183`.

### Block 2: Defect Claim & Violated Engine Invariant
`TES::RunScripts()` detaches `pRunScriptOnceRefList` into stack local `plist` and zeroes `pRunScriptOnceRefList = 0` (`TES.cpp:3603-3606`) **before** iterating `plist` and executing `pref->RunScript()` (`:3607-3612`). `TESScriptRunManager.cpp:458-462` specifically queues non-attached references (`!pref->GetParentCell() || !pref->GetParentCell()->GetAttached()`) into `pRunScriptOnceRefList` whenever a script `set`s a variable on them. If an earlier reference's `RunScript()` synchronously destroys a sibling reference still waiting in `plist` — via `DeleteFullActorCopy` (`TESScriptFunctions.cpp:3896`: `delete apRefObject;`) or `PurgeCellBuffers` (`TESScriptFunctions.cpp:1022`: `tes->ClearAllCells(1, 0)` unloading unattached buffered cells and deleting their non-persistent refs) — `TESObjectREFR::~TESObjectREFR()` (`TESObjectREFR.cpp:3237`) calls `tes->RemoveRunScriptOnceRef(this)` (`TES.cpp:613-616`). Because `pRunScriptOnceRefList` is already `0`, `RemoveRunScriptOnceRef` is a silent no-op and fails to scrub the freed pointer from local `plist`. On the subsequent loop iteration, `TES::RunScripts()` calls `pref->RunScript()` on the freed `TESObjectREFR*`, triggering an immediate `0xC0000005` UAF under `--guard-heap 1`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

**1. Primary site — `src/TESShared/TES.cpp:3603-3618` (`TES::RunScripts`, no `#ifdef` guards):**
```cpp
3603:     BSSimpleList<TESObjectREFR*>* plist = pRunScriptOnceRefList;
3604:     if (plist)
3605:     {
3606:         pRunScriptOnceRefList = 0;
3607:         for (BSSimpleList<TESObjectREFR*>* ptempList = plist; ptempList; ptempList = ptempList->m_pkNext)
3608:         {
3609:             TESObjectREFR* pref = ptempList->m_item;
3610:             if (pref)
3611:                 pref->RunScript();
3612:         }
3613:         plist->RemoveAll();
3614:         delete plist;
3615:     }
3616:     Script::DisablePendingDisabledReferences();
3617:     g_bRunningScripts = false;
3618: }
```

**2. Broken scrub registry — `src/TESShared/TES.cpp:613-616` (`TES::RemoveRunScriptOnceRef`):**
```cpp
613: void TES::RemoveRunScriptOnceRef(TESObjectREFR* apRef)
614: {
615:     if (apRef && pRunScriptOnceRefList)
616:         pRunScriptOnceRefList->Remove(apRef);
617: }
```

**3. Queueing site — `src/TESShared/TESScriptRunManager.cpp:457-464` (sole caller of `AddRunScriptOnceRef`):**
```cpp
457:         if ((pRefObj && pRefObj->pForm) || apFunctionOwner)
458:         {
459:             TESObjectREFR* pref = pRefObj ? dynamic_cast<TESObjectREFR*>((TESForm*)pRefObj->pForm) : apFunctionOwner;
460:             if (pref && !pref->GetTemporary()
461:                 && (!pref->GetParentCell() || !pref->GetParentCell()->GetAttached()))
462:                 tes->AddRunScriptOnceRef(pref);
463:         }
```

**4. Destructor scrub attempt — `src/TESShared/TESObjectREFR.cpp:3236-3237` (`TESObjectREFR::~TESObjectREFR`):**
```cpp
3236:         Script::RemovePendingDisabledReference(this);
3237:         tes->RemoveRunScriptOnceRef(this);
```

**5. Synchronous script `delete` triggers — `src/TESShared/TESScriptFunctions.cpp:3882-3905` (`DeleteFullActorCopy`) & `1020-1026` (`PurgeCellBuffers`):**
```cpp
3882: bool Script::DeleteFullCopyFunction(SCRIPT_FUNCTION_ARGS)
3883: {
3884:     afReturnValue = 0.0;
3885:     if (apRefObject && apRefObject->IsActor())
3886:     {
3887:         UInt32 refID = apRefObject->GetFormID();
3888:         TESDataHandler* dataHandler = pDataHandler;
3889:         if (dataHandler->IsFormIDCreated(refID))
3890:         {
3891:             UInt32 baseRefID = apRefObject->GetObjectReference()->GetFormID();
3892:             dataHandler = pDataHandler;
3893:             if (dataHandler->IsFormIDCreated(baseRefID))
3894:             {
3895:                 TESForm* pBase = apRefObject->GetObjectReference();
3896:                 delete apRefObject;
3897:                 pDataHandler->ReleaseForm(pBase);
3898:                 delete pBase;
3899:                 return false;
3900:             }
3901:         }
3902:     }
3903:     return true;
3904: }
```
```cpp
1020: bool Script::PurgeCellBuffers(SCRIPT_FUNCTION_ARGS)
1021: {
1022:     tes->ClearAllCells(1, 0);
1023:     tes->CleanUpUnusedTextures(false);
1024:     appMain->CleanUpMemory(true);
1025:     return true;
1026: }
```

### Block 4: Defense-Counsel Counter-Evidence Check
- **Does `g_bRunningScripts` (`TES.cpp:3576`) prevent the bug?** No; `g_bRunningScripts` only blocks recursive re-entry into `TES::RunScripts()`, not synchronous `delete apRefObject` inside `pref->RunScript()`.
- **Does `AddRunScriptOnceRef` skip `0xFFxxxxxx` refs?** No; `TESScriptRunManager.cpp:460` checks `!pref->GetTemporary()`, which tests `FORM_Temporary` (`0x4000`), NOT `0xFFxxxxxx` created refs (per `FP-010`). Both `CreateFullActorCopy` actors and non-persistent refs in unattached buffered cells have `GetTemporary() == false` and `!GetParentCell()->GetAttached() == true`.
- **Does `FP-004` apply?** No; both `DeleteFullActorCopy` and `PurgeCellBuffers` are standard script commands callable from any object/quest script in `.esp` mods.
- **Note on `TES::~TES()` (`TES.cpp:4955`):** A `#ifdef VIBLIVION` fix already nulled `pRunScriptOnceRefList = 0` during teardown, showing the port already recognized `RemoveRunScriptOnceRef` is called during cell unload, yet missed the detach-before-iterate gap inside `TES::RunScripts()`.

### Block 5: Minimal Stage-4 Runtime Repro Sketch
- **Flags:** `Oblivion64.exe --guard-heap 1`
- **Setup (minimal `.esp`):** Define a scripted actor base (or two scripted refs `refA`, `refB` in an unattached buffered cell; or create two `CreateFullActorCopy` clones of a scripted NPC in an unattached cell). `refA`'s script calls `refB.DeleteFullActorCopy` (or `PurgeCellBuffers`) when `var == 1`. A quest script executes `set refB.var to 1` then `set refA.var to 1` (`AddHead` orders `plist` as `[refA, refB]`).
- **Oracle:** Next frame `TES::RunScripts()` runs `refA->RunScript()` -> `delete refB` (`RemoveRunScriptOnceRef` misses detached `plist`) -> `refB->RunScript()` faults immediately with `0xC0000005` AV at `TES.cpp:3611`.

---

## EVIDENCE_PACKET: PKT-w71b41-02

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w71b41-02`
- **Merged Stage-1 Leads:** `L-w7-1b41-06`
- **Playbook Rule & Axes:** `PB-001`, `PB-004` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`, `BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/TESShared/TES.cpp:569-609` (`TES::GetSaveSize`, `TES::SaveGame`) & `src/TESShared/TES.cpp:2496-2514` (`TES::AddDeadCount`)
- **Impact Class:** Deterministic Use-After-Free (`0xC0000005`) on `save` + ~65 KB Heap Buffer Overflow & `.ess` Corruption at `>= 10,921` dead base actors
- **Severity Estimate:** `CRITICAL`
- **`pr_relation`:** `NONE` (PR `#105` does not touch `DeadCount`, `TES::GetSaveSize`, or `TES::SaveGame`)
- **Ripple Ref:** `NONE`
- **Dedup Check:** Distinct from `S-1`, `S-59`, `S-65`, `S-85` (which are `ExtraDataList`, `SaveGame`/`UnloadForm`, `SaveGlobals`, and `InventoryChanges` `UInt16` wraps). Not tracked in `S-1..S-108` or `G-154..G-183`.

### Block 2: Defect Claim & Violated Engine Invariant
`TES::DeadCount` (`BSSimpleList<DeadCountObject*>`) has two coupled `CRITICAL` defects:
1. **Unscrubbed Raw `TESActorBase*` UAF (`PB-001`):** `Actor::Kill()` (`Actor.cpp:14438-14439`) calls `tes->AddDeadCount(GetActorBase(false), 1)`, storing a raw `TESActorBase*` in `DeadCountObject::pActorBase` (`TES.cpp:2513`). When a `0xFFxxxxxx` dynamic actor base created by `CreateFullActorCopy` (`TESScriptFunctions.cpp:8493-8519`, used in vanilla Shivering Isles SE09 and mods/console) is killed and then deleted via `DeleteFullActorCopy` (`TESScriptFunctions.cpp:3896-3898`: `delete apRefObject; pDataHandler->ReleaseForm(pBase); delete pBase;`), neither `TESNPC::~TESNPC`, `TESCreature::~TESCreature`, `TESForm::~TESForm`, nor `DeleteFullCopyFunction` removes `pBase` from `tes->DeadCount`. The next `save` runs `TES::SaveGame()` (`TES.cpp:600-601`), dereferencing `((TESForm*)pdeadCount->pActorBase)->GetFormID()` on freed memory -> deterministic `0xC0000005` UAF under `--guard-heap 1` (or corrupt FormID written to `.ess`).
2. **`UInt16` Save-Size Wraparound Heap Buffer Overflow (`PB-004`):** `TES::GetSaveSize()` (`TES.cpp:571-579`) accumulates `isize = 6 + 4 + DeadCount.ItemsInList() * 6 + 4` in a 16-bit `UInt16`. At `10,921` distinct dead base actors (`14 + 65,526 = 65,540`), `isize` wraps modulo `65,536` to `4`. `TESSaveLoadGame::SaveGlobalData` (`TESSaveLoadGame.cpp:7266`, `SAVE_GLOBAL_SECTION:7203-7213`) allocates `CreateBuffer(4)` (4 bytes!) and invokes `tes->SaveGame()`, which writes **65,540 bytes** into the 4-byte heap slab via unchecked `SaveGameData` (`memcpy`) -> ~65 KB heap buffer overflow and `.ess` truncation.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

**1. Primary sites — `src/TESShared/TES.cpp:569-609` (`TES::GetSaveSize`, `TES::SaveGame`) & `2496-2515` (`TES::AddDeadCount`):**
```cpp
569: UInt16 TES::GetSaveSize()
570: {
571:     UInt16 isize = 0;
572:     if (pSaveLoadGame->UseSaveGameBlocks())
573:         isize = 6;
574:     isize += 4;
575:     isize += DeadCount.ItemsInList() * 6;
576:     if (pSaveLoadGame->GetCurrentVersion() >= 0x32)
577:         isize += 4;
578:     LOG_SAVE_SIZE(isize, OBLIVION_SRC_LINE(0x1591, 0x154C, 0x1538), "..\\TES Shared\\TES.cpp");
579:     return isize;
580: }
...
584: void TES::SaveGame()
585: {
586: #if OBLIVION_VERSION < OBLIVION_1_2_0214
587:     SAVE_BLOCK_BEGIN_LOG();
588: #else
589:     SAVE_BLOCK_BEGIN();
590: #endif
591:     BSSimpleList<DeadCountObject*>* plist = &DeadCount;
592:     UInt32 icount = plist->ItemsInList();
593:     pSaveLoadGame->SaveGameData(&icount, 4);
594:     for (; plist; plist = plist->m_pkNext)
595:     {
596:         DeadCountObject* pdeadCount = plist->m_item;
597:         if (pdeadCount)
598:         {
599:             UInt32 iactorBaseID = 0;
600:             if (pdeadCount->pActorBase)
601:                 iactorBaseID = ((TESForm*)pdeadCount->pActorBase)->GetFormID();
602:             pSaveLoadGame->SaveNumericID(&iactorBaseID, 4);
603:             pSaveLoadGame->SaveGameData(&pdeadCount->scount, 2);
604:         }
605:     }
606:     if (pSaveLoadGame->GetCurrentVersion() >= 0x32)
607:         pSaveLoadGame->SaveGameData(&fCellAppTime, 4);
608:     SAVE_BLOCK_END(OBLIVION_SRC_LINE(0x15F0, 0x15AB, 0x1597), "..\\TES Shared\\TES.cpp");
609: }
```
```cpp
2496: void TES::AddDeadCount(TESActorBase* apObject, SInt16 ascount)
2497: {
...
2511:     DeadCountObject* pNew = new DeadCountObject;
2512:     pNew->scount = ascount;
2513:     pNew->pActorBase = apObject;
2514:     DeadCount.AddHead(pNew);
2515: }
```

**2. `Actor::Kill` insertion — `src/Oblivion/AI/Actor.cpp:14438-14439`:**
```cpp
14438:         TESActorBase* pActorBase = GetActorBase(false);
14439:         tes->AddDeadCount(pActorBase, 1);
```

**3. Dynamic base creation & deletion without scrubbing `DeadCount` — `src/TESShared/TESScriptFunctions.cpp:8499-8519, 3882-3901`, `src/TESShared/TESNPC.cpp:594-597`, `src/TESShared/TESCreature.cpp:512-515`:**
```cpp
8499:     TESForm* pcopyform = prefbase ? TESDataHandler::CreateFormOfType(prefbase->cFormType) : 0;
8500:     TESActorBase* pcopybase = dynamic_cast<TESActorBase*>(pcopyform);
...
8517:         pDataHandler->AddFormToDataHandler(pcopybase);
8518:         pSaveLoadGame->AddCreatedBaseObject(pcopybase);
```
```cpp
3895:                 TESForm* pBase = apRefObject->GetObjectReference();
3896:                 delete apRefObject;
3897:                 pDataHandler->ReleaseForm(pBase);
3898:                 delete pBase;
3899:                 return false;
```
```cpp
// TESNPC.cpp:594-597
594: TESNPC::~TESNPC()
595: {
596:     ClearData();
597: }
// TESCreature.cpp:512-515
512: TESCreature::~TESCreature()
513: {
514:     ClearData();
515: }
```

**4. Save caller allocating exact `UInt16 isize` — `src/TESShared/TESSaveLoadGame.cpp:7201-7213, 7266, 544-550`:**
```cpp
7201: #define SAVE_GLOBAL_SECTION(apFile, GetSize, Save, acName) \
7202:     { \
7203:         isize = GetSize; \
7204:         WRITE_SECTION_SIZE(apFile, &isize); \
7205:         if (isize) \
7206:         { \
7207:             if (m_pSaveLoadStats) \
7208:                 m_pSaveLoadStats->AddExtraStat(isize, acName); \
7209:             UInt8* pSection = (UInt8*)CreateBuffer(isize); \
7210:             Save; \
7211:             SaveBuffer(apFile, pSection, isize); \
7212:             DestroyBuffer(pSection); \
7213:         } \
7214:     }
...
7266:     SAVE_GLOBAL_SECTION(apFile, tes->GetSaveSize(), tes->SaveGame(), "TES Class")
```
```cpp
544: void TESSaveLoadGame::SaveGameData(void* apData, UInt32 aiSize)
545: {
546:     if (GetLoading())
547:         MessageHandler::pHandler->Assert("Error: TESSaveLoadGame::SaveGameData() was called while loading.\n");
548:     memcpy(m_pBuffer, apData, aiSize);
549:     AdvanceBuffer(aiSize);
550: }
```

### Block 4: Defense-Counsel Counter-Evidence Check
- **Does `TESForm::~TESForm` (`TESForm.cpp:1098-1107`) or `TESDataHandler::ReleaseForm` (`TESDataHandler.cpp:3933`) scrub `tes->DeadCount`?** No — full codebase grep of `DeadCount` confirms only 14 references, all inside `TES.h`/`TES.cpp` (`GetSaveSize`, `SaveGame`, `ClearDeadCountList`, `GetDeadCount`, `AddDeadCount`), with no `RemoveDeadCount` helper at all.
- **Does `DeleteFullCopyFunction` actually run in vanilla gameplay?** Yes — vanilla Oblivion / Shivering Isles uses `CreateFullActorCopy` + `DeleteFullActorCopy` (e.g. player clone in SE09), and both are standard console/script commands.
- **Does `SAVE_GLOBAL_SECTION` catch `UInt16` wraparound?** No; `isize` is `UInt16` (`TESSaveLoadGame.cpp:7219`) and `TES::GetSaveSize()` returns `UInt16`. (If `isize` wraps to `0` at exact multiple of `65536`, `if (isize)` silently drops the entire `"TES Class"` global block including `fCellAppTime` and all kill counts!)

### Block 5: Minimal Stage-4 Runtime Repro Sketch
- **Variant A (UAF, zero `.esp` required, works on any save or new game):**
  1. Launch `Oblivion64.exe --guard-heap 1` and load any save (or `coc TestingHall`).
  2. Console: `player.CreateFullActorCopy` -> select the spawned clone (`0xFFxxxxxx` ref) -> `kill` -> `DeleteFullActorCopy` -> `save deadcount_uaf`.
  3. **Oracle:** Immediate `0xC0000005` read AV in `TES::SaveGame()` (`TES.cpp:601`) reading `pdeadCount->pActorBase->GetFormID()` from unmapped page-heap memory.
- **Variant B (`UInt16` wraparound):**
  1. Script/batch loop creating and killing `10,921` distinct `CreateFullActorCopy` clones (without deleting them), then `save deadcount_wrap`.
  2. **Oracle:** Immediate `0xC0000005` write AV in `TESSaveLoadGame::SaveGameData` (`memcpy` past 4-byte `CreateBuffer(4)` slab under `--guard-heap 1`).

---

## EVIDENCE_PACKET: PKT-w71b41-03

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w71b41-03`
- **Merged Stage-1 Leads:** `L-w7-1b41-07`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/TESShared/TES.cpp:2874-2894` (`TES::LoadGame`)
- **Impact Class:** Heap Buffer Over-Read (`0xC0000005`) / Unbounded OOM & Hang on truncated, corrupted, or `UInt16`-wrapped `.ess` global block
- **Severity Estimate:** `HIGH`
- **`pr_relation`:** `NONE`
- **Ripple Ref:** `NONE`
- **Dedup Check:** Distinct from `S-63`/`S-64`/`S-65` (`TESSaveLoadGame` record loaders) and `S-95` (`TESObjectREFR::LoadHavokData`). Not tracked in `S-1..S-108` or `G-154..G-183`.

### Block 2: Defect Claim & Violated Engine Invariant
`TESSaveLoadGame::LoadGlobalData` (`TESSaveLoadGame.cpp:7601`, `LOAD_GLOBAL_BLOCK:7389-7401`) reads a `UInt16 isize` section length from the `.ess` file, allocates a fixed heap slab `CreateBuffer(isize)` of exact size `isize`, reads `isize` bytes into it, and calls `tes->LoadGame()`. Inside `TES::LoadGame()` (`TES.cpp:2879-2893`), a 32-bit `UInt32 icount` is read from `m_pBuffer` and used directly as the loop bound `for (UInt32 i = 0; i < icount; i++)` without validating `icount` against the remaining buffer bytes (`iblockSize` / `isize`). Each iteration calls `LoadNumericID(&iactorBaseID, 4)` + `LoadGameData(&scount, 2)`, which perform unchecked `memcpy` + `AdvanceBuffer` (`TESSaveLoadGame.cpp:469-476`). `LOAD_BLOCK_END` only checks the cursor **after** the loop exits. Consequently, any `.ess` whose `"TES Class"` global block has `icount > (isize - 14) / 6` (including any save corrupted by `PKT-w71b41-02`'s `UInt16` wraparound, or a crafted/truncated `.ess`) reads linearly past the end of the `isize`-byte heap buffer (up to `~25.7 GB` for `icount = 0xFFFFFFFF`), triggering an immediate `0xC0000005` heap over-read under `--guard-heap 1` (or multi-billion-iteration hang / OOM allocating `DeadCountObject` nodes).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

**1. Primary site — `src/TESShared/TES.cpp:2874-2906` (`TES::LoadGame`):**
```cpp
2874: void TES::LoadGame()
2875: {
2876:     LOAD_BLOCK_BEGIN_OUTER(OBLIVION_SRC_LINE(0x15F6, 0x15B1, 0x159D), "..\\TES Shared\\TES.cpp");
2877:     if (pSaveLoadGame->GetCurrentVersion() >= 0x14)
2878:     {
2879:         UInt32 icount;
2880:         pSaveLoadGame->LoadGameData(&icount, 4);
2881:         for (UInt32 i = 0; i < icount; i++)
2882:         {
2883:             UInt32 iactorBaseID;
2884:             SInt16 scount;
2885:             pSaveLoadGame->LoadNumericID(&iactorBaseID, 4);
2886:             pSaveLoadGame->LoadGameData(&scount, 2);
2887:             if (iactorBaseID)
2888:             {
2889:                 TESActorBase* pactorBase = dynamic_cast<TESActorBase*>(TESForm::GetFormByNumericID(iactorBaseID));
2890:                 if (pactorBase)
2891:                     AddDeadCount(pactorBase, scount);
2892:             }
2893:         }
2894:     }
2895:     if (pSaveLoadGame->GetCurrentVersion() >= 0x32)
2896:         pSaveLoadGame->LoadGameData(&fCellAppTime, 4);
...
2905:     LOAD_BLOCK_END(OBLIVION_SRC_LINE(0x16E4, 0x169F, 0x168B), "..\\TES Shared\\TES.cpp");
2906: }
```

**2. Caller & fixed slab allocation — `src/TESShared/TESSaveLoadGame.cpp:7389-7401, 7601`:**
```cpp
7389: #define LOAD_GLOBAL_BLOCK(name, call) \
7390:     { \
7391:         READ_SECTION_SIZE(apFile, &isize); \
7392:         if (isize) \
7393:         { \
7394:             if (m_pSaveLoadStats) \
7395:                 m_pSaveLoadStats->AddExtraStat(isize, name); \
7396:             UInt8* pBuffer = (UInt8*)CreateBuffer(isize); \
7397:             ReadFile(apFile, pBuffer, isize); \
7398:             call; \
7399:             DestroyBuffer(pBuffer); \
7400:         } \
7401:     }
...
7601:     LOAD_GLOBAL_BLOCK("TES Class", tes->LoadGame());
```

**3. Unchecked buffer read — `src/TESShared/TESSaveLoadGame.cpp:469-476` & `TESSaveLoadGame.h:505-525, 530-564`:**
```cpp
469: void TESSaveLoadGame::LoadGameData(void* apData, UInt32 aiSize)
470: {
471:     memcpy(apData, m_pBuffer, aiSize);
472: #ifdef XENON
473:     NiEndian::Swap32((char*)apData, aiSize / 4);
474: #endif
475:     AdvanceBuffer(aiSize);
476: }
```
(`LOAD_BLOCK_BEGIN_OUTER` only reads the 4-byte `'KOLB'` tag and 2-byte `iblockSize`; `LOAD_BLOCK_END` only checks `icurrentBufferPosition > iblockSize + istartBufferPosition` *after* the loop completes.)

### Block 4: Defense-Counsel Counter-Evidence Check
- **Does `LoadGameData` or `LoadNumericID` check buffer end?** No; `LoadGameData` is raw `memcpy(apData, m_pBuffer, aiSize); AdvanceBuffer(aiSize);` with no slab-end pointer tracked.
- **Does `LOAD_BLOCK_BEGIN_OUTER` reject `icount` larger than `iblockSize`?** No; `iblockSize` is read into a local `UInt16` and never consulted until `LOAD_BLOCK_END` at line 2905.
- **Can `icount` exceed `isize` in non-adversarial saves?** Yes — any save hitting `PKT-w71b41-02`'s `UInt16` `GetSaveSize()` wrap writes a large `icount` alongside a wrapped `UInt16 isize`, and any truncated/corrupted `.ess` triggers the same immediate over-read.

### Block 5: Minimal Stage-4 Runtime Repro Sketch
- **Flags:** `Oblivion64.exe --guard-heap 1`
- **Setup:** Take any valid `.ess`, locate the `"TES Class"` global block (immediately after `LoadGlobals` in `LoadGlobalData`), keep `isize` small (e.g., 14 bytes), and patch the 4-byte `icount` field right after the `'KOLB'`+`iblockSize` header to `0x00010000`.
- **Steps:** Load the patched `.ess` via `load <save>`.
- **Oracle:** Immediate `0xC0000005` read AV in `TESSaveLoadGame::LoadGameData` (`memcpy`) from `TES::LoadGame` (`TES.cpp:2885-2886`) reading into the guard page immediately following the 14-byte `CreateBuffer(14)` slab.

---

## EVIDENCE_PACKET: PKT-w71b41-04

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w71b41-04`
- **Merged Stage-1 Leads:** `L-w7-1b41-09`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`)
- **Primary Location & Symbol:** `src/TESShared/TES.cpp:980-1013` (`TES::PreloadTemporaryParticleEffects`) & `src/TESShared/TES.cpp:1749-1766` (`TES::SaveWorld`)
- **Impact Class:** Deterministic `/GS` Stack Buffer Overflow (`0xC0000409` `STATUS_STACK_BUFFER_OVERRUN`)
- **Severity Estimate:** `HIGH`
- **`pr_relation`:** `NONE` (PR `#105` does not touch either function)
- **Ripple Ref:** `NONE`
- **Dedup Check:** Distinct TU/sinks from `G-166` (`MagicShaderHitEffect`), `G-174` (`Main::DisplayDebugText`), `S-43` (`ModelLoader`), `S-78` (`TESFile`/`TESDataHandler`), `S-93` (`InventoryChanges`), `S-98` (`TESObjectREFR`), `S-103` (`TESObjectCELL`). Not tracked in `S-1..S-108` or `G-154..G-183`.

### Block 2: Defect Claim & Violated Engine Invariant
Two functions in `TES.cpp` copy unbounded mod/console strings into fixed `260`-byte (`MAX_PATH` / `0x104`) stack buffers using `sprintf` / `strcpy` + `strcat`:
1. **`TES::PreloadTemporaryParticleEffects` (`TES.cpp:980, 999-1013`):** Formats `"Data\\Textures\\%s"` (14-byte prefix + NUL) with `sBloodTextureDefault`, `sBloodTextureExtra1`, and `sBloodTextureExtra2` into `char texname[MAX_PATH]` (260 bytes). `GameSettingCollection::ReadSetting` (`XGameSetting.cpp:55-61`, dispatched from `TESDataHandler::ConstructObject:1468-1476`) loads `ST_STRING` `GMST` records from `.esp` plugins with **zero length limit**. Any `.esp` setting any of those three GMSTs to `>= 246` characters overflows `texname[260]` at game startup -> `/GS` `0xC0000409`.
2. **`TES::SaveWorld` (`TES.cpp:1749-1766`):** Executes unbounded `strcpy(pfileName, apFileName)` + `strcat(pfileName, ".hkx")` (4-byte suffix + NUL) into `char pfileName[0x104]` (260 bytes). Its console/script caller `Script::SaveWorldFunction` (`TESScriptFunctions.cpp:3701-3709`) parses `SCRIPT_PARAM_CHAR` (`TESScript.cpp:1717-1731`) into a **512-byte** `char pfileName[0x200]` (`SCRIPT_WORD::pText[0x200]` / `SCRIPT_LINE::pLine[0x200]` in `TESScriptCompiler.h:34,115`). Passing any filename `>= 256` characters via console `SaveWorld <260 chars>` overflows `TES::SaveWorld`'s `pfileName[0x104]` -> `/GS` `0xC0000409`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

**1. Primary site A — `src/TESShared/TES.cpp:980-1015` (`TES::PreloadTemporaryParticleEffects`):**
```cpp
980: void TES::PreloadTemporaryParticleEffects()
981: {
982:     char texname[MAX_PATH];
...
999:     if (*sBloodTextureDefault.uValue.str)
1000:     {
1001:         sprintf(texname, "%s\\%s\\%s", "Data", "Textures", sBloodTextureDefault.uValue.str);
1002:         BloodDecalPreload1 = CreateTextureImage(texname, 0, 0);
1003:     }
1004:     if (*sBloodTextureExtra1.uValue.str)
1005:     {
1006:         sprintf(texname, "%s\\%s\\%s", "Data", "Textures", sBloodTextureExtra1.uValue.str);
1007:         BloodDecalPreload2 = CreateTextureImage(texname, 0, 0);
1008:     }
1009:     if (*sBloodTextureExtra2.uValue.str)
1010:     {
1011:         sprintf(texname, "%s\\%s\\%s", "Data", "Textures", sBloodTextureExtra2.uValue.str);
1012:         BloodDecalPreload3 = CreateTextureImage(texname, 0, 0);
1013:     }
```

**2. Uncapped `.esp` GMST loader — `src/TESShared/TESDataHandler.cpp:1468-1477` & `src/TESShared/Settings/XGameSetting.cpp:38-66`:**
```cpp
// TESDataHandler.cpp:1468-1477
1468:     case 3:
1469:     {
1470:         if (file->GetTESChunk() == 'DIDE')
1471:         {
1472:             char* pMessage = (char*)_alloca(file->GetChunkSize());
1473:             file->GetChunkData(pMessage, 0);
1474:             GameSettingCollection* pColl = &SettingT<GameSettingCollection>::stCollection; pColl->ReadSetting(file, pMessage);
1475:         }
1476:         return 1;
1477:     }
```
```cpp
// XGameSetting.cpp:55-61
55:             case Setting::ST_STRING:
56:             {
57:                 char* pmessage = (char*)_alloca(pfile->GetChunkSize());
58:                 bres = pfile->GetChunkData(pmessage, 0);
59:                 *&arSetting = pmessage;
60:                 break;
61:             }
```

**3. Primary site B & 512-byte console caller — `src/TESShared/TES.cpp:1749-1766` (`TES::SaveWorld`), `src/TESShared/TESScriptFunctions.cpp:3701-3709` (`Script::SaveWorldFunction`), `src/TESShared/TESScript.cpp:1717-1731`:**
```cpp
// TES.cpp:1749-1766
1749: void TES::SaveWorld(const char* apFileName)
1750: {
1751:     if (!apFileName)
1752:         return;
1753:     TESObjectCELL* pcell = tes->pInteriorCell;
1754:     bhkWorld* pw;
1755:     if (pcell && pcell->GetInterior())
1756:         pw = (bhkWorld*)pcell->GetExtra()->GetBHKWorld();
1757:     else
1758:         pw = (bhkWorld*)TESObjectCELL::ExteriorWorld();
1759:     if (pw)
1760:     {
1761:         char pfileName[0x104];
1762:         strcpy(pfileName, apFileName);
1763:         strcat(pfileName, ".hkx");
1764:         pw->SaveSnapshot(pfileName);
1765:     }
1766: }
```
```cpp
// TESScriptFunctions.cpp:3701-3709 & 12098
3701: bool Script::SaveWorldFunction(SCRIPT_FUNCTION_ARGS)
3702: {
3703:     char pfileName[0x200];
3704:     if (!ParseParameters(apParameters, apCompiledParams, auiOffset, apRefObject,
3705:             apContainer, apScript, apScriptLocals, pfileName))
3706:         return false;
3707:     tes->SaveWorld(pfileName);
3708:     return true;
3709: }
12098: { "SaveWorld", "", FUNCTION_SAVE_WORLD, "Save hkWorld <filename>", false, 0, 1, g_akParams_Char, &Script::SaveWorldFunction, &ScriptCompiler::StandardCompile, 0, false, false },
```
```cpp
// TESScript.cpp:1717-1731
1717:             case SCRIPT_PARAM_CHAR:
1718:             {
1719:                 SInt16 sSize = *(UInt16*)(apCompiledParams + auiOffset);
1720:                 auiOffset += 2;
1721:                 if (apScript->GetInitialized())
1722:                 {
1723:                     char* pOut = va_arg(args, char*);
1724:                     memcpy(pOut, apCompiledParams + auiOffset, sSize);
1725:                     pOut[sSize] = 0;
```

### Block 4: Defense-Counsel Counter-Evidence Check
- **Does `INISettingCollection::ReadSetting` (`XINISetting.cpp:147`) cap `sBloodTexture*` at 255 bytes?** No — `sBloodTextureDefault`/`Extra1`/`Extra2` are `SettingT<GameSettingCollection>` (`CombatFormulas.cpp:962-970`), NOT `INISettingCollection`, so they are loaded via `XGameSetting.cpp:57-59` with zero cap.
- **Does `TES::SaveWorld` require an interior or exterior `bhkWorld`?** Both are non-null in any loaded cell (`ExteriorWorld()` in exterior, `GetExtra()->GetBHKWorld()` in interior).
- **Does `SCRIPT_LINE::pLine` / `SCRIPT_WORD::pText` cap console strings below 256?** No — both are `char[0x200]` (`512` bytes, `TESScriptCompiler.h:34,115`), matching `Script::SaveWorldFunction`'s `char pfileName[0x200]` (`512` bytes), nearly double `TES::SaveWorld`'s `char pfileName[0x104]` (`260` bytes).

### Block 5: Minimal Stage-4 Runtime Repro Sketch
- **Variant A (Zero-`.esp` 1-line console repro, any save):**
  1. Launch `Oblivion64.exe`, load any save (or `coc TestingHall`).
  2. Console: `SaveWorld <300 'A's>` (e.g., `SaveWorld AAAA...` 300 chars).
  3. **Oracle:** Immediate `0xC0000409` `/GS` stack buffer overrun in `TES::SaveWorld` (`TES.cpp:1762-1763`).
- **Variant B (Startup `.esp` GMST repro):**
  1. Enable a minimal `.esp` overriding `GMST` `sBloodTextureDefault` with a 280-char string and launch `Oblivion64.exe`.
  2. **Oracle:** Immediate `0xC0000409` `/GS` stack buffer overrun in `TES::PreloadTemporaryParticleEffects` (`TES.cpp:1001`).

---

## EVIDENCE_PACKET: PKT-w71b41-05

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w71b41-05`
- **Merged Stage-1 Leads:** `L-w7-1b41-10`
- **Playbook Rule & Axes:** `PB-004` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`)
- **Primary Location & Symbol:** `src/TESShared/Package.cpp:505-511` (`TESPackage::Load`)
- **Impact Class:** Deterministic Stack Exhaustion Crash (`0xC00000FD` `STATUS_STACK_OVERFLOW`) on plugin load
- **Severity Estimate:** `HIGH`
- **`pr_relation`:** `NONE` (PR `#105` does not touch `Package.cpp`)
- **Ripple Ref:** `NONE`
- **Dedup Check:** Distinct TU/form loader from `S-77` (`TESFile::LoadTESInfo` / `TESDataHandler::ConstructObject`) and `S-104` (`TESObjectCELL::Load`). Not tracked in `S-1..S-108` or `G-154..G-183`.

### Block 2: Defect Claim & Violated Engine Invariant
In `TESPackage::Load` (`Package.cpp:505-511`), the `'DIDE'` (`EDID`) subrecord handler passes `apFile->GetChunkSize()` directly into `_alloca()` without any upper bound before calling `apFile->GetChunkData(pMessage, 0x200)`. Although `GetChunkData` clamps the copy to `0x200` bytes and `TESPackage` inherits no-op `TESForm::SetFormEditorID` (`TESForm.h:305`), `TESFile::ReadChunkHeader` (`TESFile.cpp:964-970`) supports `'XXXX'` 32-bit extended chunk sizes: a valid 4-byte `'XXXX'` subrecord (which does **not** trigger `S-76`/`G-176`) followed by an `'EDID'` subrecord inside a `PACK` record sets `m_actualChunkSize` up to `0xFFFFFFFF`. `_alloca(apFile->GetChunkSize())` then probes past the thread stack guard page and immediately crashes `Oblivion64.exe` with `0xC00000FD` (`STATUS_STACK_OVERFLOW`) during startup `CompileFiles`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

**1. Primary site — `src/TESShared/Package.cpp:470-514` (`TESPackage::Load`):**
```cpp
470: bool TESPackage::Load(TESFile* apFile)
471: {
472:     if ((UInt8)apFile->GetTESForm() != PACK_ID)
473:         return false;
474:     LoadForm(apFile);
475:     do
476:     {
477:         switch ((SInt32)apFile->GetTESChunk())
478:         {
...
505:         case 'DIDE':
506:             {
507:                 char* pMessage = (char*)_alloca(apFile->GetChunkSize());
508:                 apFile->GetChunkData(pMessage, 0x200);
509:                 SetFormEditorID(pMessage);
510:             }
511:             break;
```

**2. 32-bit `m_actualChunkSize` via valid 4-byte `'XXXX'` — `src/TESShared/TESFile.cpp:962-971` (`TESFile::ReadChunkHeader`):**
```cpp
962:     m_currentchunkID = (CHUNK_ID)(tempchunk.chunk);
963:     m_actualChunkSize = tempchunk.length;
964:     if (tempchunk.chunk == 'XXXX')
965:     {
966:         UInt32 tempint = 0;
967:         GetChunkData(&tempint, 0);
968:         NextChunk();
969:         m_actualChunkSize = tempint;
970:     }
971:     return true;
```

**3. `GetChunkData` & `SetFormEditorID` verification — `src/TESShared/TESFile.cpp:855-866` & `src/TESShared/TESForm.h:305`:**
```cpp
// TESFile.cpp:855-866
855: bool TESFile::GetChunkData(void* pdata, UInt32 maxSize)
856: {
857:     if (!m_actualChunkSize)
858:         return true;
...
864:     if (maxSize && m_actualChunkSize > maxSize)
865:     {
866:         ((char*)pdata)[maxSize - 1] = 0;
```
```cpp
// TESForm.h:305
305:     virtual bool SetFormEditorID(const char* apEditorID) { return true; } // 36
```

### Block 4: Defense-Counsel Counter-Evidence Check
- **Refinement of Stage-1 lead:** Stage-1 also suggested 0-byte or unterminated `< 0x200` chunks cause an OOB `strlen` read inside `SetFormEditorID`. Verification disproves that sub-claim: `TESPackage` inherits `TESForm::SetFormEditorID` (`{ return true; }`), which never reads `pMessage`, and `GetChunkData` returns early on `m_actualChunkSize == 0`.
- **Why `_alloca` still crashes:** `_alloca(apFile->GetChunkSize())` executes at line 507 *before* `GetChunkData(pMessage, 0x200)` and *before* `SetFormEditorID`. With a 4-byte `'XXXX'` subrecord specifying e.g. `0x01000000` (16 MB), `ReadChunkHeader` completes cleanly (4 bytes copied into `UInt32 tempint`), `NextChunk()` advances to `'EDID'`, `m_actualChunkSize` is set to `0x01000000`, and `_alloca(0x01000000)` unconditionally calls `__chkstk` -> `0xC00000FD` `STATUS_STACK_OVERFLOW`.
- **Does `FP-003` or `FP-004` apply?** No; `TESDataHandler::CompileFiles -> ConstructObjectList -> ConstructObject -> TESPackage::Load` is unconditional for every enabled `.esp` containing a `PACK` record.

### Block 5: Minimal Stage-4 Runtime Repro Sketch
- **Setup:** Build a minimal `.esp` with one `GRUP PACK` containing a `PACK` record whose first subrecord is `XXXX` (`length = 4`, payload `0x01000000` = 16 MB) followed by `EDID` (`length = 0`).
- **Steps:** Enable the `.esp` in `Plugins.txt` and launch `Oblivion64.exe`.
- **Oracle:** Deterministic `0xC00000FD` (`STATUS_STACK_OVERFLOW`) in `__chkstk` called from `TESPackage::Load` (`Package.cpp:507`).

---

## EVIDENCE_PACKET: PKT-w71b41-06

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w71b41-06`
- **Merged Stage-1 Leads:** `L-w7-1b41-13`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Primary Location & Symbol:** `src/TESShared/Package.cpp:1275-1299` (`TESPackage::IsTargetAnActor`)
- **Impact Class:** Deterministic Null Pointer Dereference (`0xC0000005`) during AI package target selection
- **Severity Estimate:** `HIGH`
- **`pr_relation`:** `NONE`
- **Ripple Ref:** `NONE`
- **Dedup Check:** Not tracked in `S-1..S-108` or `G-154..G-183`.

### Block 2: Defect Claim & Violated Engine Invariant
`TESPackage::IsTargetAnActor()` (`Package.cpp:1275-1299`) null-checks `pTarget->GetTargReference()` in `case PTT_REFERENCE:` (`:1283`), but **omits the null check on `pTarget->GetTargObject()` in `case PTT_OBJECT:` (`:1287-1293`)**, directly executing `pTarget->GetTargObject()->GetFormType()`. Both `PackageTarget::InitItem()` (`PackageTarget.cpp:144-156`, on an `.esp` `PACK` with `PTDT` `eTargType == PTT_OBJECT (1)` and `iFormID == 0` or an unresolved FormID) and `PackageTarget::InitLoadGame()` (`PackageTarget.cpp:299-307`, when loading a `.ess` after removing the plugin that defined the target base object) leave `eTargType == PTT_OBJECT (1)` with `pObject == nullptr`. Whenever an actor executes a `PTYPE_FOLLOW (1)`, `PTYPE_ESCORT (2)`, or `PTYPE_ACCOMPANY (7)` package with such a target, `HighProcess::SetTargetForPackage` (`HighProcess.cpp:3818`), `MiddleHighProcess::SetTargetForPackage` (`MiddleHighProcess.cpp:3583`), or `LowProcess::SetTargetForPackage` (`LowProcess.cpp:1756, 2723`) calls `IsTargetAnActor()`, immediately crashing with `0xC0000005` dereferencing `nullptr->GetFormType()`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

**1. Primary site — `src/TESShared/Package.cpp:1275-1299` (`TESPackage::IsTargetAnActor`):**
```cpp
1275: bool TESPackage::IsTargetAnActor()
1276: {
1277:     bool bflag = false;
1278:     PackageTarget* pTarget = pPackTarg;
1279:     if (!pTarget)
1280:         return false;
1281:     switch (pTarget->GetTargType())
1282:     {
1283:     case PTT_REFERENCE:
1284:         if (pTarget->GetTargReference() && pTarget->GetTargReference()->IsActor())
1285:             bflag = true;
1286:         break;
1287:     case PTT_OBJECT:
1288:         {
1289:             UInt8 etype = pTarget->GetTargObject()->GetFormType();
1290:             if (etype == 0x23 || etype == 0x24)
1291:                 bflag = true;
1292:             break;
1293:         }
1294:     case PTT_TYPE:
1295:         {
1296:             SInt32 objectType = pTarget->GetTargObjectType();
1297:             if (objectType >= 0xF && objectType <= 0x10)
1298:                 bflag = true;
1299:             break;
1300:         }
1301:     }
1302:     return bflag;
1303: }
```

**2. Nullable `pObject` construction — `src/TESShared/PackageTarget.cpp:144-156` (`InitItem`), `299-307` (`InitLoadGame`), `325-330` (`GetTargObject`):**
```cpp
144:     case 1:
145:         pObject = TESForm::GetFormByNumericID(tempint);
146:         if (pObject)
147:             return;
148:         if (apOwner)
149:         {
150:             if (apOwner->GetFormEditorIDLength())
151:                 Warning("Unable to find Package Target Object (%08X) on owner object \"%s\".", tempint, apOwner->GetFormEditorID());
152:             else
153:                 Warning("Unable to find Package Target Object (%08X) on owner object (%08X).", tempint, apOwner->GetFormID());
154:         }
155:         else
156:             Warning("Unable to find Package Target Object (%08X) on unknown owner.", tempint);
157:         return;
```
```cpp
299: void PackageTarget::InitLoadGame()
300: {
301:     switch (eTargType)
302:     {
303:     case PTT_REFERENCE:
304:     case PTT_OBJECT:
305:         pRefOrObj = TESForm::GetFormByNumericID((UInt32)(uintptr_t)pRefOrObj);
306:         break;
307:     }
308: }
...
325: TESForm* PackageTarget::GetTargObject()
326: {
327:     if (eTargType == 1)
328:         return (TESForm*)pReference;
329:     return 0;
330: }
```

**3. Reachable callers omitting `GetTargObject()` check — `src/Oblivion/AI/HighProcess.cpp:3817-3819`, `src/Oblivion/AI/MiddleHighProcess.cpp:3582-3584`, `src/Oblivion/AI/LowProcess.cpp:1755-1757, 2722-2724`:**
```cpp
// HighProcess.cpp:3817-3819
3817:     SInt32 etype = (SInt8)pPack->GetPackType();
3818:     if (etype > 0 && (etype <= 2 || etype == 7) && pPack->IsTargetAnActor())
3819:         pPack->SetEscortTargetForPackage(apActor);

// MiddleHighProcess.cpp:3582-3584
3582:     SInt32 etype = (SInt8)pPack->GetPackType();
3583:     if (etype > 0 && (etype <= 2 || etype == 7) && pPack->IsTargetAnActor())
3584:         pPack->SetEscortTargetForPackage(apActor);

// LowProcess.cpp:2722-2724
2722:     if (this->pCurrentPackage && (ppack != this->pCurrentPackage || !apActor->GetCurrentTarget())
2723:         && this->pCurrentPackage->IsTargetAnActor() && this->pCurrentPackage->GetPackType())
2724:         this->pCurrentPackage->SetEscortTargetForPackage(apActor);
```

### Block 4: Defense-Counsel Counter-Evidence Check
- **Refinement of Stage-1 lead (`CalculateProcedureType` lines 1742, 1750, 1761, 1804, 1814, 1818):** Checked `POTYPE_NONE` (`src/TESShared/Defines.h:158`: `POTYPE_NONE = 0`). Because `GetTargReference()`, `GetTargObject()`, and `GetTargObjectType()` each return `0` when `eTargType` doesn't match (or the active slot is null/0), `if (!pPackTarg->GetTargReference() && !pPackTarg->GetTargObject() && !pPackTarg->GetTargObjectType())` at lines 1742 and 1804 **does** guard against null `pReference`/`pObject` in `CalculateProcedureType`. That sub-claim is dropped; only `IsTargetAnActor()` (`Package.cpp:1289`) is vulnerable.
- **Does `SetTargetForPackage` skip packages whose `ePROCEDURE_TYPE == PACKAGE_PROCEDURE_NONE`?** `LowProcess::SetCurrentPackage` (`LowProcess.cpp:2722-2724`) calls `this->pCurrentPackage->IsTargetAnActor()` unconditionally when `GetPackType() != 0`, BEFORE checking `ePROCEDURE_TYPE`! Likewise `HighProcess::SetTargetForPackage` (`:3818`) and `MiddleHighProcess::SetTargetForPackage` (`:3583`) check only `etype` (`1`, `2`, or `7`), NOT `ePROCEDURE_TYPE` or `GetTargObject() != nullptr`!
- **Does `FP-004` apply?** No — `InitItem` explicitly warns-and-continues on unresolved `PTT_OBJECT`, and `InitLoadGame` leaves `pObject == nullptr` on dropped plugins; none of the 5 callers of `IsTargetAnActor()` guard `GetTargObject() != nullptr`.

### Block 5: Minimal Stage-4 Runtime Repro Sketch
- **Setup (minimal `.esp`):** Define a `PACK` with `PKDT` (`cPackType = 1` = `PTYPE_FOLLOW`) and `PTDT` (`eTargType = 1` = `PTT_OBJECT`, `iFormID = 0x00000000` or nonexistent ID), and assign it via `AddScriptPackage` (or an NPC's package list) to any NPC in `TestingHall`.
- **Steps:** Launch `Oblivion64.exe` with the `.esp`, `coc TestingHall`, and execute `AddScriptPackage <packID>` on an NPC (or wait 1 AI tick for package pickup).
- **Oracle:** Immediate `0xC0000005` null-read AV at `TESPackage::IsTargetAnActor` (`Package.cpp:1289`, reading `cFormType` at `+0x04` of `nullptr`).

---

## EVIDENCE_PACKET: PKT-w71b41-07

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w71b41-07`
- **Merged Stage-1 Leads:** `L-w7-1b41-14`
- **Playbook Rule & Axes:** `PB-012` (`RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/TESShared/TES.cpp:766-782` (`TES::UpdateCellLOD`)
- **Impact Class:** Deterministic Null Pointer Dereference (`0xC0000005`) at Main Menu on toggling Distant Land (`tll` / Video Options)
- **Severity Estimate:** `MEDIUM`
- **`pr_relation`:** `NONE`
- **Ripple Ref:** `NONE`
- **Dedup Check:** Distinct from `S-44` (`QueuedTreeBillboard::CreateBillboard` null `spDistant3DNode`). Not tracked in `S-1..S-108` or `G-154..G-183`.

### Block 2: Defect Claim & Violated Engine Invariant
`TES::UpdateCellLOD()` (`TES.cpp:766-782`) iterates every `GridCell* pgridcell = pGridCellA->Get(x, y)` and checks `if (pgridcell)` (which is always non-null because `GridCellArray::Get` returns `&pGridCellA[iDimension * aiX + aiY]`), then **unconditionally dereferences `pgridcell->pCell->GetLand()` without checking `pgridcell->pCell != nullptr`**. At the Main Menu after startup (`Main.cpp:5044-5062`, default empty `sStartingCell`), `tes->SetWorldSpace(Tamriel)` has populated `pWorldSpace` and initialized its `TESTerrainLODManager`, `tes->pInteriorCell` is `nullptr`, and all `pGridCellA` slots have `pCell == nullptr`. Invoking `tll` (console `ToggleLODLandFunction`, `TESScriptFunctions.cpp:4121-4139`) or enabling Distant Land in Video Options (`TESTerrainLODManager::SetLandLODEnableWithForceLoad(true)`, `TESTerrainLODManager.cpp:851-875`) at the Main Menu calls `UpdateLODTerrain` -> `UpdateLODTerrainManager` (`!tes->GetInterior()` is true!) -> `TESTerrainLODQuad::SelectMeshes` (`TESTerrainLODQuad.cpp:537`) -> `tes->UpdateCellLOD()` -> immediate `0xC0000005` null dereference on `pgridcell->pCell->GetLand()`.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

**1. Primary site — `src/TESShared/TES.cpp:766-782` (`TES::UpdateCellLOD`):**
```cpp
766: void TES::UpdateCellLOD()
767: {
768:     for (UInt32 x = 0; x < uGridsToLoad.UInt(); ++x)
769:     {
770:         for (UInt32 y = 0; y < uGridsToLoad.UInt(); ++y)
771:         {
772:             GridCell* pgridcell = pGridCellA->Get(x, y);
773:             if (pgridcell)
774:             {
775:                 TESObjectLAND* pland = pgridcell->pCell->GetLand();
776:                 if (pland)
777:                     pland->InitLandscapeLODTexturing();
778:             }
779:         }
780:     }
781: }
```

**2. Main-menu worldspace initialized with empty `pGridCellA` — `src/Oblivion/Misc/Main.cpp:5044, 5058-5061` & `src/TESShared/GridCell.cpp:56-64, 83-86`:**
```cpp
// Main.cpp:5044, 5058-5061
5044:     tes->SetWorldSpace((TESWorldSpace*)pDataHandler->GetWorldSpaceList()->m_item);
...
5058:     bool bCell = strlen(sStartingCell.uValue.str) != 0;
5059:     if (bCell || (strlen(sStartingCellX.uValue.str)
5060:             && strlen(sStartingCellY.uValue.str)))
```
```cpp
// GridCell.cpp:58-63, 83-86
61:     pGridCellA = new GridCell[this->iDimension * this->iDimension];
62:     memset(pGridCellA, 0, iDimension * iDimension * sizeof(GridCell));
...
83: GridCell* GridCellArray::Get(UInt32 aiX, UInt32 aiY)
84: {
85:     return &pGridCellA[iDimension * aiX + aiY];
86: }
```

**3. Reachable Main-Menu trigger chain — `src/TESShared/TESScriptFunctions.cpp:4121-4141` (`tll`), `src/TESShared/TESTerrainLODManager.cpp:354-404, 582-591, 851-875`, `src/TESShared/TESTerrainLODQuad.cpp:532-538`:**
```cpp
// TESScriptFunctions.cpp:4121-4141
4121: bool Script::ToggleLODLandFunction(SCRIPT_FUNCTION_ARGS)
4122: {
4123:     bool bDisplay = !BSShaderManager::bDisplayLODLand;
4124:     BSShaderManager::bDisplayLODLand = bDisplay;
4125:     bDisplayLODLandINI.uValue.b = bDisplay;
...
4139:     TESTerrainLODManager::UpdateLODTerrain(pPlayer->GetLocationOnReference(), false);
4140:     return true;
4141: }
```
```cpp
// TESTerrainLODManager.cpp:354-357, 395-404
354: void TESTerrainLODManager::UpdateLODTerrainManager(NiPoint3 pCameraPosition, TESTerrainLODManager* pManager, bool abLoadTime)
355: {
356:     if (bForceHideLODLand.uValue.b || tes->GetInterior())
357:         return;
...
398:         TESTerrainLODQuad* pquad = pLOD->pLODRoot;
399:         if (TESTerrainLODManager::bLODDisplayed && !tes->GetInterior() && pLODworld == pManager->pWorldSpace)
400:             pquad->SelectMeshes(tes->GetLandRoot(), fdist, cameraPos, abLoadTime);
```
```cpp
// TESTerrainLODQuad.cpp:532-538
532:     if (eLoadStatus == TQLS_LOADED || eLoadStatus == TQLS_TOBEFREED)
533:     {
534:         apParentNode->AttachChild((NiAVObject*)(NiRefObject*)pQuadMesh, true);
535:         eLoadStatus = TQLS_INUSE;
536: #if OBLIVION_VERSION >= OBLIVION_1_2_0214
537:         tes->UpdateCellLOD();
538: #endif
539:     }
```

### Block 4: Defense-Counsel Counter-Evidence Check
- **Refinement of Stage-1 lead (`L-w7-1b41-14` sub-claims killed as safe):**
  1. `GetLand()` in `GetLandHeight:1800`, `GetLandNormal:1820`, `GetLandColor:1840`, `GetLandGeometry:1858`, `GetLandTexture:1892`, `LoadGridCell:3222`, `TestAllCells:4457`: `TESObjectCELL::GetLand()` (`TESObjectCELL.cpp:2517-2526`) **lazy-allocates** `pCellLand = new TESObjectLAND` for every exterior non-persistent cell, returning `0` only if `GetInterior() || (GetFormFlags() & 0x400)`. `TESWorldSpace::AddCell` (`TESWorldSpace.cpp:1448-1471`) rejects interior cells and routes `GetQuestObject()` (`0x400`) cells to `pPersistentCell`, never `pCellMap`, so `GetGridCellCell` / `pWorldSpace->LoadCell` never yields a cell with null `GetLand()`.
  2. `TES::MoveWater` (`TES.cpp:2641`): `TES::InitializeWater` (`TES.cpp:1515-1527`) allocates `pgridcell->pWater` for all grid slots at startup (never freed until `~GridCellArray`), and `TESWater::UpdateFromCell` (`TESWater.cpp:383`) null-checks `apCell`.
  3. `TES::CreateFurnitureList` (`TES.cpp:3060`): All callers run with either `pInteriorCell != nullptr` or an already-loaded exterior grid (`FP-004`).
- **Why `TES::UpdateCellLOD` (`TES.cpp:775`) survives:** Unlike `CreateFurnitureList`, `tll` / Video Options Distant Land toggle is directly callable at the Main Menu where `pWorldSpace` is Tamriel, `pInteriorCell == nullptr`, and every `pGridCellA` slot has `pCell == nullptr`, bypassing `UpdateLODTerrainManager`'s `tes->GetInterior()` guard and crashing on `nullptr->GetLand()`.

### Block 5: Minimal Stage-4 Runtime Repro Sketch
- **Flags:** `Oblivion64.exe` (default Main Menu startup, no `.esp`/save needed)
- **Steps:** At the Main Menu, open console (`~`) and run `tll` (if Distant Land is on, run `tll` once to disable and `tll` a second time to re-enable; or toggle Distant Land off then on in Options -> Video).
- **Oracle:** Immediate `0xC0000005` null-pointer read AV in `TES::UpdateCellLOD` (`TES.cpp:775`, calling `GetLand()` on `pgridcell->pCell == nullptr`).

---

## EVIDENCE_PACKET: PKT-w71b41-08

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w71b41-08`
- **Merged Stage-1 Leads:** `L-w7-1b41-15`
- **Playbook Rule & Axes:** `PB-004`, `PB-012` (`BUFFER_ARITHMETIC`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/TESShared/Package.cpp:481-497, 785-816` (`TESPackage::Load`, `TESPackage::SetPackType`) -> `PackageTypeNames[(SInt8)cPackType]` (`PackageList.cpp:207`, `Actor.cpp:10831`, `HighProcess.cpp:8455`, `LowProcess.cpp:3579`, `MiddleHighProcess.cpp:5293`, `MiddleLowProcess.cpp:392`)
- **Impact Class:** Out-of-Bounds Global Array Read & Wild-Pointer Crash (`0xC0000005`) on corrupted/modded `.esp` `PKDT` `cPackType`
- **Severity Estimate:** `HIGH`
- **`pr_relation`:** `NONE`
- **Ripple Ref:** `NONE`
- **Dedup Check:** Not tracked in `S-1..S-108` or `G-154..G-183`.

### Block 2: Defect Claim & Violated Engine Invariant
`TESPackage::Load()` (`Package.cpp:481-497`) reads signed `char cPackType` (`-128..127`) from a plugin's 4-byte (`OLD_PACKAGE_DATA`) or 8-byte (`PACKAGE_DATA`) `PKDT` subrecord and passes it unvalidated to `TESPackage::SetPackType()` (`Package.cpp:785-816`), which unconditionally stores `PackData.cPackType = newType` (`:815`). Every AI/debug site that formats a package's type name indexes the 33-element global pointer array `char* PackageTypeNames[33]` (`Package.cpp:231`) directly with `(SInt8)GetPackType()` without checking `0 <= idx < 33` — including `PackageList.cpp:207` (package pickup when actor is console-targeted), `Actor::GetCurrentPackageType` (`Actor.cpp:10831`, used by `sdt 1` + `tdt`), `HighProcess.cpp:8455`, `LowProcess.cpp:3579, 3587, 3664`, `MiddleHighProcess.cpp:5293, 5337`, and `MiddleLowProcess.cpp:392, 400, 462`. Any `.esp` `PACK` with `cPackType < 0` (e.g. `PTYPE_NONE == -1` / `0xFF`, or `-128`) or `cPackType >= 33` (e.g. `127`) reads arbitrary adjacent `.data` memory as a 64-bit `const char*` pointer (`PackageTypeNames[-1]` .. `PackageTypeNames[127]`, spanning `-1024..+1016` bytes outside the array) and passes it to `sprintf`, triggering an immediate `0xC0000005` wild-pointer read AV.

### Block 3: Verbatim Primary & Multi-Hop Code Slices

**1. Unvalidated load & store — `src/TESShared/Package.cpp:231, 479-498, 785-816`:**
```cpp
231: char* PackageTypeNames[33] = { const_cast<char*>("Find"), /* ... 33 entries total ... */ const_cast<char*>("Movement Blocked") };
...
479:         case 'TDKP':
480:             {
481:                 UInt32 size = apFile->GetChunkSize();
482:                 if (size == 4)
483:                 {
484:                     OLD_PACKAGE_DATA PData;
485:                     memset(&PData, 0, sizeof(PData));
486:                     apFile->GetChunkData(&PData, size);
487:                     PackData.iPackFlags = PData.sPackFlags;
488:                     SetPackType((PTYPE)PData.cPackType);
489:                 }
490:                 else if (size == 8)
491:                 {
492:                     PACKAGE_DATA PData;
493:                     memset(&PData, 0, sizeof(PData));
494:                     apFile->GetChunkData(&PData, 8);
495:                     PackData.iPackFlags = PData.iPackFlags;
496:                     SetPackType((PTYPE)PData.cPackType);
497:                 }
...
785: void TESPackage::SetPackType(PTYPE aeType)
786: {
787:     SInt32 newType = aeType;
788:     if (newType == (SInt8)PackData.cPackType)
789:         return;
...
815:     PackData.cPackType = newType;
816: }
```

**2. Unchecked OOB array-index sinks — `src/TESShared/PackageList.cpp:203-210`, `src/Oblivion/AI/Actor.cpp:10828-10833`, `src/Oblivion/AI/HighProcess.cpp:8453-8458`:**
```cpp
// PackageList.cpp:203-210
203:         if (Interface::GetTargetREFR() == apActor)
204:         {
205:             char string[300];
206:             const char* pID = pPack->GetFormEditorID();
207:             const char* pType = PackageTypeNames[pPack->GetPackType()];
208:             sprintf(string, "%s Picked Package %s (%s)", apActor->GetFullName(), pType, pID);
209:             Interface::PrintLine(string);
210:         }
```
```cpp
// Actor.cpp:10828-10833
10828: const char* Actor::GetCurrentPackageType()
10829: {
10830:     if (pCurrentProcess && pCurrentProcess->pCurrentPackage)
10831:         return PackageTypeNames[(SInt8)pCurrentProcess->pCurrentPackage->GetPackType()];
10832:     return 0;
10833: }
```
```cpp
// HighProcess.cpp:8453-8458
8453:                     if (Interface::GetTargetREFR() == apActor)
8454:                     {
8455:                         sprintf(string, "%s is done with %s", apActor->GetFullName(), PackageTypeNames[pCurrentPackage->GetPackType()]);
8456:                         if (!pText || _mbsicmp((unsigned char*)string, (unsigned char*)pText))
8457:                             Interface::PrintLine(string);
8458:                     }
```

### Block 4: Defense-Counsel Counter-Evidence Check
- **Refinement of Stage-1 lead (`SetEscortTargetForPackage` & `GetPackageTypeName` killed as safe/dead):**
  1. `TESPackage::GetPackageTypeName()` (`Package.h:282`) has zero callers codebase-wide (dead inline), **but** 10 live callers index `PackageTypeNames[(SInt8)GetPackType()]` directly.
  2. In `TESPackage::SetEscortTargetForPackage` (`Package.cpp:1357-1381`): `TESObjectREFR::GetExtra()` (`TESObjectREFR.h:462`) returns `&m_Extra` (never null for a non-null `TESObjectREFR*`), and all 5 callers (`HighProcess.cpp:3819`, `MiddleHighProcess.cpp:3584`, `LowProcess.cpp:1741, 1757, 2724`) are methods on `apActor`'s active `BaseProcess` during gameplay (`pPlayer != nullptr`, `apActor->GetCurrentAIProcess() != nullptr`, `FP-004`). Line 1351 passing null `(intptr_t)pTarget` in `case PTT_TYPE` is a vanilla logic bug returning null `pTempTarget` cleanly without crashing.
- **Why the `PKDT` `cPackType` OOB read survives:** `TESPackage::Load` writes raw `PData.cPackType` with no clamping; `PackageList::GetBestPackage` (`PackageList.cpp:207`) indexes `PackageTypeNames[pPack->GetPackType()]` **before** `CalculateProcedureType()` even runs (`:212`)! On x64, `PackageTypeNames[127]` reads 8 bytes at `+1016` bytes past `PackageTypeNames[0]` (into unrelated `.data` scalars/flags) and passes that non-canonical/unmapped address to `sprintf("%s")`, faulting immediately.

### Block 5: Minimal Stage-4 Runtime Repro Sketch
- **Setup (minimal `.esp`):** Create a `PACK` record with an 8-byte `PKDT` subrecord setting `cPackType = 0x7F` (`127`, or `0xFF` = `-1`) and assign it to an NPC in `TestingHall`.
- **Steps:** Launch `Oblivion64.exe` with the `.esp`, `coc TestingHall`, open console, click/select the NPC (`prid <npcID>`), and run `evp` (`EvaluatePackage`) — or enable `sdt 1` + `tdt` while targeting the NPC.
- **Oracle:** Immediate `0xC0000005` read AV in `sprintf` (`PackageList.cpp:208` or `Actor::GetCurrentPackageType` at `Actor.cpp:10831`) dereferencing the OOB `PackageTypeNames[127]` pointer.