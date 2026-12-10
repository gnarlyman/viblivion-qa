# ~~G-18 (`P1`): Engine Shutdown Use-After-Free & Background Worker Thread Teardown (`TESDataHandler::ClearData` / `TES::~TES()`)~~

| Field | Value |
|---|---|
| **ID** | `G-18` |
| **Domain** | Game Issue |
| **Category / Title** | Memory / Shutdown UAF & Worker Teardown |
| **Status** | ~~**MERGED ON `main` (PR #57 (`cfcc509`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Stopped task/loader threads early in `TES::~TES()`, snapshot-cleared `TESWorldSpace::ClearCellMap()` before cell deletion outside lock, guarded `TESDataHandler`/`TESForm`/`TESFile` (`Main.cpp` decoupled); `7/7` stress + `9,294f` `--high-va --guard-heap 2` pass (`exit=0`)

## Evidence & References

[PR #57](https://github.com/new-coke/viblivion/pull/57) (`ea9ab78`) / `b28` `63/63`, [pr_shutdown_worker_teardown.png](<artifacts_root>/artifacts/solid_5_issues/g18/pr_shutdown_worker_teardown.png)

## Detailed Notes (Section B — Open Game Issues (PRs `#40..#57` Opened Upstream))

### G-18 (`P1`): Engine Shutdown Use-After-Free & Background Worker Thread Teardown (`TESDataHandler::ClearData` / `TES::~TES()`)
- **Domain & Classification:** **Game Issue** (`viblivion`) — *Memory / Engine Shutdown Use-After-Free & Worker Thread Teardown*
- **Status:** **OPEN UPSTREAM — [PR #57](https://github.com/new-coke/viblivion/pull/57) (`fix/shutdown-worker-teardown`, `ea9ab78` Verified)**
- **Root Cause (`file:line`):**
  - Under `eb4310b` / `origin/main` (`f3128e1`), `bBackgroundCellLoads=1` ([TES.cpp:3578](https://github.com/new-coke/viblivion/blob/main/src/TESShared/TES.cpp#L3578)) dispatches `ExteriorCellLoaderTask::Run()` ([ExteriorCellLoader.cpp:459-463, 653](https://github.com/new-coke/viblivion/blob/main/src/TESShared/ExteriorCellLoader.cpp#L459-L463)) mutating `TESForm::allForms` unlocked from worker threads.
  - During exit, `ModelLoader::CancelAllFiles()` calls `pIOManager->Resume()` ([ModelLoader.cpp:7152](https://github.com/new-coke/viblivion/blob/main/src/TESShared/ModelLoader.cpp#L7152)), `TES::~TES()` invokes `pDataHandler->ClearData()` ([TES.cpp:4437](https://github.com/new-coke/viblivion/blob/main/src/TESShared/TES.cpp#L4437)) **before** `BSTaskThread::StopAll()` / `BackgroundLoaderThread::StopAll()` ([TES.cpp:4440-4441](https://github.com/new-coke/viblivion/blob/main/src/TESShared/TES.cpp#L4440-L4441)), and Windows `WinMain` ([Main.cpp:4787-4830](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/Misc/Main.cpp#L4787-L4830)) returns without calling `port::ShutdownThreads()`, `rhi::ShutdownForExit()`, or `port::ShutdownPlatform()` ([VkPrewarm.cpp:307](https://github.com/new-coke/viblivion/blob/main/src/RHI/Vulkan/VkPrewarm.cpp#L307)).
  - Consequent freed-once `TESForm*` entries remaining in `TESForm::allForms` cause `TESDataHandler::ClearData()` ([TESDataHandler.cpp:1950-1978](https://github.com/new-coke/viblivion/blob/main/src/TESShared/TESDataHandler.cpp#L1950-L1978), RVA `0xbe5f8`) to call `TESForm::GetFile(-1)` (RVA `0x7b770`), dereferencing `0xDDDDDDDDDDDDDDDD` (`CanaryHeap` free poison) at `Oblivion64.exe + 0x0007b780`. *(PR `#23` `82aadbe` is already present in `v0.0.3` and `CanaryHeap` logged `0` double-frees; PR `#33` `f3128e1` does not modify shutdown teardown order.)*
- **Standalone In-Game Reproduction (`Oblivion64.exe` only):**
  1. Launch `Oblivion64.exe` (`release-v0.0.3` `eb4310b` / `origin/main` `f3128e1`, optionally with `TES4_GUARD_HEAP=2` for deterministic poisoning) and load a save into exterior gameplay with `bBackgroundCellLoads=1`.
  2. Traverse exterior cells / trigger guard arrest & courtyard cell loads, then exit the game (`qqq` or window close) -> triggers shutdown heap corruption (`0xC0000374`) or deterministic access violation (`0xC0000005`) at `Oblivion64.exe + 0x0007b780` (`TESForm::GetFile(-1)` inside `TESDataHandler::ClearData()`).
- **Differential QA Evidence (`build_id = 13`):**
  - `s_crime_bounty_jail_stolen_confiscation` `--guard-heap 0` (`V#567`): crashed at shutdown (`exit_code = 0xC0000374` in `ntdll.dll + 0x00117eb5`) after `quit` at `255.383s` (`7/7` shots & `qa_end.ess` saved; [V#567 Harness.log](<artifacts_root>/artifacts/vib_run_567/Harness.log)).
  - `s_crime_bounty_jail_stolen_confiscation` `--high-va --guard-heap 2` (`V#573`): reproduced deterministically at shutdown (`after 255.383 quit`, `7/7` shots & `qa_end.ess` `936,209 B` captured; `exit_code = 0xC0000005` at `Oblivion64.exe + 0x0007b780`, `TESForm::GetFile(-1)` dereferencing `0xDDDDDDDDDDDDDDDD`; [V#573 Harness.log](<artifacts_root>/artifacts/vib_run_573/Harness.log), [V#573 shim.log](<artifacts_root>/artifacts/vib_run_573/shim.log)).
  - Sibling shutdown crash: `V#458` (`0xC0000374` `ntdll.dll+0x00117eb5` on `s_render_debug_cmds`; [V#458 Harness.log](<artifacts_root>/artifacts/vib_run_458/Harness.log)); distinct early-startup frame-4 crash observed on `V#550` (`0xC0000374` Main Menu on `s_crafting_spellmaking_enchant_sigil`; [V#550 Harness.log](<artifacts_root>/artifacts/vib_run_550/Harness.log)).
  - **`main-f3128e1` (`build_id = 16`, 63-scenario `--shim --weather-sync` sweep):** **`0` `G-18` shutdown crashes** across all `63` confirmed scenarios (`62/62` non-crashing exits clean; sole crash `V#756` `0xC0000374` on `s_render_debug_cmds` is `G-01` PR `#9` after `PurgeCellBuffers`/`ClearFacegenModelData`).
- **Local Fix & Verification (`bd1352d`, No PR Opened):** Stopped `BSTaskThread::StopAll()` / `BackgroundLoaderThread::StopAll()` before `ClearData()` (`TES.cpp:4391-4442`), added recursive locks/guards around `TESDataHandler`, `TESForm::allForms`, `TESFile`, and `TESWorldSpace` cell maps (`UNPROTECTED_THREAD_CONTAINER = 0`), and wired `ShutdownThreads/RHI/Platform` cleanly in `Main.cpp:4834`. Verified via `s_crime_bounty_jail_stolen_confiscation` `--high-va --guard-heap 2` (`V#844` **`exit_code = 0`**, vs pre-fix PageHeap crash `V#836` `0xC0000005` @ `0x0007b780`), plus `0` crashes across all `63` scenarios on `b28`.
