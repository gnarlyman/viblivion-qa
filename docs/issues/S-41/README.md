# S-41: Concurrent `IOManager::Pause` / `Resume` Between `BackgroundCloneThread` and Main Thread Bypasses Pause Barrier and Corrupts `PauseSemaphore`

| Field | Value |
|---|---|
| **ID** | `S-41` |
| **Domain** | Game Issue (`viblivion`) / Concurrency & Thread Synchronization |
| **Rule / Axes** | `PB-008` (`CONCURRENCY_LOCKFREE`, `TEARDOWN_ORDER`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 verification** |

## Summary & Static Proof
During `QueuedReference::BackgroundClone -> TESObjectREFR::Load3D -> AddFlames -> ModelLoader::LoadFile` (`TESObjectREFR.cpp:3844, 6177`, `ModelLoader.cpp:4502`), `BackgroundCloneThread` calls `IOManager::PauseIfNotInIOManagerThread()` on cold flame meshes. Because `IsInIOManagerThread()` is `false` on `BackgroundCloneThread`, it increments `IOManager::iPauseCount` (`0 -> 1`). Any concurrent Main-Thread `pIOManager->Pause()` (`LoadFile`, `LoadKF`, `CancelAllFiles`, `TES.cpp:4145`) increments `iPauseCount` (`1 -> 2`), causing `BSTaskManager::Pause()` (`IOManager.cpp:929`) to return `false` immediately without waiting for `IOManager` threads and causing `IOManager::Pause()` (`line 1055`) to skip `PauseBackgroundCloning()`. Worse, if `BackgroundCloneThread` calls `Resume()` first (`2 -> 1`) and Main Thread calls `Resume()` second (`1 -> 0`), Main Thread signals `BackgroundCloneThread::PauseSemaphore` while `BackgroundCloneThread` is still mid-`BackgroundClone()`, permanently breaking `PauseSemaphore`'s binary invariant.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Run `Oblivion64.exe --guard-heap 1` alternating `coc TestingHall` + `pcb` with `coc KvatchExterior01` + synchronous `placeatme` / `load` calls.

- **Audit Unit / Packet:** `AU-0-1-1` / `PKT-au011-05` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`, Playbook `v1.3`)
