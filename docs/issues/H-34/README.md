# ~~H-34 (`P1`): Retail Captures 5–20x Slower Since 2026-12-06 20:43 UTC (Stand-In Binary Swap)~~

| Field | Value |
|---|---|
| **ID** | `H-34` |
| **Domain** | ~~Environment / Retail Oracle~~ |
| **Category / Title** | Retail Captures 5–20x Slower (Stand-In Binary Swap) |
| **Status** | **RESOLVED (local `config.toml`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`standins_dir` pointed at another repo's `out/`, rewritten 2026-12-06 13:43 local with a draw-hash `d3d9.dll`; captures fell from `35–51` to `2–5 fps`. `standins_dir` now points at this repo's `vibqa build-standins` output. Verified: `R#1243` `s_menus_tour` at `49.9 fps`, all 16 shots pixel-identical to `R#766`. `R#1008` is not trusted.

## Evidence & References

`config.toml` (gitignored; backup kept); `H-33` now detects any future swap

## Detailed Notes (Section D2 — Open Harness / QA / Oracle Items (`H-21`..`H-30`, Strictly in `viblivion-qa`))

- ~~**H-34 (`P1`): Retail Captures 5–20x Slower Since 2026-12-06 20:43 UTC (Stand-In Binary Swap)**~~ — **RESOLVED (local `config.toml` -> repo `tools/retail_standins/out`; `R#1243` `49.9 fps`, 16/16 shots pixel-identical to `R#766`)**. Original report:
  - **Evidence:**
    - The last 25 healthy Retail goldens ran at `35–51 fps` (`R#622..R#769`, up to 2026-12-06 20:33 UTC).
    - Every Retail run since has failed or been slow: `R#932`/`R#933` failed after `2s`, `R#934` timed out at `4.4 fps`, `R#1008` ran at `4.6 fps` (`1692s` vs `207s` for `R#700`, with an identical `summary_json` apart from `wall_seconds`), and `R#1241` dropped to `2 fps`. That run was stopped and marked failed.
    - During `R#1241` the host was idle (GPU in `P8` at `210 MHz`), while `Oblivion.exe` held one full core in plain gameplay (`mode=1`, no input pending).
  - **Cause (evidence-based, not yet proven by A/B):**
    - `config.toml` sets `standins_dir` to `C:\Users\mschon\repos\oblivion-host\tools\standins\out` instead of the repo default `tools/retail_standins/out`.
    - That folder's DLLs were rewritten at `2026-12-06 13:43 local` (20:43 UTC, 10 minutes after the last fast run). The new `d3d9.dll` is `3419CC71…` (159,744 bytes), the binary promoted in `oblivion-host` `6bdaf20`, whose history notes "render-mode draw hash on by default" (CPU hashing of draw data).
    - Fast runs used `0F2D08ED…` (204,288 bytes, still present in the `sandboxes/retail_run_635` sandbox).
    - `oblivion-host` also has an uncommitted change to `tools/standins/d3d9.cpp`.
  - **Impact:**
    - `R#1008` was captured with a different stand-in from every other golden.
    - Because of `H-33`, nothing detects the swap.
  - **Fix:**
    1. Decide which stand-in build goldens should use.
    2. Point `standins_dir` at it (the repo's own `vibqa build-standins` output, or a pinned copy).
    3. Fingerprint the DLLs (`H-33`).
    4. Recapture `R#1008`.
