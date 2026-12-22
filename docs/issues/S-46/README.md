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
