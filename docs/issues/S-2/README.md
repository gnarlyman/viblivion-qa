# S-2: ExtraDataList::AddExtraCopy(EXTRA_SCRIPT) aliases raw owning ScriptLocals* (UAF & double-free)

| Field | Value |
| --- | --- |
| **ID** | `S-2` |
| **Domain** | Game Issue (`viblivion`) / Memory Lifetime (Vanilla defect) |
| **Rule / Severity** | `PB-001` / **`CRITICAL`** |
| **Audit Unit / Packet** | `AU-1C-1b` / `PKT-extradata-02` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `NONE` |
| **Status** | **OPEN_REPRO_DEFERRED** — `vib_run_13795`/`13807` exited `0` under `--guard-heap 1`; needs minimal `.esp` scripted item initializing non-null `ScriptLocals*` before `GetInvRefsForItem`. |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/TESShared/ExtraDataList.cpp:1302-1305; src/TESShared/ExtraDataObjects.cpp:722-726; src/OBSE/InventoryReference.cpp:213-216; src/TESShared/InventoryChanges.cpp:6014-6025`
- ExtraScript::~ExtraScript unconditionally deletes ScriptLocals* pScriptVars, but ExtraDataList::AddExtraCopy copies EXTRA_SCRIPT by raw pointer via SetScriptLocals(apCopy->pScriptVars). Equipping 1 item from a count > 1 scripted stack (InventoryChanges.cpp:6014-6025) or creating an OBSE InventoryReference (even count == 1!) creates multiple owners of the same ScriptLocals*.

## Chronological Witness (`T0..Tk`)

- T0: Scripted item ExtraDataList holds ExtraScript with non-null ScriptLocals* P (count >= 2 stack or any item accessed by OBSE InventoryReference).
- T1: CopyList -> AddExtraCopy (ExtraDataList.cpp:1302-1305) aliases raw P into pSplit (or xList and m_backupList in OBSE/InventoryReference.cpp:214-215).
- T2: Destroying/clearing one list executes delete P in ExtraScript::~ExtraScript.
- T3: Surviving list reads freed P (GetSaveSize:581 / script tick) and double-frees P on teardown -> 0xC0000005 under --guard-heap 1.

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Launch Oblivion64.exe --guard-heap 1; `player.additem <scripted_equippable_with_locals> 2`, equip 1, then unequip/remove (or invoke OBSE InventoryReference on a count==1 scripted item) -> immediate 0xC0000005.

## Proposed Fix Direction & Ripple Surface

- **Fix:** Deep-clone ScriptLocals inside ExtraDataList::AddExtraCopy (matching CopyListForReference's CloneLocals path) when apCopy->pScriptVars != nullptr.
- `SINK_CALLSITE_SIBLING` `src/Oblivion/Interface/Menus/RepairMenu.cpp:600` — Unguarded CopyList caller.
- `SINK_CALLSITE_SIBLING` `src/Oblivion/Interface/Menus/RechargeMenu.cpp:338` — Unguarded CopyList caller.
- `SINK_CALLSITE_SIBLING` `src/TESShared/TESObjectREFR.cpp:940,5139` — Unguarded CopyList/DuplicateExtraListForContainer callers.
