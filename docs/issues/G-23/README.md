# ~~G-23 (`P2`): Plugin File Stream Handle Release (`TESFile::ReleaseFileStream`)~~

| Field | Value |
|---|---|
| **ID** | `G-23` |
| **Domain** | Game Issue |
| **Category / Title** | Plugin I/O (`TESFile::ReleaseFileStream`) |
| **Status** | ~~**MERGED ON `main` (PR #35 (`1e03121`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Closes `m_pFile` handles after header scan in `TESDataHandler::BuildFileList`; `0` crashes/regressions on `b18` and **`59/59` comparable save checkpoints** pass exact 11-plugin list parity (`+3.75 pp` paired Save rise `91.20% -> 94.96%` / `95.04%` overall driven mostly by PRs `#9`/`#34` unblocking saves)

## Evidence & References

[PR #35](https://github.com/new-coke/viblivion/pull/35), [PR #35 comment](https://github.com/new-coke/viblivion/pull/35#issuecomment-7465687565) / [sweep_pr_stack_9_24_34_35_v7_ws_report.md](../../../docs/reports/sweep_pr_stack_9_24_34_35_v7_ws_report.md)

## Detailed Notes (Section A — Open Game Issues (Open Upstream PRs Tested on `new-coke/viblivion` — NOT Merged on `main`))

### G-23 (`P2`): Plugin File Stream Handle Release (`TESFile::ReleaseFileStream`)
- **Domain & Classification:** **Game Issue** (`viblivion`) — *TESShared Plugin I/O (`TESDataHandler` / `TESFile`)*
- **Status:** **OPEN UPSTREAM — PR `#35` Ready** ([PR #35](https://github.com/new-coke/viblivion/pull/35), `1dfe04b`, branch `bugfix/TESFile_Handles_Fix`, ref Issue `#29`; **NOT merged into `origin/main`**, tested in `b18` `pr-stack-9-24-34-35`)
- **Root Cause & Fix:** Adds `TESFile::ReleaseFileStream()` to close `m_pFile` without discarding cached header state, and calls it in `TESDataHandler::BuildFileList` so uncompiled plugins release open OS file handles.
- **Evidence (`b18`):** `0` load crashes or plugin regressions across all `62` completed runs, and **`59/59` comparable save checkpoints** (`56` scenarios) pass **100% exact 11-plugin list parity** (`0` `plugin_diffs`). *Caveat:* Because the QA sandbox loads `11` plugins, the aggregate `+3.75 pp` paired Save increase (`91.20% -> 94.96%` / `95.04%` overall) is driven mainly by PRs `#9` and `#34` unblocking `qa_end.ess` writes rather than OS file-handle exhaustion. Windows x64 `b18` regression-test report posted upstream at [PR #35 comment](https://github.com/new-coke/viblivion/pull/35#issuecomment-7465687565).

---
