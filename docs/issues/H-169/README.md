# H-169: No Supported Way to Build and Register a Patched viblivion Worktree

| Field | Value |
|---|---|
| **ID** | `H-169` |
| **Domain** | Harness / tooling (builds) |
| **Category / Title** | No Supported Way to Build and Register a Patched viblivion Worktree |
| **Status** | **OPEN** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Each worker that tests a game fix (G-54 `tol`, G-77, G-80) copies an ad-hoc script that calls private builder helpers (`_prepare_worktree_for_build`, `_stage_built_viblivion`) and registers the build by hand, sometimes only in a scratch DB (H-148). Proposed: `vibqa build --worktree <dir> --label <l>` that builds, stages, registers (label must contain `TEST-INSTRUMENTED-no-sweeps` unless `--default-eligible`), and records the worktree's base commit and `git diff` sha in the build meta. Also useful: `d3dcompiler_47!D3DDisassemble` works on dumped D3D9 shader bytecode (G-80), replacing hand-written disassemblers.
