# G-115: Display / Monitor Resolution Change While Running Does Not Re-Fit the Game Window

| Field | Value |
|---|---|
| **ID** | `G-115` |
| **Domain** | Game Issue (candidate) / Rendering / Window & Display Handling (hardware change) |
| **Category / Title** | Display / Monitor Resolution Change While Running Does Not Re-Fit the Game Window |
| **Status** | **OPEN — user-reported; needs standalone repro (fullscreen vs windowed, desktop-resolution change vs monitor swap) and Retail `1.2.0416` behaviour check** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |
| **Related** | [`G-116`](../G-116/README.md) (title menu does not re-lay-out), [`G-117`](../G-117/README.md) (audio device change) — same "hardware changes while running" family |

## Summary

User-reported 2026-12-13: when the display changes while `Oblivion64.exe` is running (desktop resolution changed, or the game moved to / switched to a monitor with a different resolution), the game does not automatically fit the new resolution. The window / swapchain stays at the old size.

## Starting points (`origin/main` @ `24f31ba`)

- `src/Port/SDL/PlatformSDL.cpp:415-423`: `SDL_WINDOWEVENT_SIZE_CHANGED` and `SDL_WINDOWEVENT_DISPLAY_CHANGED` set `WINDOW_SIZE_CHANGED`; `SDL_WINDOWEVENT_RESIZED` is only flagged as a user resize when the window is **not** fullscreen. Nothing listens for a desktop **display-mode** change (`SDL_DISPLAYEVENT` / `WM_DISPLAYCHANGE`), which is what fires when the monitor's own resolution changes without the window being resized.
- Check what consumes `WINDOW_SIZE_CHANGED` and whether it re-reads the display bounds and resizes the swapchain, or only reacts to the window's own size.
- Related merged work: [PR #95](https://github.com/new-coke/viblivion/pull/95) (`kParams.Windowed` sync in `ApplyDisplaySettings`), [PR #94](https://github.com/new-coke/viblivion/pull/94) (water reflection target re-borrow on resize), [`G-79`](../G-79/README.md) / [PR #80](https://github.com/new-coke/viblivion/pull/80) (main-menu black after device reset).

## To do

1. Standalone repro on `Oblivion64.exe`: fullscreen and windowed / borderless; (a) change desktop resolution in Windows Settings while in game, (b) drag or `Win+Shift+Arrow` the window to a monitor with a different resolution, (c) unplug / replug a monitor.
2. Capture before/after screenshots (wrong-size image, letterboxing, cropping or stretching).
3. Retail `1.2.0416` comparison: decide whether Retail re-fits (expected: Retail D3D9 also does not, which would make this a feature request rather than a regression).

## Evidence & References

Reported 2026-12-13. No upstream PR found (`gh pr list --repo new-coke/viblivion --state all`, 2026-12-13).
