# G-29 (`P2`): `DebugText::CreateDebugText` Mixes Unscaled `BaseCanvas` X with `iUIScale`-Scaled `pInterfaceRoot`

| Field | Value |
|---|---|
| **ID** | `G-29` |
| **Domain** | Game Issue |
| **Category / Title** | Modernization / `iUIScale` vs `DebugText` (`DebugText`) |
| **Status** | **OPEN (Triaged — High-Res Audit)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`DebugText::CreateDebugText` computes `afX = (afX - 640.0f) * faspectMult` in unscaled `BaseCanvas` coordinates while `pDebugTextRoot` is attached under `QUIScale()`-scaled `pInterfaceRoot`, pushing left-aligned `tdt` and `bShowStats=1` overlays (`x = 24`) past the left screen edge when `iUIScale > 100` (`125–150%` on 2K/4K)

## Evidence & References

[DebugText.cpp:244-246](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/Interface/DebugText.cpp#L244), [InterfaceManager.cpp:976,2905](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/Interface/InterfaceManager.cpp#L976), [FpsUnlock.cpp:763](https://github.com/new-coke/viblivion/blob/main/src/FpsUnlock.cpp#L763)

## Detailed Notes (Section B2b — Open Newly Triaged High-Resolution & Scaling Issues (`G-28`..`G-31`))

### G-29 (`P2`): `DebugText::CreateDebugText` Mixes Unscaled `BaseCanvas` X with `iUIScale`-Scaled `pInterfaceRoot`
- **Domain & Classification:** **Game Issue** (`viblivion`) — *Modernization / UI Scale & HUD Diagnostics (`TES4_PTR64`)*
- **Status:** **OPEN (Triaged — High-Res Audit)**
- **Root Cause (`file:line`):**
  - [InterfaceManager.cpp:976, 2905](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/Interface/InterfaceManager.cpp#L976) scales `pInterfaceRoot` (and attached child `pDebugTextRoot`) by `QUIScale()` (`0.75..1.50` via `iUIScale`).
  - However, [DebugText.cpp:244-246](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/Interface/DebugText.cpp#L244-L246) computes `afY` against scaled `InterfaceManager::GetScreenHeight()`, yet still converts `afX` using unscaled `BaseCanvas` `640.0f` (`afX = (afX - 640.0f) * faspectMult;`) while callers like `FpsUnlock::DrawStats` ([FpsUnlock.cpp:763](https://github.com/new-coke/viblivion/blob/main/src/FpsUnlock.cpp#L763)) pass left-edge pixel coordinates (`x = 24.0f`).
  - **Practical in-game impact (2K/4K with `iUIScale=125..150`):** Left-aligned debug/performance stats (`tdt`, `bShowStats=1`) render outside `-853` (`-821 * 1.5 = -1232` on `16:9` at `iUIScale=150`), clipping off the left edge of the monitor.
- **Standalone In-Game Reproduction (`Oblivion64.exe` on `main` `de4912a`):**
  1. Set `iUIScale=150` and `bShowStats=1` under `[Display]` in `Oblivion.ini` (`16:9` `1440p` or `2160p`), and load any save.
  2. Observe the FPS/CPU/GPU stats overlay -> left margin text (`cpu ms...`, `gpu wait...`) is clipped off the left screen edge.
