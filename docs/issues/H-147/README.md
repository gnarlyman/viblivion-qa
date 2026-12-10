# H-147: Retail `fh.txt` Frame Hashes Differ Between Identical Captures, So They Can't Locate a Divergence

| Field | Value |
|---|---|
| **ID** | `H-147` |
| **Domain** | Harness / Retail Oracle (frame hashes) |
| **Category / Title** | Retail `fh.txt` Frame Hashes Differ Between Identical Captures, So They Can't Locate a Divergence |
| **Status** | **OPEN** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`fh.txt` differs in 5477 of 6516 frames between R5379 and R5488 (`s_console_world_cmds`, same stand-ins), although their shots are byte-identical; even frame 1 differs between the old and new goldens. The hash likely covers nondeterministic data (pointers, uninitialised padding, or timing). Fix: find what the hash covers and exclude the nondeterministic part.
