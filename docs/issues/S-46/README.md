# S-46: `NiPointer<T>` Non-Atomic `0 -> 1` Refcount Zombie Resurrection & `DecRefCount`-Before-Store Assignment Cause Double-Free / UAF

| Field | Value |
|---|---|
| **ID** | `S-46` |
| **Domain** | Game Issue (`viblivion`) / Rendering & Threading Lifetime |
| **Rule / Axes** | `PB-007` (`CONCURRENCY_LOCKFREE`, `RAW_PTR_LIFETIME`, `RENDER_RESOURCE`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `OVERLAPS_OPEN_PR(new-coke/viblivion#115, gnarlyman/viblivion#16)_STILL_PRESENT` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |

## Root Cause
1. **`0 -> 1` Zombie Resurrection (`NiSmartPointer.h:20-25, 40-44, 48-59, 82-93`, `NiRefObject.inl:15-34`, `Main.cpp:889-907`):** `ParkDelete` parks Main-Thread objects onto `g_kRtParked` with `m_uiRefCount == 0` while `RenderThread` draws. Binding a parked `NiTexture*` into `NiD3DTextureStage::m_pkTexture` on `RenderThread` resurrects `m_uiRefCount` `0 -> 1`, and `BSShader::ClearPass` (`m_pkTexture = 0`) drops `1 -> 0` on `RenderThread` (where `ParkDelete` returns `false`), freeing the texture on `RenderThread` before `RenderThreadSync()` frees it a second time from `g_kRtParked`. Analogously, `Main::ReloadFileTextures` (`Main.cpp:6756-6762`, without `pIOManager->Pause()`) races `if (p->GetRefCount()) kTextures.push_back(p)` against worker-thread `--m_uiRefCount == 0` prior to `ms_kTextureListCriticalSection` in `~NiTexture`.
2. **`DecRefCount`-Before-Store (`NiSmartPointer.h:49-59, 83-93`):** Both `NiPointer::operator=` overloads run `m_pObject->DecRefCount()` before updating `this->m_pObject` or reading/incrementing `other.m_pObject`, exposing dying pointers concurrently and causing single-threaded transitive self-destruction (`sp = sp->m_spChild` / `sp = sp->GetChild()`) to read/resurrect freed child objects.

## Standalone Repro (`Oblivion64.exe`)
1. Launch `Oblivion64.exe --guard-heap 1` with a `StartGameEnabled` quest script `.esp` (`fQuestDelayTime = 0.001`) calling `ToggleSky` twice per `GameMode` tick.
2. Run `coc WeyeExterior`, close the console, and look at the sky clouds for 2-10s -> `0xC0000005` double-free / UAF.

## Proposed Fix
- Snapshot `T* pNew` and increment `pNew->IncRefCount()` before swapping `m_pObject` and calling `pOld->DecRefCount()` in `NiSmartPointer.h` (and `IOManager.cpp:1221`).
- Make `NiRefObject::m_uiRefCount` atomic, retain a live sentinel refcount on `g_kRtParked` items until `RenderThreadSync()`, use atomic increment-if-not-zero (plus `pIOManager->Pause()`) in `Main::ReloadFileTextures`, and call `RenderThreadTouch` in `Script::ToggleSkyFunction`.

- **Audit Unit / Packet:** `AU-0-3-1` / `PKT-au031-01` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`, Playbook `v1.3`)

## Stage-4 Live Correlation & Fix (`gnarlyman/viblivion#125`)

- **Live crash correlation:** `G-226` (`vanilla_new_good_059`, Build `#417`, `Oblivion64.exe.33824.dmp`) proved an exact `-1`/`+1` refcount transfer between `gateVortex001.dds` (`ref=0`, free LFH `0x80` in `pEntryHash[986]`) and `gateVortex030.dds` (`ref=2`, 1 live owner in `pEntryHash[441]`).
- **Branch / Commit / PR:** `fix/g226-texture-palette-refcount-race` @ `6b43531f9c8d81214706ef8bcfe11d568c2a6bb8` -> [gnarlyman/viblivion#125](https://github.com/gnarlyman/viblivion/pull/125) (`stack:threading-render`, `11 of 11`, base `#112`).
- **Changes implemented (all `#ifdef VIBLIVION`):**
  - Added atomic CAS `NiRefObject::TryIncRefCount()` (`> 0` only).
  - Updated `NiPointer<T>::operator=`, all 4 explicit `NiPointer<QueuedReference>::operator=` specializations (`DistantLODLoader.cpp`, `IOManager.cpp`, `BSTreeManager.cpp`, `ProcessLists.cpp`), and `MapShader.cpp` `AssignTextureRef` to increment `pNew`, swap via `InterlockedExchangePointer`, and decrement `pOld` last.
  - Added `IsRenderThread()`, sentinel `+1` `IncRefCount()` in `ParkDelete` drained via `DecRefCount()` in `RenderThreadSync()`, full `g_kRtParked`/`g_kRtFirstPersonHeld` flush in `RenderThreadTouch` even when `!g_bRtBusy`, `RenderThreadTouch` + `IOManager::PauseIfNotInIOManagerThread` + `TryIncRefCount()` in `Main::ReloadFileTextures()`, `RenderThreadTouch` in `Interface::SetFirstChanceTextureRelease` and `Script::ToggleSkyFunction`, and `!IsRenderThread()` guard on `Tile::UpdateAll` texture purge.
  - Also fixed `BSTexturePalette::GetTexturePtr()` / `RemoveTexture` locking and `BackgroundClone` `Load3DBackground()` (see `G-226`).
- **Verification (Build `#419` `g226-verify`, `pe-audit ok: true`):**
  - `V#15559` (`s_look_around`, `--shim --weather-sync`): `exit_code=0`, `clean_quit=true`, `11/11` shots, `0` errors.
  - `V#15560` (`s_repro_idle_long` + `repro_s46_togglesky.txt`, `--shim --guard-heap 1`): `PASS`, `1,622` frames, `exit_code=0`, `0` errors.
  - `V#15561` (`s_repro_idle_long` + `repro_g226_s46_palette_race.txt`, `--shim --guard-heap 1`): `PASS`, `2,822` frames, `exit_code=0`, `0` errors.
  - Before runs `V#15557`/`V#15558` on Build `#417` exited `0` (timing-dependent race).
