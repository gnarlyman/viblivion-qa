# S-186: ProcessLists::UpdateLowList / UpdateMiddleLowList / UpdateMiddleHighList Pre-Fetched Node UAF Across Process() and RunScript()

| Field | Value |
|---|---|
| **ID** | `S-186` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `OVERLAPS_OPEN_PR(gnarlyman/viblivion#16)_STILL_PRESENT` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`ProcessLists::UpdateLowList` (`src/Oblivion/AI/ProcessLists.cpp:275-353`), `UpdateMiddleLowList` (`:367-456`), and `UpdateMiddleHighList` (`:471-550`) pre-fetch `pNode = pNode->m_pkNext` (`plowListOfMobileObjects` in `UpdateMiddleLowList`) before calling `pActor->Process(afDelta)` and `pActor->RunScript()`. Their `if (bContinue)` guard only checks the list head on iteration 1 and permanently latches `bContinue = false` as soon as iteration 1 leaves the first two nodes unchanged (`:351, :454, :548`). Any iteration `>= 2` whose `Process()` or `RunScript()` promotes, demotes, or disables the next actor (`pNode->m_item`, e.g. via `MoveTo player` or `Disable`) frees `pNode` inside `ReferenceProcessList::RemoveReference` and faults at `if (pNode->IsEmpty())` on the next pass.

## Chronological Witness (`T0..Tk`)
1. **T0 (`ProcessLists.cpp:277`):** `LowReferenceProcessList` holds `[Head(A) -> Node2(B) -> Node3(C)]`.
2. **T1 (`ProcessLists.cpp:351`):** Iteration 1 processes `A` with no list mutation, latching `bContinue = false`.
3. **T2 (`ProcessLists.cpp:282-283`):** Iteration 2 sets `pActor = B` and pre-fetches `pNode = Node3 (C)`.
4. **T3 (`ProcessLists.cpp:333` & `ReferenceProcessList.cpp:353`):** `B->RunScript()` runs `C.MoveTo player` (or `C.Disable`), freeing `Node3` via `pprev->Remove(C)` while `B` remains in `LOW`.
5. **T4 (`ProcessLists.cpp:280`):** Loop repeats with freed `pNode == Node3` and faults on `pNode->IsEmpty()` (`0xC0000005` under `--guard-heap 1`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Fixture:** `Oblivion64.exe --guard-heap 1` + minimal `.esp` placing `LowA`, `LowB`, `LowC` in unloaded `TestLowCell` (`LowB` script runs `LowC.MoveTo player` when `TriggerLowUAF == 1`).
- **Steps:** `coc TestingHall`, advance `set GameHour to GameHour + 2` (1 frame), then `set TriggerLowUAF to 1` + `set GameHour to GameHour + 2` (1 frame).
- **Pass/Fail Oracle:** Deterministic `0xC0000005` AV at `ProcessLists.cpp:280` (`UpdateLowList`); falsified if `Node3` removal is handled without dereferencing freed `Node3`.

## Proposed Fix & Ripple Surface
- Track an explicit list-mutation generation counter or active lower-list cursor on `ReferenceProcessList` (analogous to safe cursor rebasing) across `UpdateLowList`, `UpdateMiddleLowList`, and `UpdateMiddleHighList`, or snapshot actor handles / rebase `pNode` whenever `RemoveReference` deletes the pre-fetched node.
- Coordinate with `UpdateHighList` (`PKT-w81c5pl-06`) and `TESObjectCELL::RunScripts` (`S-102`).

- **Audit Unit / Packet:** `AU-1C-5-3` / `PKT-w81c5pl-07` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
