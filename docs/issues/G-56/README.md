# G-56: Write After Free on a `DistantLODLoaderTask` Reference Count During the Jail Teleport (`s_crime_bounty_jail_stolen_confiscation`, `--guard-heap 2`)

| Field | Value |
|---|---|
| **ID** | `G-56` |
| **Domain** | Game Issue (candidate) / task reference counting |
| **Category / Title** | Write After Free on a `DistantLODLoaderTask` Reference Count During the Jail Teleport (`s_crime_bounty_jail_stolen_confiscation`, `--guard-heap 2`) |
| **Status** | **OPEN — 1 of 12 guard-heap-2 runs; writer unproven** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

**Upstream check · 2026-12-20 (code)** — **Not covered by [`9147eb3`](https://github.com/new-coke/viblivion/commit/9147eb387f53bff26fcec5b45a4378b59c40f4c4).** That commit fixed only `TaskMap` (`IOManager.cpp`): `RemoveAt` no longer releases `Data` on x64, and the deleted-list link moved out of `Data` into a new `pDeletedNext`. The distant LOD tasks live in `LODMap`, whose `RemoveAt`/`ScanForDeletedNodes` forward to `RefMap`. On `origin/main` (`66e2ce4`) `RefMap` still has both patterns: `RemoveAt` releases `Current->Data` itself (`DistantLODLoader.cpp:1262`), and `DeleteNode`/`ScanForDeletedNodes` store the deleted-list link in `Data` (`ModelLoader.cpp:6815-6861`). G-56's damage, one extra decrement on a task freed normally, matches the double release that `9147eb3` describes for `TaskMap`. Next: port the `9147eb3` pattern to `RefMap` (it also serves `QueuedReference`), then rerun `s_crime_bounty_jail_stolen_confiscation` with `--guard-heap 2` about 36 times on base and fix. At the original 1-in-12 rate, 0 in 36 gives p ≈ 0.04. Since `9147eb3`, only 2 guard-heap-2 jail runs exist (builds 164 and 322, both clean), which says nothing. No open upstream PR touches `RefMap` (checked #105, #115, #126, #131, #133, #142-#144).

**Upstream review · 2026-12-20** — [`9147eb3`](https://github.com/new-coke/viblivion/commit/9147eb387f53bff26fcec5b45a4378b59c40f4c4) changed x64 task deletion. The upstream fix prevents two threads from releasing the same task during `TaskMap` removal. The original dump lacks the freeing stack, so it cannot distinguish that race from an extra release during cancellation.

`V#3195` (build 53) `GuardHeap.log`: `Write after free: block … size 72, first bad byte at offset 8; allocated from (rva): 104b8b b4ef7 b809f bb85a b5cd5 3a428e`; dump `Oblivion64.exe.4512.dmp`. Worker w40 (cdb, build-53 PDB): allocated in `DistantLODLoader::QueueCellLoad` (`DistantLODLoader.cpp:958-995`) ← `GridDistantArray::UpdateDistant3DForWorld` (`GridDistant.cpp:508`) ← `TES::LeaveInterior` ← `PositionPlayer`; of its two 0x48-byte allocations only `DistantLODLoaderTask` has a counter at +8 (`iRefCount`), and the damage is exactly one decrement on poison (`dddddddd'dddddddc`). Its quarantine neighbours with the same allocation stack were all freed by `IOManager::UpdateQueue+0xf3` (the `NiPointer` release, `IOManager.cpp:988-1000`) during `PlayerCharacter::PayFine` → `LeaveInterior` → `LoadQueuedPriority`, so the task was most likely deleted normally and released once more afterwards. The block's own freeing stack is lost because `CanaryHeap::Free` overwrites `aapFreedBy[uiQNext]` before reporting (`MemoryHeap.cpp:827-834`). Hypotheses (unproven): workers take a reference after reading a raw `Data` pointer from the lock-free `TaskMap`/`LODMap` (`IOManager.cpp:500`, `DistantLODLoader.cpp:666/694`) racing the main thread's last release, or an extra release in the cancel path (`DistantLODLoaderTask::Cancel`, `RemoveCell`). Not 64-bit (layouts check out); Retail comparison not done (`UpdateQueue`, `LODMap::GetNext`/`GetAt` `0x00642BF0`/`0x0043E3E0`, `Cancel` `0x004BCCB0`). Not G-53/G-47/G-55. Nothing upstream (`3af1a55`, PR #57 already in build 53). Next: canary-heap diagnostics that keep the outgoing block's freeing stack and assert on a non-positive `DecRefCount` (a `.. iblivion` change, needs a user decision).

## Repro attempt · 2026-12-20

- **Current `main`:** build 337 `g56-main-515fed2` (`origin/main` `515fed2`). 36 runs of `s_crime_bounty_jail_stolen_confiscation` with `--shim --weather-sync --guard-heap 2`, V#13403-13446: **0 write-after-free**, no crash.
- **Control:** build 53 (`ffb9129`, the original repro), 48 runs, V#13448-13466 and 36 runs in V#13469-13548: **1 write-after-free in 48**, V#13547.
  - Its allocation stack (`104b8b b4ef7 b809f bb85a b5cd5 3a428e`, size 72, bad byte at offset 8) is the same as V#3195.
  - The dump `Oblivion64.exe.7624.dmp` stops at `CanaryHeap::Report`.
- The trigger rate is about 1 in 25 to 1 in 50 (2 in 60 across both control sets), not the 1 in 12 assumed before. So 0 of 36 on `main` proves nothing (p about 0.3-0.5).
- The harness has changed since V#3195: headless mode, the Retail clock and the shim main-thread clock. These may shift the race timing.
- 10 of the 48 control runs also crashed at quit, in `TESForm::GetFile+0x10` (rva `0x7b880`, TESForm.cpp:1271). Build 53 predates the G-146 fixes (#127 `0c4bc86` and `a10d3f6`), so these are most likely G-146.
- **Verdict: unverified.** Settling it needs a few hundred guard-heap runs, or a deterministic trigger: for example, a test build that widens the `RefMap::RemoveAt` and `DeleteNode` window, or more LOD streaming per run.

## Carbon High verification & fork PR #42 update · 2026-12-21

- **Root-cause correction:** Threading analysis by Gemini Carbon (High) confirmed **`DistantLODLoader::QueuedCellMap` (`LODMap`) is 100% single-threaded (main thread only)** (`DistantLODLoaderTask::Finish()` only calls `AddToPostProcessQueue()`). `9147eb3` (`TaskMap`, 2026-12-09) is **not** an ancestor of build 53 (`ffb9129`, 2026-12-08) and **is** an ancestor of `origin/main` (`81c0ecd`). Build 53's G-56 hits (`V#3195`, `V#13547`) were therefore **`TaskMap` pre-`9147eb3`**, not `RefMap`.
- **No-op build 345 catch:** `c2f1bfd` (build 345) guarded all 7 hunks with `#ifdef TES4_PTR64`, which had already been removed by `a16a167` (2026-12-12); build 345 compiled the dead `#else` branch.
- **Additional runs on `main` (`515fed2`, build 337, `--guard-heap 2`):**
  - `s_crime_bounty_jail_stolen_confiscation`: 0/5 this session (V#13771, 13772, 13773, 13775, 13776) — **0/41 total**.
  - `s_bravil_bark_after_travel`: 0/3 (V#13783–13785).
  - Local-only `Sleep(2)` + CAS-loss logger builds (`#353`/`9330244`, `#354`/`0e26ecb`): **0 `CAS_LOSE` entries** in both scenarios, confirming `LODMap::RemoveAt` is uncontended.
- **Fork PR [#42](https://github.com/gnarlyman/viblivion/pull/42) (`aaf465c`):** Updated to `#ifdef VIBLIVION` / `#ifndef VIBLIVION`, fixed source comment & PR description to name the genuinely multi-threaded `RefMap` instances (`ModelLoader::pQueuedReferencesMap`, `ModelLoader::pQueuedHelmetMap`, `LipSyncBackgroundManager::LipMap`). Local `lint.py` (`0` problems), GitHub Actions `lint` pass (`50881518086`), build 351 (`g56-refmap-cee9daf`) smoke tests clean (V#13774, V#13777).
- **Follow-up issues filed:** [`G-164`](../G-164/README.md) (`ModelMap` `pDeleteHead` / `RemoveAt`) and [`G-165`](../G-165/README.md) (non-atomic `NiPointer` copy in `RefMap`/`TaskMap` readers racing `DeleteNode`).
