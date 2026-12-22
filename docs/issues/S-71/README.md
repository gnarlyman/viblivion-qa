# S-71: Unlocked Main-Thread `TESSaveLoadGame::m_pBuffer` Mutation in `PurgeSavedDataForLocation` & `LoadQueuedData` Races `BackgroundCloneThread`

| Field | Value |
|---|---|
| **ID** | `S-71` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-008` (`CONCURRENCY_LOCKFREE`, `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TESSaveLoadGame::m_pBuffer` (and `m_cCurrentVersion`) on singleton `pSaveLoadGame` is a shared global stream cursor accessed asynchronously by `BackgroundCloneThread` during `TESObjectREFR::Load3D` -> `ExtraDataList::RestoreSavedAnimationData` (`TESObjectREFR.cpp:3953`, `ExtraDataList.cpp:3894-3925`), which guards its `m_pBuffer` mutations with `TESSaveLoadGame::SaveGameCriticalSection`. Two unpaused Main-Thread paths mutate `pSaveLoadGame->m_pBuffer` without `pIOManager->Pause()` or `SaveGameCriticalSection`:
1. `TESObjectCELL::ResetCell` (`TESObjectCELL.cpp:4387`) -> `PurgeSavedDataForCell` -> `PurgeSavedDataForLocation` (`TESSaveLoadGame.cpp:8550-8677`), called unpaused from `CloseCurrentOblivionGate` (`TESScriptFunctions.cpp:8212`, immediately after `pPlayer->ReturnToOblivionEntryPoint()` queues exterior refs onto `BackgroundCloneThread`), `CloseOblivionGate` (`8275`), `ForceCloseOblivionGate` (`8336`), and `TESObjectDOOR::GetRandomTeleportDoor` (`1467`). It loops over every `ChangeData` in `m_pChanges`, overwriting `m_pBuffer = (UInt8*)pchange->GetBuffer()` and zeroing `m_pBuffer = 0` (`8677`).
2. `TESSaveLoadGame::LoadQueuedData` (`LoadAnimations:4645`, `LoadAttachedAnimations:4708-4723`, `LoadHavokData:4753`, `LoadCharControllers:8505`), called after `pIOManager->Resume()` (`LoadGame:1836->1847`) and during live cell attach (`TESObjectCELL::InitItem:1978`, `TES.cpp:3945`, `PlayerCharacter.cpp:3539`), overwriting `m_pBuffer = (UInt8*)pbuffer` and freeing `pbuffer` via `g_formHeap.FreeIfNotNull`.

## Chronological Witness (`T0..Tk`)
- `T0` (`src/TESShared/TESScriptFunctions.cpp:8196-8212`): `CloseCurrentOblivionGate` calls `pPlayer->ReturnToOblivionEntryPoint()` (queueing exterior references onto unpaused `BackgroundCloneThread`), then calls `poblivioncell->ResetCell(&resetcells)`.
- `T1` (`src/TESShared/TESObjectREFR.cpp:3953` -> `ExtraDataList.cpp:3901-3919` -> `TESSaveLoadGame.cpp:4272`): `BackgroundCloneThread` enters `SaveGameCriticalSection` and sets `pSaveLoadGame->m_pBuffer = apBuffer`.
- `T2` (`src/TESShared/TESSaveLoadGame.cpp:8556,8677` or `4711`): Main Thread enters `PurgeSavedDataForLocation` (or `LoadQueuedData`) unlocked and overwrites `m_pBuffer` with `pchange->GetBuffer()`, `pbuffer`, or `0`.
- `T3` (`src/TESShared/TESSaveLoadGame.cpp:4274-4279,4725`): `BackgroundCloneThread` reads from `m_pBuffer == 0` (null-deref `0xC0000005`) or from `pbuffer` freed by Main Thread (`0xC0000005` UAF under `--guard-heap 1`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Env:** `--guard-heap 1`, 2-core CPU affinity (`0x3`), unlocked FPS.
- **Steps:** Accumulate `ExtraSavedMovementData` on exterior actors/doors (`coc KvatchEntrance` / `coc ChorrolWorld`), save, and loop interior gate cell resets (`ForceCloseOblivionGate` / `ResetCell`) + rapid `coc` / `load` streaming transitions.
- **Oracle:** `0xC0000005` AV in `LoadGameData` / `LoadHavokDataForReference` / `LoadAnimationForReference` / `PurgeSavedDataForLocation` or stream-mismatch `Assert`.

## Proposed Fix & Ripple Surface
- Acquire `TESSaveLoadGame::SaveGameCriticalSection` inside `PurgeSavedDataForLocation` (and/or pause `pIOManager` in `TESObjectCELL::ResetCell` matching `TESWorldSpace::ResetWorld:2363`) and inside `LoadQueuedData` (`LoadAnimations`, `LoadAttachedAnimations`, `LoadHavokData`, `LoadCharControllers`), plus audit `PurgeSavedDataForWorld` and `CleanUpExpiredData`.

- **Audit Unit / Packet:** `AU-1A-1` / `PKT-au1a1b-09` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
