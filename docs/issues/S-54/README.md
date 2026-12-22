# S-54: `FpsUnlock::DrawStats` Mutates and Reallocates `pDebugTextRoot->m_kChildren` Before `RenderThreadSync` Without `RenderThreadTouch`, Racing `RenderThread` `InterfaceManager::Click`

| Field | Value |
|---|---|
| **ID** | `S-54` |
| **Domain** | Game Issue (`viblivion`) / RenderThread UI SceneGraph Race |
| **Rule / Axes** | `PB-008` (`CONCURRENCY_LOCKFREE`, `RENDER_RESOURCE`, `RAW_PTR_LIFETIME`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |

## Summary & Static Proof
`Main::OnIdle` executes `Main::DisplayDebugText() -> FpsUnlock::DrawStats()` (`src/Oblivion/Misc/Main.cpp:3018 -> 1695`, `src/FpsUnlock.cpp:831-954`) and `DebugText::DrawFrameCounter()` (`Main.cpp:3026`) **before** `RenderThreadSync()` (`Main.cpp:3040`), while `RenderThread` is concurrently executing `Main::Swap() -> InterfaceManager::Click` (`src/Oblivion/Interface/InterfaceManager.cpp:2051`), which culls and draws `pInterfaceRoot -> pDebugTextRoot` (`SetDebugTextVisible(true)` at `InterfaceManager.cpp:2908`). Unlike `Tile.cpp` / `HUDMainMenu.cpp` / `UpdateAdaptive()`, neither `FpsUnlock::DrawStats()` (`FpsUnlock.cpp:866, 952`) nor `DebugText::Print` (`src/Oblivion/Interface/DebugText.cpp:518, 523`) calls `RenderThreadTouch(RT_TOUCH_GENERAL)` before detaching and attaching children on `pDebugTextRoot`. When `pDebugTextRoot->m_kChildren` (`m_usGrowBy = 1`) grows from `1` (`"stats: measuring"`) to `4..5` lines at the 1.0 s refresh (`FpsUnlock.cpp:876`), `NiTArray::SetSize` executes raw `delete[] m_pBase` (not a `NiRefObject`, bypassing `ParkDelete` and unmapping immediately under `--guard-heap 1`) while `RenderThread` reads `m_kChildren.m_pBase[i]`.

## Chronological Witness (`T0..T4`)
- **T0 (`InterfaceManager.cpp:2905-2909`):** `pDebugTextRoot` attached to `pInterfaceRoot` with `m_usGrowBy = 1` and `AppCulled = false`.
- **T1 (`FpsUnlock.cpp:887`):** `bShowStats` enabled; `"stats: measuring"` allocates `m_pBase` of capacity `1`.
- **T2 (`InterfaceManager.cpp:2051`):** `RenderThread` enters `bsCuller.NiCullingProcess::Process` over `pInterfaceRoot -> pDebugTextRoot`.
- **T3 (`Main.cpp:3018`, `FpsUnlock.cpp:876, 952`):** `MainThread` hits 1.0 s stats refresh prior to `RenderThreadSync()` and calls `Interface::Print` 5 times without `RenderThreadTouch`.
- **T4 (`DebugText.cpp:296, 518`):** `DetachChild` + `AttachChild` executes `delete[] m_pBase` while `RenderThread` reads `m_pBase[i]` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Launch `Oblivion64.exe` under `--guard-heap 1` with 2-core affinity (`0x3`) and uncapped FPS, load a cell, and toggle `bShowStats:Display` (or press `LB + RB + Back`) across 1-second refresh windows.
- **Oracle:** `0xC0000005` AV on `RenderThread` in `NiNode::OnVisible` / `InterfaceManager::Click`.

## Proposed Fix & Ripple Surface
- Add `RenderThreadTouch(RT_TOUCH_GENERAL);` in `DebugText::Print`, `DebugText::DeleteAllDebugText`, and `DebugText::Idle` (`src/Oblivion/Interface/DebugText.cpp`) prior to mutating `pDebugTextRoot`, and in `FpsUnlock::DrawStats()` (`src/FpsUnlock.cpp:950-953`) only invoke `Interface::Print` on the frames where `s_aacLine` actually updates or clears.

- **Audit Unit / Packet:** `AU-0-4` / `PKT-au04-02` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`, Playbook `v1.3`)
