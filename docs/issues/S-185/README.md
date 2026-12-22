# S-185: ProcessLists::UpdateHighList Freed-Cursor UAF on Re-Entrant MobList.RemoveHead() (Plus Flag-21 Infinite Loop)

| Field | Value |
|---|---|
| **ID** | `S-185` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`ProcessLists::UpdateHighList` (`src/Oblivion/AI/ProcessLists.cpp:3832-3959`) iterates `HighReferenceProcessList` using member node pointers `pmoblist` and `pprevmoblist` across re-entrant `pActor->Process(afDelta)`, `EvaluateDetection()`, and follower `pact->Process(time)` dispatches. Because `ReferenceProcessList::MobList` is an inline `BSSimpleList<MobileObject*>` head node, removing the 1st item (`pprev == 0`) executes `MobList.RemoveHead()` (`BSSimpleList.inl:117-126`), which copies `Node2` (`MobList.m_pkNext`) into `MobList` and runs `delete Node2`. `RemoveReference` only checks `apActor == pmoblist->GetItem()` (and `ItemsInList() == 2` for `pprevmoblist`), leaving `pmoblist` (or `pprevmoblist` for `>= 3` items) pointing to freed `Node2` when head `A` is removed during `B`'s or `C`'s tick. In addition, `UpdateHighList:3844-3845` executes `continue` on `!pActor` or `IsStillLoading()` (`0x200000`) without advancing `pmoblist`, hanging the main thread if ever hit.

## Chronological Witness (`T0..Tk`)
1. **T0 (`ProcessLists.cpp:3835`):** `HighReferenceProcessList` holds `[&MobList(A) -> Node2(B) -> Node3(C)]`; `pmoblist = &MobList`.
2. **T1 (`ProcessLists.cpp:3952-3956`):** Iteration 1 finishes `A`, setting `pprevmoblist = &MobList` and `pmoblist = Node2 (B)`.
3. **T2 (`ProcessLists.cpp:3854,3924`):** Iteration 2 ticks `B` (`pmoblist == Node2`), and `B`'s re-entrant `Process()` (or follower `Process()`) removes head `A` from `HIGH`.
4. **T3 (`ReferenceProcessList.cpp:331-334, 358`):** `A != pmoblist->GetItem()` (`B`), so `pmoblist` remains `Node2` while `MobList.RemoveHead()` shifts `B` into `&MobList` and `delete`s `Node2`.
5. **T4 (`ProcessLists.cpp:3956`):** `pmoblist = pmoblist->m_pkNext` reads freed `Node2` (`0xC0000005` UAF under `--guard-heap 1`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Fixture:** `Oblivion64.exe --guard-heap 1` + minimal `.esp` (`TestHighUAFCell` with `HighA` at list head and `HighB` carrying a `ScriptEffect` calling `HighA.Disable` when `TriggerHighUAF == 1`).
- **Steps:** `coc TestHighUAFCell`, ensure `HighA` precedes `HighB` at `HighReferenceProcessList` head, run `set TriggerHighUAF to 1`, and unpause 1 frame.
- **Pass/Fail Oracle:** Confirm deterministic `0xC0000005` AV at `ProcessLists.cpp:3956`; falsified if `pmoblist` is adjusted to `&MobList` before `:3956`.

## Proposed Fix & Ripple Surface
- In `ReferenceProcessList::RemoveReference` (when `this == pHigh` and `apActor == MobList.GetItem()` with `MobList.GetNext() != nullptr`): if `pmoblist == MobList.GetNext()`, redirect `pmoblist = &MobList` (since `Node2`'s item shifts into `&MobList` and has already been processed up to the current tick); if `pprevmoblist == MobList.GetNext()`, redirect `pprevmoblist = &MobList`.
- In `ProcessLists::UpdateHighList:3844-3845`: advance `pprevmoblist = pmoblist; pmoblist = pmoblist->m_pkNext;` before `continue;`.
- Audit siblings `SkipHighListFadeIn` and `UpdateLowList`/`UpdateMiddleLowList`/`UpdateMiddleHighList`.

- **Audit Unit / Packet:** `AU-1C-5-3` / `PKT-w81c5pl-06` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
