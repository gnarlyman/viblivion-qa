# S-83: `TESDataHandler::ConstructObject` and `CreateBarterContainer` Unchecked Null Pointer Dereferences

| Field | Value |
|---|---|
| **ID** | `S-83` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`) |
| **Severity** | `MEDIUM` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
Two unchecked null pointer dereferences in `src/TESShared/TESDataHandler.cpp` survive multi-hop caller analysis:
1. **`TESDataHandler::ConstructObject` (`:1323-1326`, `:1352-1357`):** When a `ROAD` (`case 0x38`) or non-interior `CELL` (`case 0x30`, `!GetInterior()`) record loads before any `WRLD` record has populated `listWorldSpaces` (e.g., in an early-loading or standalone `.esm`), `if (!pLastLoadedWorld) pLastLoadedWorld = (TESWorldSpace*)listWorldSpaces.m_item;` leaves `pLastLoadedWorld == nullptr` and immediately calls `pLastLoadedWorld->SetRoad(proad)` or `pLastLoadedWorld->AddCell(...)` (`0xC0000005`).
2. **`TESDataHandler::CreateBarterContainer` (`:2934-2935`):** `pList->GetContainerChanges()` (`src/TESShared/ExtraDataList.cpp:2419-2423`) returns `nullptr` when `EXTRA_CONTAINER_CHANGES` is absent. Unlike the guarded `pmerchant` check 5 lines below (`if (pChanges)` at `:2940`), `:2935` unconditionally calls `pActorlist->CreateCopyofList(...)` (`src/TESShared/InventoryChanges.cpp:2415-2418`), dereferencing `this == nullptr`.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/TESShared/TESDataHandler.cpp:1330-1353`):** Early-loading `.esm` compiles a non-interior `CELL` (`0x30`) or `ROAD` (`0x38`) while `listWorldSpaces` is empty.
- **T1 (`src/TESShared/TESDataHandler.cpp:1354`):** `pLastLoadedWorld->AddCell(...)` (or `:1325` `SetRoad`) dereferences `nullptr` -> `0xC0000005`.
- **T2 (`src/Oblivion/Interface/Menus/ContainerMenu.cpp:573` -> `src/TESShared/TESDataHandler.cpp:2934-2935`):** `CreateBarterContainer` on a merchant ref lacking `EXTRA_CONTAINER_CHANGES` calls `pActorlist->CreateCopyofList(...)` with `pActorlist == nullptr` -> `0xC0000005`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Enable a minimal `OrphanExtCell.esm` (older timestamp than `Oblivion.esm`, containing one non-interior `CELL` record and no `WRLD`) in `Plugins.txt` and launch `Oblivion64.exe --guard-heap 1`.
- Confirm deterministic `0xC0000005` crash at `TESDataHandler::ConstructObject` (`:1354`).

## Proposed Fix & Ripple Surface
- Guard `pLastLoadedWorld` in `ConstructObject` (`case 0x38` and `case 0x30` exterior branch): if still `nullptr` after checking `listWorldSpaces.m_item`, log `Warning(...)`, destroy `proad`/`pnewform`, and return.
- Guard `if (pActorlist)` in `TESDataHandler::CreateBarterContainer` (`:2935`) matching `:2940` (`if (pChanges)`), covering `ContainerMenu.cpp:573, 885, 997`.

- **Audit Unit / Packet:** `AU-1A-2` / `PKT-au1a2-10` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
