# S-94: Unregistered `ExtraEnableStateParent` Back-Link in `ExtraDataList::AddExtraCopy` / `TESObjectREFR::Copy` Causes UAF via OBSE `CloneForm`

| Field | Value |
|---|---|
| **ID** | `S-94` |
| **Domain** | Game Issue (`viblivion`) / `Console / Script Dispatch` |
| **Rule / Axes** | `PB-001` (`RAW_PTR_LIFETIME`, `OBSE_RUNTIME`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TESObjectREFR::~TESObjectREFR()` (`src/TESShared/TESObjectREFR.cpp:3219-3225`) relies on bidirectional registration in `ExtraEnableStateChildren` to null `pchildref->SetEnableStateParent(0)` when an enable-state parent dies. However, `ExtraDataList::AddExtraCopy` (`src/TESShared/ExtraDataList.cpp:1409-1412`) copies `EXTRA_ENABLESTATEPARENT` via `SetEnableStateParent(pParent)` (`5478-5496`) without registering the owning reference in `pParent->m_Extra`'s `ExtraEnableStateChildren` list (which is only populated at startup in `ExtraDataList::InitItem:2299-2301`).

At runtime, OBSE `Cmd_CloneForm_Execute` (`src/OBSE/Commands_Inventory.cpp:3144-3159`) omits `TryGetREFRParent(form)` and passes any `TESObjectREFR*` resolved from a `ref` variable (`src/OBSE/GameAPI.cpp:457-497`) into `CloneForm` -> `TESObjectREFR::Copy` (`5139`). When `pParent` is later evicted/destroyed before the clone (e.g., `pcb` freeing a non-persistent parent ref while the clone persists in `CreatedBaseObjects`), the clone retains a dangling `pParent` pointer and faults with `0xC0000005` in `TESObjectREFR::~TESObjectREFR` (`3216-3218`).

## Chronological Witness (`T0..Tk`)
- **T0 (`ExtraDataList.cpp:2299-2301`):** Disabled/unloaded child ref `R` initializes `ExtraEnableStateParent::pParent = P` (non-persistent cell ref `P`).
- **T1 (`Commands_Inventory.cpp:3149-3153`, `GameAPI.cpp:457-497`):** OBSE script executes `CloneForm r` on `ref` variable `r = R`; `Cmd_CloneForm_Execute` passes `TESObjectREFR* R` to `CloneForm`.
- **T2 (`Commands_Inventory.cpp:384-389`, `TESObjectREFR.cpp:5139`, `ExtraDataList.cpp:1409-1412`):** `C = new TESObjectREFR()` copies `R->m_Extra`, storing raw `pParent = P` without calling `P->m_Extra.AddEnableStateChild(C)`, and is stored in `CreatedBaseObjects`.
- **T3 (`TESObjectREFR.cpp:3219-3225`):** Leaving the cell and running `pcb` frees `P`; `P::~TESObjectREFR` scrubs `R` but misses `C`.
- **T4 (`TESObjectREFR.cpp:3216-3218`):** On `LoadGame`/`Revert`/`qqq` (or OBSE `GetParentRef`), `C::~TESObjectREFR` dereferences freed `P` (`pparent->m_Extra.RemoveEnableStateChild(C)`) -> `0xC0000005`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags & Fixture:** `Oblivion64.exe --guard-heap 1` + minimal `.esp` containing `<FixtureCell>` with non-persistent parent `P`, disabled child `R` (`XESP -> P`), and an OBSE script running `let c := CloneForm r`.
- **Steps:** `coc <FixtureCell>` -> wait 1 frame for clone creation -> `coc TestingHall` -> `pcb` -> `qqq` (or `GetParentRef`).
- **Oracle:** Confirm `0xC0000005` AV reading freed `P` in `~TESObjectREFR` / `RemoveEnableStateChild`; falsified if `pParent` is scrubbed or `CloneForm` refuses `TESObjectREFR*`.

## Proposed Fix & Ripple Surface
1. In `Cmd_CloneForm_Execute` (`OBSE/Commands_Inventory.cpp:3150`), resolve `form = TryGetREFRParent(form)` (matching `Cmd_IsClonedForm_Execute:3133` and `Cmd_CompareNames_Execute:3168`) so world `TESObjectREFR` instances are never cloned into `CreatedBaseObjects`.
2. In `TESObjectREFR::Copy` (`TESObjectREFR.cpp:5139`, plus `PostDuplicateProcess:5024-5040`), register `pParent->m_Extra.AddEnableStateChild(this)` whenever `GetEnableStateParent()` is non-null after `CopyList` (and audit sibling raw-pointer copies in `ExtraDataList::AddExtraCopy:1413-1425`).

- **Audit Unit / Packet:** `AU-1B-2` / `PKT-au1b2-01` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
- **Cross-Reference:** Companion OBSE `CloneForm` defect to `[`S-97`](../S-97/README.md)` (`Cmd_CloneForm_Execute` missing `TryGetREFRParent`).
