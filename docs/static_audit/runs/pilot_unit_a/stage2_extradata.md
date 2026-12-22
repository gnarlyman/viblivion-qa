# Stage-2 Report — Cluster `extradata` (`AU-1C-1b`, `origin/main` @ `81c0ecd`)

## Part 1: Disposition Summary (`stage2_decisions.json`)

```json
{
  "cluster_id": "extradata",
  "audit_unit_id": "AU-1C-1b",
  "killed_leads": [
    {
      "lead_id": "AU-1C-1b-L04",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/Oblivion/AI/Actor.cpp:6413-6415, 6429-6431 — the only two callers of ExtraDataList::AddFriendHit in the entire codebase both strictly require `apAttacker == pPlayer`; pPlayer (0x14) is the persistent player singleton and is never evicted or destroyed mid-session."
    },
    {
      "lead_id": "AU-1C-1b-L11",
      "status": "KILLED_STAGE2",
      "reason": "FP_MATCH",
      "fp_filter_id": "FP-002",
      "dormant_shunt": false,
      "kill_proof": "src/TESShared/ModelLoader.cpp:261, 322-337, 1307, 4786 — background loader calls only NiObjectNET::GetExtraData(BSXFlags::pTag) (scenegraph extras, not BaseExtraList); pQueuedFile->pRef->GetExtra() at ModelLoader.cpp:335-336 executes on the main-thread FinishedLoading/AttachModel path. No worker thread concurrently calls BaseExtraList::GetExtraData."
    },
    {
      "lead_id": "AU-1C-1b-L14",
      "status": "KILLED_STAGE2",
      "reason": "GUARD_PROVEN",
      "fp_filter_id": "FP-004",
      "dormant_shunt": true,
      "kill_proof": "src/TESShared/ExtraDataObjects.h:610 defines `REFR_LOCK() : cBaseLevel(0), pKey(0), cFlags(0) {}`, so `new REFR_LOCK` in LoadGame unconditionally zero-initializes pKey; and SetCellMopp has only one caller (src/TESShared/TESObjectCELL.cpp:6696: `ExtraData.SetCellMopp(new CellMopp())`), which never passes nullptr."
    }
  ],
  "survived_packets": [
    "PKT-extradata-01",
    "PKT-extradata-02",
    "PKT-extradata-03",
    "PKT-extradata-04",
    "PKT-extradata-05",
    "PKT-extradata-06"
  ],
  "deferred_survivors": [
    {
      "lead_id": "AU-1C-1b-L06",
      "rule_id": "PB-001",
      "pr_relation": "NONE",
      "summary": "TESObjectREFR::~TESObjectREFR (TESObjectREFR.cpp:3208, 3240-3241) and Actor::~Actor (Actor.cpp:11043, 11069) skip ReferDestructorNullOut when GetTemporary() is true or !GetTargeted(), leaving ExtraPackage::pTarg / ExtraFollower dangling if a temporary or untargeted ref is destroyed."
    },
    {
      "lead_id": "AU-1C-1b-L07",
      "rule_id": "PB-001",
      "pr_relation": "NONE",
      "summary": "ProcessLists::NullOutActorsPackage (ProcessLists.cpp:800-855) never scrubs ExtraRunOncePacks::pPackageList; LowProcess.cpp:3658-3661 calls SetRunOnceExtraPackage(pCurrentPackage, ...) immediately before EndInterruptPackage() deletes a created package, risking UAF in SaveGame (ExtraDataList.cpp:937)."
    },
    {
      "lead_id": "AU-1C-1b-L09",
      "rule_id": "PB-001",
      "pr_relation": "NONE",
      "summary": "Raw TESObjectREFR* extras (ExtraAction::pActionRef set via TESTrapListener.cpp:610, ExtraMerchantContainer, ExtraTravelHorse, ExtraRandomTeleportMarker, ExtraXTarget) lack teardown scrubs in ~TESObjectREFR/ReferDestructorNullOut, and SetReferencePointer(nullptr) (ExtraDataList.cpp:3144-3154) inserts a null pRef dereferenced in SaveGame (line 913)."
    },
    {
      "lead_id": "AU-1C-1b-L12",
      "rule_id": "PB-012",
      "pr_relation": "NONE",
      "summary": "ClearScriptLocals is FP-004 (all 4 callers in BoundItemEffect.cpp:87, 98, 442, 488 immediately delete the ItemChange), and SetPersistentCell is guarded by flag 0x400 (TESObjectCELL.cpp:4824, 5129), but ExtraDataList::Revert (line 4017) unconditionally dereferences teleport->pTeleportData->GetLinkedDoor()->GetFormID() (null if target door's .esp is dropped)."
    },
    {
      "lead_id": "AU-1C-1b-L15",
      "rule_id": "PB-NOVEL",
      "pr_relation": "NONE",
      "summary": "ExtraDataList::SetOriginalReferenceExtra (ExtraDataList.cpp:4810-4816) lacks an `else`, appending duplicate ExtraOriginalReference nodes on repeat calls (e.g. InventoryChanges.cpp:2477), and BaseExtraList::RemoveExtra(BSExtraData*, bool) (lines 1202-1221) unlinks via GetPrevExtraData(type) instead of locating apExtra."
    }
  ]
}
```

## Part 2: Surviving Packet Index (`PKT-extradata-01..06`)

*(Full verbatim packets recorded from Stage-2 Neon subagent `2584ef65-e56a-4a86-be0b-fb983c0e337a`.)*

- `PKT-extradata-01`: `ExtraDataList::InitLoadGame` (`EXTRA_POISON` missing `else` -> unswizzled 32-bit FormID in `pPoison`), `PB-003`, `pr_relation: NONE`.
- `PKT-extradata-02`: `ExtraDataList::AddExtraCopy` (`EXTRA_SCRIPT` raw `ScriptLocals*` aliasing; `InventoryChanges.cpp:6019` + `OBSE/InventoryReference.cpp:214-215`), `PB-001`, `pr_relation: NONE`.
- `PKT-extradata-03`: `ExtraDataList::GetSaveSize` + `TESObjectREFR::GetSaveSize` `UInt16` wraparound -> `TESSaveLoadGame::SaveGame:1027` `CreateBuffer(isize)` heap overflow, `PB-004`, `pr_relation: NONE`.
- `PKT-extradata-04`: `HighProcess::RemoveHeadTrackTarget` never clears `EXTRA_HEAD_TRACK_TARGET` on ANY actor, `PB-001`, `pr_relation: OVERLAPS_OPEN_PR(#144)_STILL_PRESENT`.
- `PKT-extradata-05`: `ExtraOblivionEntry::pOblivionEntryGate` unchecked deref in `SaveGame:1030` + missing teardown scrub, `PB-001`/`PB-003`, `pr_relation: NONE`.
- `PKT-extradata-06`: `SetHeadTrackTargetExtra(0)` allocates spurious `ExtraHeadingTarget(nullptr)` on every reverted actor, `PB-003`, `pr_relation: COVERED_BY_OPEN_PR(#144)`.
