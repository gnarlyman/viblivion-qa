# ~~H-165: Sweeps From a Git Worktree Have No Shim DLL (Default Path Follows the Worktree)~~

| Field | Value |
|---|---|
| **ID** | `H-165` |
| **Domain** | Harness / QA Runner & Scripts |
| **Category / Title** | Sweeps From a Git Worktree Have No Shim DLL (Default Path Follows the Worktree) |
| **Status** | ~~**FIXED (config + CLI preflight)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Under a worktree `PYTHONPATH`, `repo_root` (and so the default shim path `tools/vib_shim/out/vib_sdl2_shim.dll`) points at the worktree, where `out/` is untracked and absent; the G-54 validation worker had to copy the live DLL (`d4ff5b0e…`) into its worktree. Fix: resolve the default shim (and stand-ins) from the config's repo root or `VIBQA_SHIM_DLL`, and fail loudly if the DLL is missing. **Fix (2026-12-08):** `AppConfig` remembers the folder config.toml was loaded from (`config_dir`); when `repo_root` has no default shim DLL, the default path uses the copy in that repo (a DLL built in the worktree still wins; `VIBQA_SHIM_DLL` still overrides everything). The default `standins_dir` falls back the same way when config.toml doesn't set it (the live config sets it relative to its own folder, so stand-ins were never broken here). Run reuse still keys on the sha of the DLL actually used (H-152). Before: each run raised `FileNotFoundError`, but `sweep`/`run-ab` first captured goldens and then recorded every scenario as `viblivion_exception`, and the empty sha could match runs that recorded none. Now `sweep`, `compare-builds` (incl. `--no-run`) and `run-ab` with `--shim` check the DLL up front and exit 1 naming the path, its source, `repo_root` and the config folder. Tests: `tests/test_golden_pin_and_shim_path.py`; 267 pass.
