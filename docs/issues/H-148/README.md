# H-148: Scratch-DB Run IDs Clash With Real-DB Run IDs in the Tracker

| Field | Value |
|---|---|
| **ID** | `H-148` |
| **Domain** | Harness / process (tracker hygiene) |
| **Category / Title** | Scratch-DB Run IDs Clash With Real-DB Run IDs in the Tracker |
| **Status** | **OPEN** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker runs in scratch DB copies (`scratchpad\g54\root1`, `g54c\root`, `g54d\root`) reuse IDs that the real DB later assigns to other runs, e.g. scratch R#5488 (G-51 marketplace golden) vs real-DB R#5488 (`s_console_world_cmds` golden). G-51 is corrected. Rule from now: prefix scratch runs as `scratch-<root>-V#n`; better, make scratch roots start their ID sequence at a large offset (e.g. `sqlite_sequence` + 1,000,000) when copied. **2026-12-08:** build IDs clash too: real-DB build 76 (`tol`) is a different build from scratch-DB build 76 (the air-gain fix in `g54c`).
