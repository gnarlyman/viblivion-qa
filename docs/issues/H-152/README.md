# ~~H-152: Default-Shim-DLL Runs Are Matched on an Empty Sha, So Runs From Different Live-DLL Builds Are Reused and Paired~~

| Field | Value |
|---|---|
| **ID** | `H-152` |
| **Domain** | Harness / QA Runner & Scripts (run reuse keys) |
| **Category / Title** | Default-Shim-DLL Runs Are Matched on an Empty Sha, So Runs From Different Live-DLL Builds Are Reused and Paired |
| **Status** | ~~**FIXED (run keys)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

For the default DLL, `shim_dll_match_sha()` (`viblivion_runner.py:1446`) returns `""`, and `shim_variant_matches` (`orchestrator.py:1334`) compares against it, so `--resume`, compare-builds reuse and WebUI pairing treat runs from any build of `tools\vib_shim\out\vib_sdl2_shim.dll` as interchangeable. The sweep report also writes the empty key as `shim_dll_sha256` (`cli.py:1142`). Run summaries do carry the real sha (V5602: `d4ff5b0e…`, `shim_dll_custom=false`). Fix: always key on the recorded sha and write it into the report. Corrects H-128's 'no mixed reuse' line. **Fix (2026-12-08):** `shim_dll_match_sha` returns the DLL's sha256 for the default DLL too, and `run_shim_dll_key` (orchestrator) reads a run's recorded sha whether or not it was custom; `shim_variant_matches`, `--resume`, compare-builds reuse and the WebUI pairing (`app.py`) all use it, and the sweep report now gets the real sha. Runs from before H-109 (no sha) match only an explicit "" request. Test fixtures record the test DLL's sha; 260 pass.
