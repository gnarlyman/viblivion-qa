# S-24: InventoryReference sibling pointer UAF/double-free & OnFrame Clean() after DoDeferredDelete()

| Field | Value |
| --- | --- |
| **ID** | `S-24` |
| **Domain** | Game Issue (`viblivion`) / OBSE Runtime / Raw Pointer Lifetime |
| **Rule / Severity** | `PB-011` / **`HIGH`** |
| **Audit Unit / Packet** | `AU-1D-1` / `PKT-runtime_eval-03` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `NONE` |
| **Status** | **OPEN_REPRO_DEFERRED** — 3-attempt cap reached (`vib_run_13812`/`13817`/`13822`) under `--guard-heap 1`; `v3` verified `GetItemCount == 10` and `GetDisabled == 1`, needs minimal `.esp` OBSE script confirming `RemoveMeIR` or `DeleteReference == 1`. |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/OBSE/InventoryReference.cpp:169-171, 264-267, 327-345, 366-376; src/OBSE/obse.cpp:64-67`
- All 6 CreateInventoryRef callers pass bValidate = false. RemoveFromContainer and MoveToDestContainerEntry delete m_data.xData/m_data.entry without calling InvalidateByItemAndContainer (and line 338 derefs GetOrCreateChanges()->pListofChanges unchecked), leaving sibling IRs dangling. OBSEHooks::OnFrame runs DoDeferredDelete() (line 64) before InventoryReference::Clean() (line 67), freeing m_containerRef before ~InventoryReference(). (Deduplicated vs S-2 ScriptLocals aliasing.)

## Chronological Witness (`T0..Tk`)

- T0 (Path A): Two GetInvRefsForItem calls create IR1, IR2 (bValidate=false) pointing to one stack.
- T1 (InventoryReference.cpp:329-342): IR1.RemoveMeIR deletes xData/entry without invalidating IR2.
- T2: IR2.RemoveMeIR double-frees under --guard-heap 1.
- T0b (Path B): Script creates IR on temp container, calls Disable+DeleteReference same frame -> obse.cpp:64 frees container before line 67 ~InventoryReference() derefs m_containerRef.

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Minimal .esp OBSE script under --guard-heap 1: (A) two GetInvRefsForItem on one stack, r1.RemoveMeIR then r2.RemoveMeIR; or (B) IR on temp container + DeleteReference same frame -> 0xC0000005.

## Proposed Fix Direction & Ripple Surface

- **Fix:** Call InvalidateByItemAndContainer in RemoveFromContainer and MoveToDestContainerEntry, null-check changes->pListofChanges, run Clean() before DoDeferredDelete() in OnFrame(), and clear s_refmap on LoadGame/NewGame.
- `HORIZONTAL_SIBLING` `src/OBSE/Commands_InventoryRef.cpp; Loops.cpp; EventManager.cpp` — All 6 CreateInventoryRef callers pass bValidate = false.
- `SINK_CALLSITE_SIBLING` `src/OBSE/obse.cpp:LoadGame/NewGame` — Missing InventoryReference::Clean() on world reset.
