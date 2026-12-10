# ~~GH-#32 (`P2`): Sleeping Vampire NPC Auto-Feed When Pressing `A` (`InterfaceManager::PreIdleStuff`)~~

| Field | Value |
|---|---|
| **ID** | `GH-#32` |
| **Domain** | Game Issue |
| **Category / Title** | UI / Input Gamepad Menu-Entry Feed Edge (`InterfaceManager`) |
| **Status** | ~~**MERGED ON `main` (PR #44 (`e8e185a`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`PreIdleStuff()` clears gamepad button edge bits (`~0x18`) on menu transition so activating a sleeping NPC opens `Feed / Talk` without auto-clicking `Feed` / `Wait`

## Evidence & References

[PR #44](https://github.com/new-coke/viblivion/pull/44) (`Fixes #32`) / `lane4_evidence`

## Detailed Notes (Section B3 — Upstream GitHub Issues Triage & Resolution (`#8`, `#30`, `#32`, `#36`, `#37`, `#38` + Non-Bugs `#7`, `#17`, `#29`, `#31`, `#39`))

- **GH-#32 (`P2`): Sleeping Vampire NPC Auto-Feed When Pressing `A` (`InterfaceManager::PreIdleStuff`)** — **OPEN UPSTREAM — [PR #44](https://github.com/new-coke/viblivion/pull/44) (`fix/gamepad-menu-entry-auto-press`, `Fixes #32`)** — *Game Issue (UI / Gamepad Input `TES4_GAMEPAD_UI`)*. `InterfaceManager.cpp:2944-2953` clears gamepad edge bits (`~0x18`) on menu transition so activating a sleeping NPC opens `Feed / Talk` without auto-confirming `Feed`. **Standalone Repro on `main` (`f3128e1`):** Become a vampire, approach a sleeping NPC with a gamepad, press `A` -> instantly feeds instead of waiting for choice.
