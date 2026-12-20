# G-33 (`P1`): Intermittent Heap Corruption (`0xC0000374`) at Startup, Before World Load

| Field | Value |
|---|---|
| **ID** | `G-33` |
| **Domain** | Game Issue |
| **Category / Title** | Startup / Heap Corruption (`0xC0000374`) Before World Load — Intermittent |
| **Status** | **OPEN — RARE; REPRODUCED ON `main` WITH A DUMP (`V#2728`, build `34` `a477d9f`): double free in `ModelLoader` during the start-save `LoadGame`** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

**Upstream check · 2026-12-20 (DB rates)** — **Likely fixed on `main` by [`9147eb3`](https://github.com/new-coke/viblivion/commit/9147eb387f53bff26fcec5b45a4378b59c40f4c4) (merged 2026-12-09); not proven by a stack.** The G-33 signature is `0xC0000374` with `Harness.log` ending at `main menu up` (the start-save load, before the world). Across viblivion scenario runs from build 16 on:

| Builds | Runs | G-33 signature |
|---|---|---|
| without `9147eb3` (16 … 95) | 4,843 | 14 (V#2052, 2277, 2728, 3776, 3956, 4633, 4833, 4943, 5142, 5146, 5273, 6107, 6296; the last is build 95, 2026-12-09) |
| with `9147eb3` (96 onward) | 5,097 | 0 |

At the earlier rate, 0 in 5,097 has p ≈ e^-14.7 ≈ 4×10⁻⁷. Every later `0xC0000374` reached the world and died in play or at quit (other issues). The cutover is exactly at the commit: build 95 lacks it, build 96 has it. Mechanism fits: in the task map, `RemoveAt` and another thread's `DeleteNode` each dropped a reference, so a task could be freed while a parent's child array still held it. Destroying that array during `QueuedFile::SetParent` would then free it a second time, which is the dumped stack. Caveat: harness changes landed around the same days. A dump from the new builds would settle it; none exists because the crash stopped. Query: `scratchpad/crash_vs_fixes.py` and the per-run `Harness.log` classification (session 2026-12-20).

**Upstream review · 2026-12-20** — [`9147eb3`](https://github.com/new-coke/viblivion/commit/9147eb387f53bff26fcec5b45a4378b59c40f4c4) changed x64 task deletion. The dump points to child-array growth in `QueuedFile::SetParent`. The upstream change protects task removal for a tree billboard in the post-process queue. A shared cause is unverified.

`s_save_load_menus` `V#2052` (build `16`, `main-f3128e1`) exited `0xC0000374` (`STATUS_HEAP_CORRUPTION`) `4.03s` after launch: `main menu up`, 4 presents, frame-4 render-thread shader compile, then death before the world loaded and before any scripted console command. It is not `G-01` (that crash is at teardown after the console commands). Rate: `1/14` runs of this scenario on build `16`, and the only pre-world `0xC0000374` in `1,148` viblivion runs since `V#1000`. Same phase as `G-21` (pre-world `0xC0000005` x3: `V#1011`, `V#1104`, `V#1300`), whose fix (PR #56, refcount resurrection and shader-worker races) merged at `2026-12-07T13:37Z`, after build `16`. Also one unexplained mid-run `0xC0000409` (`V#1853`, `s_wave4_prison_crime_stats_menus`, build `16`). No crash dump: WER `LocalDumps` is not configured on the host. **Rerun 2026-12-07:** reproduced on build `16` (`V#2277`, `0xC0000374` at `5.05s`, same signature: 3 presents, frame-4 shader compile, no world); build `16` total `2/29` pre-world heap corruptions (`V#2052`, `V#2277`; `V#690` is an unrelated `H-28`-era zero-frame exit). Upstream `main` `a477d9f` (build `34`, includes PR #9 and PR #56): `0/57` runs failed (16 in the paired stress test, 41 in the `H-43` layout tests). ~~At build `16`'s rate, 0 in 57 by chance has p ≈ `0.02`.~~ **Correction (same day):** 40 more build-`16` runs under the same conditions had no crash, so build `16`'s rate is `2/69` (~3%), and 0 in 57 on `main` happens by chance with p ≈ `0.19`; a build of `f3128e1` + PR #56 (build `35`, `8a16aed`) also had `0/40`. None of this shows a fix. To decide it, the crash needs a dump or a much higher rate. **2026-12-07:** with the user's approval, WER `LocalDumps` is enabled for `Oblivion64.exe` only (`HKLM\...\LocalDumps\Oblivion64.exe`, full dumps, at most 10, `E:\ViblivionQA\dumps`; checked with a probe crash). 120 more build-`16` runs (8 at a time) did not crash, so build `16` stands at `2/190`. Runs that exit with an NTSTATUS error code now record the dump path as `summary.crash_dump` ([crash_dumps.py](../../../src/vibqa/crash_dumps.py)), so the next occurrence on any build is captured. **Reproduced on `main` 2026-12-08:** `s_wave2_magic_vampire_shrine` `V#2728` (build `34`, `a477d9f`, one of 12 runs at once) exited `0xC0000374` at frame `0` with the same log signature (`main menu up`, present #3, frame-4 shader compile). The dump (`E:\ViblivionQA\dumps\Oblivion64.exe.16744.dmp`, symbolized with build `34`'s PDB) gives `HEAP_CORRUPTION_ACTIONABLE_BlockNotBusy_DOUBLE_FREE` on the **main thread**: `FpsUnlock::HarnessTick` -> `TESSaveLoadGame::LoadGame` -> `InitForms` -> `TES::QueueReferencesForAttachedCells` -> `TESObjectCELL::QueueReferences` -> `ModelLoader::QueueReference` -> `QueuedReference::QueueMe` -> `QueuedPlayer::QueueModels` -> `PlayerCharacter::QueuePlayerAnims` -> `ModelLoader::QueueKFList` -> `QueueKF` -> `QueuedFile::SetParent` -> `NiTArray<NiPointer<QueuedFile>>::SetSize` -> array destructor -> `IOTask` deleting destructor -> `free`. So the pre-world phase is the harness's load of the start save, not the render thread. `BSTask` refcounts use `Interlocked*`, so the likely cause is a race on a `QueuedFile`'s child array or refcount between the main thread and an IO worker, not a non-atomic counter; not proven. Rates: build `34` `1/92`, build `37` (`main` `0039f01` + open PRs) `0/72`. Open PR #57 changes worker teardown at shutdown, not this load path.

## Evidence & References

[V#2052 shim.log](<artifacts_root>/artifacts/vib_run_2052/shim.log), [V#2052 RHI.log](<artifacts_root>/artifacts/vib_run_2052/RHI.log), [V#1853](<artifacts_root>/artifacts/vib_run_1853)

## Detailed Notes (Section B2b — Open Newly Triaged High-Resolution & Scaling Issues (`G-28`..`G-31`))

### G-33 (`P1`): Intermittent Heap Corruption (`0xC0000374`) at Startup, Before World Load
- **Domain & Classification:** **Game Issue** (`viblivion`) — *Save Load / IO (`ModelLoader` queued-file double free)*, from the first crash dump (`V#2728`, see below). The earlier guess (Vulkan render thread) was wrong.
- **Status:** **OPEN — INVESTIGATING.**
- **Observed:** `s_save_load_menus` `V#2052` (build `16`, `main-f3128e1`, `--shim --weather-sync`, sweep width 8) exited `0xC0000374` after `4.03s`.
  - `Harness.log` ends at `100.050 main menu up`; `manifest.json` has `reached_world=false`, `shots_captured=0`.
  - `RHI.log` ends after `present #3` and `render-thread compile in frame 4: 1 pipelines, 1 shaders (7.15 ms)`.
  - `shim.log` shows the script loaded (1,446 events), but no console command had run.
- **Not `G-01`:** `G-01`'s `s_render_debug_cmds` crash (`0xC0000374` in every build-`16` run) happens at teardown after `quit`, following the shifted console commands. `V#2052` died before any command ran.
- **Frequency:** `1/14` `s_save_load_menus` runs on build `16`; the scenario's five previous runs (`V#1719..V#1979`) passed. It is the only pre-world `0xC0000374` among `1,148` viblivion runs since `V#1000`. (`V#690`, the other failed run, is the pre-`TES4_ALLOW_MULTI` exit explained in `H-28`.)
- **Related:**
  - `G-21`: 3 pre-world `0xC0000005` crashes in the same startup phase (`V#1011`, `V#1104` at the frame-4 shader compile, `V#1300`). Its fix (PR #56: shader-worker races and `RefCounted::TryAddRef` refcount resurrection, a plausible source of heap corruption) merged upstream at `2026-12-07T13:37Z`, after build `16`.
  - ~~One unexplained mid-run `0xC0000409` (`V#1853`, `s_wave4_prison_crime_stats_menus`, build `16`, after frame ~4,600).~~ Explained by **G-47** (dialogue tile use-after-free; same step reproduced with a dump in `V#2945`, build 53).
- **Crash dump (2026-12-08):** `V#2728` (`s_wave2_magic_vampire_shrine`, build `34` = `main` `a477d9f`) crashed with the same signature. Main-thread stack, symbolized with build `34`'s PDB: `LoadGame` -> `InitForms` -> `QueueReferencesForAttachedCells` -> `TESObjectCELL::QueueReferences` -> `ModelLoader::QueueReference` -> `QueuedPlayer::QueueModels` -> `PlayerCharacter::QueuePlayerAnims` -> `QueueKFList` -> `QueueKF` -> `QueuedFile::SetParent` -> `NiTArray<NiPointer<QueuedFile>>::SetSize` (`src/TESShared/ModelLoader.cpp:396`) -> `delete[]` of the old array -> `IOTask` destructor -> double free. `SetSize` copies the `NiPointer`s and then destroys the old block, so an element released twice, or an array grown by two threads at once, frees a task twice. `BSTask::IncRefCount`/`DecRefCount` are `Interlocked*`, so a plain non-atomic refcount is not the cause.
- **No repro steps yet:** the crash is intermittent (build `16` `2/190`, build `34` `1/92`) and has not reproduced on demand.
- **Next steps:**
  1. ~~Build current `origin/main`~~ (done: builds `34`, `37`). ~~Enable crash dumps~~ (done, user-approved).
  2. Find which thread also touches the player's `QueuedFile` children during `LoadGame` (IO workers completing `QueueKF` tasks), and whether `QueuedFile::AddChild` / child removal take a lock.
  3. Keep collecting dumps to see if every occurrence has this stack.

---
