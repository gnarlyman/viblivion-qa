# ~~G-26 (`P2`): `NiDevImageConverter` Inverted Format Priority (`AddHead` vs Vanilla `AddTail`)~~

| Field | Value |
|---|---|
| **ID** | `G-26` |
| **Domain** | Hidden Game Issue |
| **Category / Title** | Vanilla Byte-Match / Texture Format List (`NiDevImageConverter`) |
| **Status** | ~~**MERGED ON `main` (PR #41 (`ada3b5a`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Surfaced by `UI_LIST_ADDTAIL_REUSE`: restored vanilla `AddTail` order (`0x0071F860`) in `NiDevImageConverter` (`UI_LIST_ADDTAIL_REUSE: 1->0`)

## Evidence & References

[PR #41](https://github.com/new-coke/viblivion/pull/41) (`fix/image-converter-reader-order`) / `audit-x64` v2

## Detailed Notes (Section B2 — Newly Surfaced Hidden Bugs (`G-25`..`G-27`, Found by Upgraded `vibqa audit-x64` v2 — PRs Opened Upstream))

### G-26 (`P2`): `NiDevImageConverter` Inverted Format Priority (`AddHead` vs Vanilla `AddTail`)
- **Domain & Classification:** **Hidden Game Issue** (`viblivion`) — *Vanilla 1.2.0416 Byte-Match (`0x0071F860`, Surfaced by `UI_LIST_ADDTAIL_REUSE`)*
- **Status:** **OPEN UPSTREAM — [PR #41](https://github.com/new-coke/viblivion/pull/41) (`fix/image-converter-reader-order`, `b27`/`b28` Verified)**
- **Root Cause & Fix:** `NiDevImageConverter.cpp:55-59, 2464` diverged from vanilla `0x0071F860` insertion order when adding/iterating format converters; restored exact vanilla list linkage (`UI_LIST_ADDTAIL_REUSE` `1 -> 0`).
- **Standalone In-Game Reproduction (`Oblivion64.exe` on `main` `f3128e1`):** Load multi-format textures through `NiDevImageConverter` -> format converter priority order flips vs Retail `1.2.0416`.
