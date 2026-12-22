# S-53: `ShadowSceneNode::AddLight` on `BackgroundCloneThread` Bypasses `RenderThreadTouch` and Races Unlocked `lLightList` & `BSShaderLightingProperty::kLights` on `RenderThread` and `MainThread`

| Field | Value |
|---|---|
| **ID** | `S-53` |
| **Domain** | Game Issue (`viblivion`) / Multi-threaded Render & Background Clone Synchronization |
| **Rule / Axes** | `PB-008` (`CONCURRENCY_LOCKFREE`, `RENDER_RESOURCE`, `RAW_PTR_LIFETIME`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `OVERLAPS_OPEN_PR(new-coke/viblivion#115, gnarlyman/viblivion#16)_STILL_PRESENT` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |

## Summary & Static Proof
`QueuedReference::CheckFinished` (`src/TESShared/ModelLoader.cpp:3463-3465`) and `QueuedReference::BackgroundClone` (`ModelLoader.cpp:4248-4249`) clone non-actor references passing `TES::CanAttach3D` (`TES.cpp:2616`, which explicitly allows `LIGH_ID == 0x1A`) on `BackgroundCloneThread`. `TESObjectLIGH::Clone3D -> GenDynamic` (`src/TESShared/TESLight.cpp:592, 918-926`) locks `ShadowSceneNode::SSNCrit` and calls `ShadowSceneNode::AddLight(plight, false)` (`src/BSShader/ShadowSceneNode.cpp:895-934`). Inside `AddLight`, `UpdateQueuedLight` (`165-187`), and `ShadowSceneLight::AddTriGeom` (`ShadowSceneLight.cpp:767`), `RenderThreadTouch(RT_TOUCH_LIGHTS)` (`src/Oblivion/Misc/Main.cpp:1073-1076`) checks `std::this_thread::get_id() != g_kRtMainId` and returns immediately as a no-op. Meanwhile, neither `RenderThread` (`ShadowSceneNode::OnVisible` at `569-597`, `FinishAccumulating` at `659`, and post-release `UpdateQueuedObjectLighting` at `Main.cpp:3689`) nor `MainThread` (`RemoveLight` at `518, 815`, `TESObjectREFR::AddLight` at `TESObjectREFR.cpp:2151`, `GetLuminanceAtPoint` at `280`, `RemoveAllLights` at `665`, and cell quad attach/detach on `ShadowSceneNode::m_kChildren`) acquires `SSNCrit`. Concurrent `NiTPointerList` mutations overwrite unlinked nodes' `m_pkNext` with global `NiTPointerAllocator::ms_pkFreeMem` (`NiTPointerAllocator.cpp:29`) and race `BSShaderLightingProperty::kLights`.

## Chronological Witness (`T0..T4`)
- **T0 (`ModelLoader.cpp:4249`, `TESLight.cpp:923`):** `BackgroundCloneThread` clones a `TESObjectLIGH` ref and enters `ShadowSceneNode::AddLight`.
- **T1 (`Main.cpp:1075`):** `RenderThreadTouch(RT_TOUCH_LIGHTS)` exits immediately because `this_thread::get_id() != g_kRtMainId`.
- **T2 (`ShadowSceneNode.cpp:914, 177-186`):** `BackgroundCloneThread` mutates `lLightList.AddTail`, walks `ShadowSceneNode::m_kChildren`, and mutates live `BSShaderLightingProperty::kLights`.
- **T3 (`ShadowSceneNode.cpp:569-597`, `TESObjectREFR.cpp:2172,2188`):** `RenderThread` and `MainThread` concurrently walk and mutate `lLightList` and `kLights` without `SSNCrit`.
- **T4 (`NiTPointerAllocator.cpp:29`):** Unlinked list item `m_pkNext` is redirected into global `ms_pkFreeMem`, causing wild-pointer UAF (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Run `Oblivion64.exe` under `--guard-heap 1` with 2-core affinity (`0x3`) and uncapped FPS, looping exterior town `coc` hops (`ICMarketDistrict`, `ChorrolWorld`, `CheydinhalWorld`) + `pcb` + torch toggles.
- **Oracle:** `0xC0000005` AV in `ShadowSceneNode` / `BSShaderLightingProperty` light-list operations concurrent with `BackgroundCloneThread` `TESObjectLIGH::GenDynamic`.

## Proposed Fix & Deadlock Warning
- **Do NOT simply add `SSNCrit.Lock()` to `ShadowSceneNode::OnVisible` on `RenderThread`**: `MainThread` holds `SSNCrit` while calling `RenderThreadTouch` (waiting on `RenderThread`) in `AddObject`/`RemoveObject`/`FindAndCullLight`/`TES.cpp:3843`, which would ABBA-deadlock and trigger the 20 s `RtWatchdogMain` crash. Instead, defer `ShadowSceneNode::AddLight` registration when `GenDynamic` runs on `BackgroundCloneThread` until main-thread `QueuedReference` post-process (`TES::AttachReference3D`, where `RenderThreadTouch(RT_TOUCH_LOADS)` has already synchronized `RenderThread`), or guard all `MainThread` `lLightList` mutations under `SSNCrit` *after* `RenderThreadTouch` completes.

- **Audit Unit / Packet:** `AU-0-4` / `PKT-au04-01` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`, Playbook `v1.3`)
