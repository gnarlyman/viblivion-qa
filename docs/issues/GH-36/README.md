# ~~GH-#36 (`P1`/`P2`): Journal Fails to Close With `B` Under Remapped Journal Key & `0xFF` Unbound Control OOB~~

| Field | Value |
|---|---|
| **ID** | `GH-#36` |
| **Domain** | Game Issue |
| **Category / Title** | UI / Input Journal `B` Close & `0xFF` Unbound OOB (`Controls`) |
| **Status** | ~~**MERGED ON `main` (PR #46 (`1c8373f`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`B` always closes Journal under remapped Journal key; `cControlMap[0/1][UACTN_MENUMODE] != 0xFF` + `Controls::GetMappedActionPerformed` `0xFF` guards prevent `rgbButtons[255]` OOB (`s_menus_tabs` `V#940` `99.89%`, `V#941` `--high-va` pass)

## Evidence & References

[PR #46](https://github.com/new-coke/viblivion/pull/46) (`Fixes #36`) / `V#940`, `V#941`

## Detailed Notes (Section B3 — Upstream GitHub Issues Triage & Resolution (`#8`, `#30`, `#32`, `#36`, `#37`, `#38` + Non-Bugs `#7`, `#17`, `#29`, `#31`, `#39`))

- **GH-#36 (`P1`/`P2`): Journal Fails to Close With `B` Under Remapped Journal Key & `0xFF` Unbound Control OOB** — **OPEN UPSTREAM — [PR #46](https://github.com/new-coke/viblivion/pull/46) (`fix/gamepad-journal-b-close`, `Fixes #36`)** — *Game Issue (UI / Input & x64 OOB Read)*. `InterfaceManager.cpp` + `ContainerMenu.cpp` + `MapMenu.cpp` allow `B` to close Journal regardless of controller remap while keeping Map markers on `X`; `cControlMap[0/1][UACTN_MENUMODE] != 0xFF` + `controls.cpp` `key == 0xFF` guards prevent `rgbButtons[255]` OOB reads (`s_menus_tabs` `V#940` `99.89%` & `V#941` `--high-va` pass). **Standalone Repro on `main` (`f3128e1`):** Remap Journal off `B` on gamepad, open Journal (`Y`), press `B` -> Journal stays stuck open.
