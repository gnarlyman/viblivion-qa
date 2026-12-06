# AGENTS.md — `viblivion-qa` Operational Rules

Contract for all sessions and subagents working in this repository (`viblivion-qa`).

## 1. Issue Triage, Classification & Report Maintenance
- **Maintainable backlog:** Track all open, PR-ready, resolved, and non-issue items in `docs/ISSUE_TRACKER.md`. Whenever an issue is proven fixed on `main`, covered by an open PR, fixed in the QA harness, or ruled a non-issue, **cross it out (`~~...~~`)** and record its status, related PR/Issue/commit SHA, affected scenarios, and verification evidence in both `docs/ISSUE_TRACKER.md` and any active sweep report.
- **Always classify clearly:** Label every finding by domain and sub-category:
  - **Game Issue (`viblivion`):** e.g., `64-bit / x64` (pointer truncation, `.bss` sizing, `%p` formatting), `Havok 64-bit`, `Vanilla Byte-Match`, `Console / Script Dispatch`, `AI / Ownership`, `Rendering / Vulkan / Shader`, `UI / Menu / Input`.
  - **Harness / QA Issue:** `QA Shim` (`vib_sdl2_shim.cpp`), `QA Runner & Scripts` (`src/vibqa/runners/`, `scenarios/`), `QA Comparator` (`state_diff.py` / `ess_diff.py` / `subsystem_diff.py`), or `Retail Oracle` (`retail_oracle.py` / `standins`). *(Keep all harness fixes strictly inside `viblivion-qa` — NEVER submit harness changes to `new-coke/viblivion`.)*
  - **Non-Issue:** Benign vanilla behavior, floating-point / x87-vs-SSE2 precision boundary, or harness artifact with zero `Oblivion64.exe` defect.
- **Check upstream freshness & PRs first:** Before triaging or patching, run `git -C ..\viblivion fetch origin` and `gh pr list --repo new-coke/viblivion --state all`. If a bug only reproduces on an older build, explicitly state **"Out-of-date build — already fixed on `main` by `<PR/SHA>`"**. If another PR/commit resolves it, indicate **"Already fixed by `<PR/Issue/SHA>`"**.

## 2. Reproduction Steps & Visual Evidence
- **Standalone in-game repros only:** Game bug reproduction steps must use **only `Oblivion64.exe`** (in-game console commands / actions from any save or new game — never `vibqa`, `--shim`, QA scripts, Retail `Oblivion.exe`, or external tools), and must demonstrate the **failing behavior only**.
- **Screenshot evidence:** Always capture, inspect (`read_file`), and link visual screenshot evidence when investigating or reporting visual, UI/HUD, shader, lighting, physics-position, or gameplay-visible findings.

## 3. Database, Sandbox & Cross-Repo Hygiene
- **Strict repo boundary (`viblivion-qa` vs `viblivion`):** All QA, harness, proxy shim (`vib_sdl2_shim`), runner, scenario script, comparator, and Retail oracle fixes belong **strictly in `viblivion-qa`**. NEVER modify `..\viblivion` (including `src/FpsUnlock.*` or harness/telemetry hooks) or open a PR against `new-coke/viblivion` for anything that is not a real bug or feature of the game itself.
- **Clean up orphaned DB runs:** Never leave `status='running'` rows in `<artifacts_root>/db/vibqa.sqlite` when cancelling or interrupting `capture-retail` / `run-viblivion` / `run-ab` / `sweep` processes.
- **Off-limits & worktree safety:** Never modify the user's `Documents\My Games\Oblivion\Oblivion.ini`, the Oblivion game install directory, or dirty working trees in `..\viblivion` — use isolated git worktrees (`viblivion_builder.py` / `git worktree add --detach`) when building `viblivion` commits.
- **Shell & Python:** Windows PowerShell 5.1 (`;` separator, never `&&`). Always run tests/tools with `.\.venv\Scripts\python.exe` and pipe multi-line Python via single-quoted `@' ... '@ | .\.venv\Scripts\python.exe -`. Verify changes with `.\.venv\Scripts\python.exe -m pytest -q` and `.\.venv\Scripts\ruff.exe check src tests`.
