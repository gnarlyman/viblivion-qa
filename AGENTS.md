# AGENTS.md — `viblivion-qa` Operational Rules

Contract for all sessions and subagents working in this repository (`viblivion-qa`).

## Codex orchestration

The primary Codex agent is the orchestrator. Use high reasoning for planning, interpretation, resolving conflicts and final decisions. Keep QA guidance and records in `viblivion-qa`. Workers must not delegate further.

1. **Define success.** Identify the outcome, constraints, evidence needed and what would disprove the claim. Check existing artifacts before spending tokens or GPU time.
2. **Delegate substantive tasks.** Check available models once per session. Spawn workers using the least expensive capable model or its available equivalent.
   - **Luna, low** for PR metadata, code searches, prescribed commands and metric extraction.
   - **Terra, low** for screenshots and UI checks.
   - **Sol, medium** for code tracing, test design and scoped implementation.
   - **Astra, high** for unresolved technical questions or conflicting evidence.
3. **Limit context and contention.** Start workers with fresh context when possible. Give each one question, paths, revisions, permitted edits and a stopping condition. Request brief findings, uncertainties and artifact paths or run IDs. Keep raw logs and large diffs on disk. Reuse workers for follow-ups. Parallelize independent tasks with one owner per file and one coordinator for heavy runs under section 3.
4. **Verify personally.** Inspect decisive evidence, check the intended behavior was exercised and resolve discrepancies with targeted tests. If delegation is unavailable, say so and apply the same checks locally.

### When validating pull requests

- Pin each repository, base SHA and PR head SHA. Define an expected result or failing control for each claim. Test each PR against its base independently. Isolate builds by revision and keep captures in separate run directories.
- Match inputs, settings and test-only patches across builds. Verify effective runtime settings. For vanilla parity, compare actual captures with Retail. Follow sections 2 and 3 for repros, repeat runs and regression checks.
- Report each claim as **passed**, **failed** or **unverified** with scenario, build and run IDs, measurements, artifact references and limitations. Keep PR validation comments terse and succinct—lead with the verdict, metrics, and artifact links with no filler prose. A successful job alone cannot prove a visual fix. Leave the PR unchanged unless the user requests edits.

## 1. Issue Triage, Classification & Report Maintenance
- **Maintainable backlog:** Keep `docs/ISSUE_TRACKER.md` as short, scannable 1-line rows linked to per-issue folders under `docs/issues/<ID>/README.md` (housing full details and co-located visual assets). Whenever an issue is proven fixed on `main`, covered by an open PR, fixed in the QA harness, or ruled a non-issue, **cross it out (`~~...~~`)** and record its status, related PR/Issue/commit SHA, affected scenarios, and verification evidence in both `docs/ISSUE_TRACKER.md` and any active sweep report.
- **One shared tracker, never in a worktree:** `docs/ISSUE_TRACKER.md` and `docs/issues/` are shared by all models. Edit them only in the main checkout (`C:\Users\mschon\repos\viblivion-qa`), also when the code change is made in a git worktree.
  - **IDs:** take the next free ID from the main checkout and write the row and its folder there at once, so that no other model takes the same one.
  - **Workers in a worktree:** write to the main checkout's path, or report the finding to the orchestrator.
  - **PRs:** keep tracker changes out of code PRs unless the user asks for them there.
- **Always classify clearly:** Label every finding by domain and sub-category:
  - **Game Issue (`viblivion`):** e.g., `64-bit / x64` (pointer truncation, `.bss` sizing, `%p` formatting), `Havok 64-bit`, `Vanilla Byte-Match`, `Console / Script Dispatch`, `AI / Ownership`, `Rendering / Vulkan / Shader`, `UI / Menu / Input`.
  - **Harness / QA Issue:** `QA Shim` (`vib_sdl2_shim.cpp`), `QA Runner & Scripts` (`src/vibqa/runners/`, `scenarios/`), `QA Comparator` (`state_diff.py` / `ess_diff.py` / `subsystem_diff.py`), or `Retail Oracle` (`retail_oracle.py` / `standins`). *(Keep all harness fixes strictly inside `viblivion-qa` — NEVER submit harness changes to `new-coke/viblivion`.)*
  - **AI Play Issue (`AI-*`):** AI-play agents, drivers, skills, prompts and their play harness (`src/vibqa/play/`, `vibqa play`, AI Sessions page). Number new ones `AI-<next>`; general harness work found during AI play stays `H-*`. IDs `AI-1..AI-279` were `H-190..H-476` before 2026-12-19 ([ID map](docs/issues/AI_ID_MAP.md)).
  - **Non-Issue:** Benign vanilla behavior, floating-point / x87-vs-SSE2 precision boundary, or harness artifact with zero `Oblivion64.exe` defect.
- **Check upstream freshness & PRs first:** Before triaging or patching, run `git -C ..\viblivion fetch origin` and `gh pr list --repo new-coke/viblivion --state all`. If a bug only reproduces on an older build, explicitly state **"Out-of-date build — already fixed on `main` by `<PR/SHA>`"**. If another PR/commit resolves it, indicate **"Already fixed by `<PR/Issue/SHA>`"**.

## 2. Reproduction Steps, Scenario Creation & Visual Evidence
- **Standalone in-game repros only:** Game bug reproduction steps must use **only `Oblivion64.exe`** (in-game console commands / actions from any save or new game — never `vibqa`, `--shim`, QA scripts, Retail `Oblivion.exe`, or external tools), and must demonstrate the **failing behavior only**.
  - **Console clipboard paste is merged on `main` ([`new-coke/viblivion#102`](https://github.com/new-coke/viblivion/pull/102), `cad3226`):** `Oblivion64.exe` natively supports `Ctrl+V` console paste (including multi-line command execution), so standalone reproduction steps can provide clean copy-pasteable console command blocks directly.
  - **Prefer in-engine `@repro` scripts** for Viblivion investigations, especially timing, motion, lighting and multi-FPS comparisons. Use a game build containing [new-coke/viblivion#104](https://github.com/new-coke/viblivion/pull/104) on both sides (`vibqa build --ref origin/main --pr 104`). Follow [the repro guide](docs/repro/README.md). Pin `@fps`, reapply weather and time after `coc`, check placement with `@expect` and capture named `@screenshot` frames. Check the final verdict in `Repro.log`. For builds without #104, paste multi-line command blocks with `Ctrl+V` where supported instead of typing commands character by character. Keep paired Retail runs on the shared `scenarios/scripts/s_*.txt` timeline.
- **Run automated Viblivion captures headless** with CLI `--shim` or UI **Shim 60Hz**. Both use the SDL proxy and the real Vulkan renderer. Tier-0 runs remain visible. Rebuild an older proxy with `uv run vibqa build-shim` and restart existing workers after runner changes. Confirm `headless_active=true` in the run summary and actual HDR, Bloom and AA in `RendererInfo.txt`. For focus, desktop behavior or visual cross-checks, set `$env:VIBQA_HEADLESS = '0'` before starting the CLI or worker, then clear it with `Remove-Item Env:VIBQA_HEADLESS`.
- **Screenshot evidence:** Always capture, inspect (`read_file`), and link visual screenshot evidence when investigating or reporting visual, UI/HUD, shader, lighting, physics-position, or gameplay-visible findings.
- **WebUI changes: check them in a real browser with Playwright + Chromium.** Tests and `node --check` do not show layout, missing data or browser errors.
  - **Setup (once):** Playwright is a dev dependency (`uv sync`). Install its Chromium with `.\.venv\Scripts\python.exe -m playwright install chromium`. Use this Chromium, not Edge or a headless `msedge.exe --screenshot` (it hangs).
  - **Server:** start a separate `vibqa serve --port <free port> --no-worker`, so it does not touch the user's server or take queued jobs. Stop it when done.
  - **Check:** `.\.venv\Scripts\python.exe tools\ui_check.py --base http://127.0.0.1:<port> --out <scratch dir> <route> [<route> ...] [--select <css>]`, where each route is the part after `#` (e.g. `live`, `perf?scenario=s_menus_tour`). It saves `ui_<route>.png` per page and `ui_report.json`, and exits `1` on any browser console or page error.
  - **Inspect** every screenshot (`read_file`) before reporting the change as working, and fix any console error.
- **Cite the reproducing `viblivion-qa` scenario in every upstream PR:** Every PR opened against `new-coke/viblivion` must name, in its description, each `viblivion-qa` scenario used to find or reproduce the issue, as a hyperlink to that scenario's script in the public `viblivion-qa` repo.
  - **Link form:** a commit permalink, `[s_name](https://github.com/gnarlyman/viblivion-qa/blob/<commit-sha>/scenarios/scripts/s_name.txt)`, optionally with a line anchor (`#L120-L140`) for the triggering steps. Prefer a permalink over `blob/main`, because scripts change over time.
  - **The link must resolve:** the scenario and any script edits must already be committed and pushed to `gnarlyman/viblivion-qa` before the PR is opened.
  - **Also list:** the Retail / viblivion run IDs, and the comparison (`R#…` / `V#…`) that shows the failure and, where available, the fix.
  - **Repro steps stay standalone:** the scenario link supplements the standalone `Oblivion64.exe` steps required above; it never replaces them.
  - **Use a "Reproduced by" section,** for example:
    > **Reproduced by (viblivion-qa):** [`s_triangle_pick_distance_scaling`](https://github.com/gnarlyman/viblivion-qa/blob/<sha>/scenarios/scripts/s_triangle_pick_distance_scaling.txt), `R#597` vs `V#738`
  - **Existing PRs:** when updating an existing upstream PR, add this section if it is missing.
- **Upstream PR authoring standard:** When creating or updating PRs or PR comments against `new-coke/viblivion`, keep all verbiage terse and succinct (short sentences, scannable bullets, zero filler or repetition) and follow [`.agents/skills/viblivion-pr-authoring/SKILL.md`](.agents/skills/viblivion-pr-authoring/SKILL.md):
  - **Jargon-free player-perspective opening (`### What This Fixes` at the top of the PR):** Explain simply from a player's perspective what was broken in-game and what players can expect from the change, with **zero technical jargon** (no C++ symbols, addresses, INI variable names, buffer/shader/Vulkan/RHI terms, or engine internals — save those for `### Root Cause` and below) and **zero meta text** announcing the style (never write `(Plain English)`, *"In basic terms"*, *"From a player's perspective"*, etc.).
  - **Inline expandable repro scripts (no gists/external links):** Always embed every `@repro` script and helper script (`.py` ESP builder, standalone `.cpp` harness) inline inside a collapsible `<details><summary>...</summary>` block wrapping a fenced code block (blank line after `</summary>` and before `</details>`) so GitHub renders syntax highlighting and the one-click **Copy** button for `Ctrl+V` console paste (`MenuConsole.cpp:581` / `Repro.h:3`) or `repro <path>`. Never link repro scripts out to gists or external pages.
  - Follow with inline Before/After/Retail blink GIFs, technical `### Root Cause` & `### What Changed`, verified standalone `Oblivion64.exe` repro steps, `viblivion-qa` scenario/perf/sweep verification, and mandatory `gh pr view` + HTTP `200` read-back.

## 3. Running the Harness Efficiently (host: `i9-13900KF`, `64 GB`, `RTX 4090`)
- **Batch, don't loop:** to run more than one scenario, use one `vibqa sweep --build-id <N> --shim --weather-sync --scenarios a,b,c --report-out <file>` (or no `--scenarios` for all confirmed), not a loop of `run-viblivion` / `run-ab` calls.
  - **Why:** a sweep reuses matching cached Retail goldens, runs Retail, viblivion and comparisons in parallel pools, starts the longest scenarios first, writes a resumable JSON report, and appears as a batch with progress and ETA on the WebUI Queue page.
  - **Retries:** add `--resume` to skip scenarios already compared for that build and settings.
- **Default widths are already sized for this host; don't lower them without a reason:**
  - `--parallel-viblivion 8` (the `--shim` default): about `95%` of peak throughput. In the `H-28` benchmark, total throughput was `370 / 490 / 591 / 625 / 596` frames/s at widths `1 / 4 / 8 / 12 / 16`, and the GPU hits `100%` from 12.
  - `--parallel-retail 4`.
  - `--parallel-compare max(2, ceil(viblivion / 2))`: comparisons run in separate processes, so they don't hold a game slot.
  - **Don't exceed 12 viblivion instances in total.** Above that the GPU saturates and frame timing drifts.
  - **AI play sessions share that cap.** Each `vibqa play start` session is one game. It waits in `waiting_slot` while the host is full, and a sweep without an explicit `--parallel-viblivion` narrows its default width for active sessions. Watch them on the WebUI **AI Sessions** page (`#ai`), and find them in `GET /api/active` → `ai_sessions`.
- **One heavy batch at a time:** each sweep sizes its pools on its own, so two concurrent sweeps double the load.
  - **Before launching,** check the Queue page or `GET /api/batches` and `GET /api/active` for running batches and games, plus `Get-Process Oblivion*`.
  - **If another batch is running,** wait for it, or keep the combined viblivion width at 12 or less.
- **Build A vs build B:** use `vibqa compare-builds <A> <B> --shim --weather-sync`.
  - **No new runs:** add `--no-run` to compare only existing runs.
  - **Results:** the report goes to `--report-out`, and you can view the runs side by side in WebUI **Compare**. Select the scenario, click the run pair and choose the saved build-to-build comparison.
- **Queued (background) work:** `POST /api/jobs` or the WebUI Queue page, executed by `vibqa worker`.
  - **More capacity:** start the server with `vibqa serve --workers N` (each worker runs one job at a time and shares the queue).
  - **Use the queue for** fire-and-forget runs you don't need to wait on; use the CLI when you need the result in this session.
- **One run is not a verdict (`H-31`):**
  - **Treat a single run as noisy.** Solo `--shim` runs of the same build vary from run to run: a mean of `4.4 pp` headline difference between two identical passes, and up to `47 pp` on `s_lockpick_sneak`.
  - **Before reporting a small delta or a build-vs-build regression,** rerun the affected scenarios and confirm the difference reproduces.
- **Crashes:** `vibqa crashes` lists every crash of the game with its place, its issue and its dump ([H-517](docs/issues/H-517/README.md)). Check it after a batch, and log a place that has no issue yet.
- **Always finish what you start:** never kill a sweep or run without cleaning up `status='running'` rows (see §4). An interrupted sweep marks its batch `interrupted`, and a killed one shows as `stalled` on the Queue page.

## 4. Database, Sandbox & Cross-Repo Hygiene
- **Protect junction targets ([H-511](docs/issues/H-511/README.md)).** Never junction individual game `Data` subfolders into mod mirrors. Before copying or moving a tree, check for junctions and exclude them from traversal. Always use `/XJ` with Robocopy on trees containing junctions. For other tools, use an equivalent exclusion or stop if one is unavailable. A move through a junction can empty the game installation.
- **Strict repo boundary (`viblivion-qa` vs `viblivion`):** All QA, harness, proxy shim (`vib_sdl2_shim`), runner, scenario script, comparator, and Retail oracle fixes belong **strictly in `viblivion-qa`**. NEVER modify `..\viblivion` (including `src/FpsUnlock.*` or harness/telemetry hooks) or open a PR against `new-coke/viblivion` for anything that is not a real bug or feature of the game itself.
- **Clean up orphaned DB runs:** Never leave `status='running'` rows in `<artifacts_root>/db/vibqa.sqlite` when cancelling or interrupting `capture-retail` / `run-viblivion` / `run-ab` / `sweep` processes.
- **Off-limits & worktree safety:** Never modify the user's `Documents\My Games\Oblivion\Oblivion.ini`, the Oblivion game install directory, or dirty working trees in `..\viblivion` — use isolated git worktrees (`viblivion_builder.py` / `git worktree add --detach`) when building `viblivion` commits.
- **No recurring desktop popups (H-53):** never add anything that starts a process on a timer on the user's desktop: scheduled-task repetition triggers, watchdog or "keep it running" loops, polling launchers. Each one flashes a console window. Services start once (at logon or by hand); restart-on-failure is fine. Remove any such trigger you find.
- **Shell & Python:** Windows PowerShell 5.1 (`;` separator, never `&&`). Always run tests/tools with `.\.venv\Scripts\python.exe` and pipe multi-line Python via single-quoted `@' ... '@ | .\.venv\Scripts\python.exe -`. Verify changes with `.\.venv\Scripts\python.exe -m pytest -q` and `.\.venv\Scripts\ruff.exe check src tests`.
