# S-97: OBSE `CloneForm` Missing `TryGetREFRParent` + Unchecked Null `Load3D()` / `Get3D()` Dereferences in `TESObjectREFR::Copy`

| Field | Value |
|---|---|
| **ID** | `S-97` |
| **Domain** | Game Issue (`viblivion`) / `Console / Script Dispatch` |
| **Rule / Axes** | `PB-011` (`OBSE_RUNTIME`, `RAW_PTR_LIFETIME`) |
| **Severity** | `MEDIUM` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
Unlike sibling handlers `Cmd_IsClonedForm_Execute` (`src/OBSE/Commands_Inventory.cpp:3133`) and `Cmd_CompareNames_Execute` (`3168`), `Cmd_CloneForm_Execute` (`3144-3159`) omits `TryGetREFRParent(form)`. Because `ExtractArgsEx` (`src/OBSE/GameAPI.cpp:457-497`) resolves any `ref` variable holding a placed `TESObjectREFR*` without type filtering, `CloneForm` (`380-391`) allocates a raw `TESObjectREFR` (`CreateFormOfType(0x31)`), invokes `TESObjectREFR::Copy` (`src/TESShared/TESObjectREFR.cpp:5094-5168`), and inserts the `TESObjectREFR` into `pSaveLoadGame->AddCreatedBaseObject(clone)`.

Inside `TESObjectREFR::Copy`, when `pCopy->Get3D() != nullptr` (`5141`): (1) for any non-temporary `TREE_ID` ref whose cell is unloaded/absent (`5143-5147`) or whenever `TES::AttachModel` returns early (`!CanAttach3D` / null `Load3D` at `src/TESShared/TES.cpp:3803-3815`), `Get3D()` remains `nullptr` (acknowledged by `if (Get3D())` at `5157`), yet lines `5164-5166` unconditionally call `Get3D()->Update(0.0f, true)` -> `0xC0000005`; (2) line `5150` unconditionally dereferences `pNode = (NiNode*)Load3D()`; and (3) lines `5108` (`GetObjectReference()`) and `5134` (`pTel->GetLinkedDoor()`) omit null checks.

## Chronological Witness (`T0..Tk`)
- **T0 (`TESObjectREFR.cpp:5141`):** Visit `Weye` so a placed vanilla `TREE_ID` ref `R` loads 3D (`R->Get3D() != nullptr`), then `coc TestingHall` (without `pcb`).
- **T1 (`Commands_Inventory.cpp:3149-3153`):** OBSE script executes `CloneForm r` (`r = R`); `Cmd_CloneForm_Execute` passes `TESObjectREFR* R` to `CloneForm`.
- **T2 (`TESObjectREFR.cpp:5143-5156`):** `TESObjectREFR::Copy` skips all three 3D-creation branches on the new clone, leaving `clone->Get3D() == nullptr`.
- **T3 (`TESObjectREFR.cpp:5163-5164`):** `Get3D()->Update(0.0f, true)` dereferences `nullptr` -> `0xC0000005`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags & Fixture:** `Oblivion64.exe --guard-heap 1` + minimal `.esp` containing an OBSE quest script calling `let c := CloneForm treeRef` on a vanilla `Weye` tree reference.
- **Steps:** `coc Weye` -> `coc TestingHall` -> `startquest <CloneTreeQuest>`.
- **Oracle:** Confirm `0xC0000005` null dereference in `TESObjectREFR::Copy`; falsified if `CloneForm` unwraps `treeRef` to its base `TESObjectTREE` without crashing.

## Proposed Fix & Ripple Surface
1. Call `form = TryGetREFRParent(form)` in `Cmd_CloneForm_Execute` (`OBSE/Commands_Inventory.cpp:3150`) and reject `TESObjectREFR`/`Actor` form types in `CloneForm` (`383`) before `AddCreatedBaseObject`.
2. Guard `GetObjectReference()` (`5108`), `pLinked` (`5134`), `pNode` (`5150`), and `Get3D()` (`5163-5166`) against `nullptr` in `TESObjectREFR::Copy`.

- **Audit Unit / Packet:** `AU-1B-2` / `PKT-au1b2-04` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
- **Cross-Reference:** Companion OBSE `CloneForm` defect to `[`S-94`](../S-94/README.md)` (unregistered `ExtraEnableStateParent` back-link UAF).
