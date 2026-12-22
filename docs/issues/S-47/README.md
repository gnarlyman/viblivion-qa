# S-47: WinMain Exit-to-Main-Menu (`bResetGame`) Tears Down Cells and Dynamic Forms Without Pausing `IOManager` or Canceling `ModelLoader`

- **Domain:** Game Issue -> Concurrency / Lifetime & Teardown Order (`PB-008`)
- **Severity:** HIGH
- **Location:** `src/Oblivion/Misc/Main.cpp:5260-5295`

## Root Cause
Unlike `TESSaveLoadGame::LoadGame` (`TESSaveLoadGame.cpp:1427`, which calls `pIOManager->Pause()`) and `WinMain` process shutdown (`Main.cpp:5312`, which calls `pModelLoader->CancelAllFiles()`), `WinMain`'s exit-to-main-menu handler (`if (appMain->bResetGame)`) unloads cells (`tes->ClearAllCells(false, false)`), reverts forms (`RevertCurrentChanges(false)`), and frees dynamic references (`PerformDeferredDeletions()`) while `IOManager` worker threads, `BackgroundCloneThread`, and `ModelLoader::kQueuedFiles` remain active.

## Impact
1. `TES::FreeExteriorBuffer(false, 0)` (`TES.cpp:840`) skips exterior cells locked by active `ExteriorCellLoaderTask` workers (`GetRefListLocked() == true`), leaving stale cell pointers in `pExteriorBuffer` across world reset.
2. `PerformDeferredDeletions()` frees dynamic `Actor`/`TESObjectREFR` objects still referenced by in-flight `IOManager` tasks and `ModelLoader::kQueuedFiles` (`QUEUED_FILE::pRef`), causing Use-After-Free crashes during reset or subsequent `ModelLoader::CancelAllFiles()` (`ModelLoader.cpp:2372`).

## Proposed Fix
Pause `pIOManager`, cancel pending `pModelLoader` files (`pModelLoader->CancelAllFiles()`), and resume `pIOManager` after `bResetGame` completes world teardown.

- **Audit Unit / Packet:** `AU-0-3-2` / `PKT-au032-01` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`, Playbook `v1.3`)
- **PR Relation:** `NONE`
