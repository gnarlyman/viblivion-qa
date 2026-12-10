# ~~GH-#38 (`P2`): Gamepad Map Cursor & Selected Location Tooltip Flicker (`MapMenu`)~~

| Field | Value |
|---|---|
| **ID** | `GH-#38` |
| **Domain** | ~~Game Issue~~ |
| **Category / Title** | UI / Gamepad Map Cursor Flicker (`MapMenu`) |
| **Status** | **RESOLVED LOCALLY (`6b882c5`, `b27`/`b28` — Independently Closed Upstream `de4912a`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Preserved cursor/tooltip hover on non-motion frames (`pMouseOverTarget`) and used float accumulators; upstream also landed `de4912a` (`Map: cursor no longer flickers`)

## Evidence & References

Local `6b882c5` (`de4912a` upstream) / `lane4_evidence`, Plate `10`

## Detailed Notes (Section B3 — Upstream GitHub Issues Triage & Resolution (`#8`, `#30`, `#32`, `#36`, `#37`, `#38` + Non-Bugs `#7`, `#17`, `#29`, `#31`, `#39`))

- ~~**GH-#38 (`P2`): Gamepad Map Cursor & Selected Location Tooltip Flicker (`MapMenu`)**~~ — **RESOLVED LOCALLY (`6b882c5`, Independently Closed Upstream by `de4912a`)** — *Game Issue (UI / Gamepad Map Cursor)*. `InterfaceManager.cpp:1514-3180` + `MapMenu.cpp:442-460` retain `pMouseOverTarget` / `pCursor` when hovering without mouse motion and use float map-cursor accumulators ([10_github_gamepad_ui_fixes.png](<artifacts_root>/artifacts/resolution_evidence/10_github_gamepad_ui_fixes.png)). Upstream also merged `de4912a` (`Map: cursor no longer flickers`) and closed `#38` (`2026-12-07T00:21Z`). **Standalone Repro on `main` (`f3128e1`):** Open World Map with a gamepad, hover over a map marker like Weye at 30 FPS -> cursor/tooltip flickers or disappears (`issue38_before_HarnessShot_3.55.png`).
