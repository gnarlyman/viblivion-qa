### Summary
`PlayerCharacter::RestoreInitialState` (`PlayerCharacter.cpp:3511-3545`) redirects `pSaveLoadGame->m_pBuffer` to `pInitialStateBuffer`, toggles `m_bLoading` and `m_bUseNumericIDArray`, clears `m_pBuffer` to `0` (`:3532`), and invokes `pSaveLoadGame->LoadQueuedData(0)` (`:3539`) without pausing/draining `pIOManager` or locking `SaveGameCriticalSection`. Calling `RevertWorld` (`TESScriptFunctions.cpp:4040-4053`) mid-gameplay races directly against `BackgroundCloneThread` (`Load3D` -> `RestoreSavedAnimationData`).

### Classification
- **Domain:** Game Issue — Vanilla byte-matching decompilation discrepancy (Concurrency / Save-Load Threading)
- **Rule / Axes:** `PB-008` (`CONCURRENCY_LOCKFREE`, `RAW_PTR_LIFETIME`)
- **Severity:** `CRITICAL`

### Standalone Reproduction (`Oblivion64.exe` — any save or new game)
1. Launch `Oblivion64.exe` and load any save (or `coc ICWaterfront01` from Main Menu).
2. Open console (`~`), run `coc AnvilDocks01` to trigger concurrent exterior background `Load3D` tasks, and immediately run `RevertWorld` before background cell cloning settles (repeat across `coc` transitions if needed).
3. Observe race corruption or `0xC0000005` crash when `BackgroundCloneThread` reads `pSaveLoadGame->m_pBuffer` across `SetBufferPointer(pInitialStateBuffer)` / `SetBufferPointer(0)`.

### Fix Direction
Pause/flush `pIOManager` background clone tasks before `PlayerCharacter::RestoreInitialState` (and/or inside `Script::RevertWorld`) and guard `pSaveLoadGame` state/buffer transitions under `SaveGameCriticalSection`.

- **Audit Unit / Packet:** `AU-1C-3-1` / `PKT-w71c3a-05` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **PR Relation:** `NONE`
