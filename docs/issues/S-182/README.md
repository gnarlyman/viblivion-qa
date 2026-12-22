# S-182: `ProcessLists::MoveActorsToReference` dereferences freed `BSSimpleList` node after synchronous `MovetoHigh()` shift-delete (UAF)

| Field | Value |
|---|---|
| **ID** | `S-182` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-009` (`ITERATOR_INVALIDATION`, `RAW_PTR_LIFETIME`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`ProcessLists::MoveActorsToReference` (`src/Oblivion/AI/ProcessLists.cpp:867-898`) walks `HIGH`, `MIDDLE_HIGH`, `MIDDLE_LOW`, and `LOW` `ReferenceProcessList`s, pre-fetching `plist = plist->m_pkNext` (`line 884`) before calling `pactor->MoveActorAndFollowers(apMarker)` (`line 896`). For any follower lacking loaded 3D (`MIDDLE_HIGH` in an unloaded cell, `MIDDLE_LOW`, or `LOW`), `MoveActorAndFollowers` -> `TESObjectREFR::MoveRefToNewSpace` -> `TESObjectCELL::AddReference` (`src/TESShared/TESObjectCELL.cpp:5185`) synchronously calls `MovetoHigh()`, removing the actor from its old `ReferenceProcessList`. Because `ReferenceProcessList::MobList` has an inline head node, removing the head actor invokes `BSSimpleList::RemoveHead()` (`src/TESShared/BSSimpleList.inl:117-127`), which shifts `Node2->m_item` into `&MobList` and **deletes `Node2`**—the exact pointer pre-fetched into `plist` (and removing a sub-follower occupying `plist` likewise frees `plist`). Line 880 then dereferences freed `plist->GetItem()`.

## Chronological Witness (`T0..T4`)
- **T0:** Follower `A` (no 3D) occupies `&MobList` head of `MIDDLE_HIGH`/`MIDDLE_LOW`/`LOW` with `Node2` (`Actor B`) at `MobList.m_pkNext`.
- **T1 (`src/Oblivion/AI/ProcessLists.cpp:879-884`):** Fast travel calls `MoveActorsToReference(apMarker)`; iteration 1 reads `pactor = A` and caches `plist = Node2`.
- **T2 (`src/Oblivion/AI/ProcessLists.cpp:896`, `TESObjectCELL.cpp:5185`):** `A->MoveActorAndFollowers(apMarker)` moves `A` into the loaded destination cell, synchronously calling `A->MovetoHigh()`.
- **T3 (`src/Oblivion/AI/ReferenceProcessList.cpp:359`, `BSSimpleList.inl:123`):** `MobList.RemoveHead()` shifts `B` into `&MobList` and executes `delete Node2`.
- **T4 (`src/Oblivion/AI/ProcessLists.cpp:880`):** `plist->GetItem()` reads freed `Node2` (`0xC0000005` under `--guard-heap 1`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe --guard-heap 1`, leave an active follower (e.g. Martin/Jauffre) at the head of `MIDDLE_HIGH` inside an interior containing `>= 2` `MIDDLE_HIGH` actors, step outside to Cyrodiil exterior, and run `pcb` in console so interior 3D unloads.
2. Fast travel via the world map to another Cyrodiil marker.
3. **Confirming Oracle:** `0xC0000005` page-heap AV at `ProcessLists::MoveActorsToReference` (`ProcessLists.cpp:880`).
4. **Falsifying Oracle:** Fast travel completes cleanly with zero freed-node reads.

## Proposed Fix & Ripple Surface
- Snapshot matching actors into a temporary list/array before calling `MoveActorAndFollowers`, or restart `plist = pList->GetHead()` whenever `pactor->GetCurrentProccesType() != i` or list length changes (matching `ProcessLists::MoveActorsToJailMarker` at `ProcessLists.cpp:3354-3368` and `Update3DAfterResting` at `ProcessLists.cpp:3470-3472`, and audit `MoveFollowersOnToPlayer` at `ProcessLists.cpp:718-731`).

- **Audit Unit / Packet:** `AU-1C-5-3` / `PKT-w81c5pl-01` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
