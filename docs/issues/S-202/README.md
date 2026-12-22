# S-202: OBSE `ContainerIterLoop::m_elements` Raw `ExtraDataList*` Snapshot & `LoopManager` `Return`-Leak UAF

| Field | Value |
|---|---|
| **ID** | `S-202` |
| **Domain** | Game Issue (`viblivion`) / `Console / Script Dispatch` |
| **Rule / Axes** | `PB-011` (`OBSE_RUNTIME`, `ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`ContainerIterLoop::ContainerIterLoop` (`src/OBSE/Loops.cpp:150-183`) snapshots raw `ItemChange*` and `ExtraDataList*` pointers for all container stacks into `std::vector<IRefData> m_elements` up front. On each `Loop` step, `ContainerIterLoop::SetIterator` (`Loops.cpp:217`) passes `m_elements[m_iterIndex]` to `InventoryReference::SetData` (`src/OBSE/InventoryReference.cpp:200-217`), which resets `m_bRemoved = false` and calls `xList->CopyList(m_data.xData)` (`:213`) without validating that `entry` or `xData` still exists in the container's `InventoryChanges`. Any immediate container mutation inside the loop body (`RemoveItem`, `RemoveAllItems`, `Drop`, `EquipItem`) frees queued `ExtraDataList*` nodes and causes a deterministic UAF on subsequent iterations. Independently, `ScriptRunner::Run` (`src/TESShared/TESScriptRunManager.cpp:149-159`) breaks on `FLOW_RETURN` and runtime script errors without unwinding `LoopManager::m_loops` (`Loops.cpp:261-298`), leaving `ContainerIterLoop` alive past `OBSEHooks::OnFrame` -> `InventoryReference::Clean` (`InventoryReference.cpp:299-307`), which deletes `m_invRef` and arms a UAF in `~ContainerIterLoop` (`m_invRef->Release()` at `Loops.cpp:239`).

## Chronological Witness (`T0..Tk`)
- **T0 (`src/OBSE/Loops.cpp:135-184`):** `ForEach rIter <- player` snapshots two `ExtraDataList*`-backed weapon stacks `(W1, entry1, xData1)` and `(W2, entry2, xData2)` into `m_elements`.
- **T1 (`src/OBSE/Loops.cpp:215-218`):** Iteration `0` executes `player.RemoveItem <W2> 1`, freeing `entry2` and `xData2`.
- **T2 (`src/OBSE/Loops.cpp:229-234`):** `Loop` advances `m_iterIndex` to `1` and calls `m_invRef->SetData(m_elements[1])`.
- **T3 (`src/OBSE/InventoryReference.cpp:212-214`):** `xList->CopyList(m_data.xData)` reads freed `xData2`, crashing with `0xC0000005` under `--guard-heap 1`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe --guard-heap 1` with a minimal `.esp` containing an OBSE `ForEach rIter <- player` script whose body removes a second damaged-weapon stack on iteration `0`.
2. **Confirming Oracle:** `0xC0000005` AV at `InventoryReference::SetData` -> `ExtraDataList::CopyList` reading freed `xData2`.
3. **Falsifying Oracle:** `10/10` runs complete cleanly with no freed-page read.

## Proposed Fix & Ripple Surface
- Validate `IRefData` (`TESForm*` FormID + `ItemChange*` + `ExtraDataList*` presence in live `InventoryChanges`) before dereferencing in `ContainerIterLoop::SetIterator` / `InventoryReference::SetData`, skipping invalidated stacks.
- Record active `ScriptRunner` recursion depth on `LoopInfo` (alongside `ExtractArgsOverride::s_stack`) and unwind all loops pushed by the exiting `ScriptRunner::Run` frame on `FLOW_RETURN`, script error, `LoadGame`, and `NewGame`, without calling `m_invRef->Release()` if `m_invRef` is no longer live in `InventoryReference::s_refmap`.

- **Audit Unit / Packet:** `AU-1D-2-1` / `PKT-w81d21-03` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
