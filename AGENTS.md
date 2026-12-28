# AGENTS.md — Multi-Team Autonomous Operations Contract (`viblivion-qa` + `viblivion`)

Authoritative contract for **Antigravity (`agy`)**, **Claude Code (`claude`)**, and **Codex (`codex`)**. `CLAUDE.md` imports this file (`@AGENTS.md`) so all three harnesses auto-load identical rules.

## 1. Multi-Team Division of Duties & Reusable Worktree Pool

Never edit code or checkout feature branches inside the main checkouts (`C:\Users\mschon\repos\viblivion` holds personal IDE work; `C:\Users\mschon\repos\viblivion-qa` stays pinned strictly to `origin/main` for live `:8770` `vibqa serve` and atomic `ISSUE_TRACKER.md` commits). Always lease a reusable worktree slot via `uv run vibqa lease acquire <slot> --owner <agent> --scope <glob>`:

| Team & Lead | Primary Scope | Reusable Pool Slots (`E:\ViblivionQA\worktrees\pool\`) |
| :--- | :--- | :--- |
| **Team 1: Antigravity (`@agy-lead`)** | `viblivion` C++ engine fixes (`G-*`, `S-*`), `@repro` verification, native GitHub PR stacks (`stack:*` / `standalone`), clean non-draft `integration/qa-live` builds, cross-model 3P Opus PR verification | `vib-fix-1`, `vib-fix-2`, `vib-stack-int` *(preserve `build/x64` incremental caches)* |
| **Team 2: Claude (`@claude-lead`)** | Live/graduated LLM Play Session Watchers, nuanced `rt-play` tactical/quest/dialogue judgment (`AI-*`), WebUI UX specs & Playwright visual taste sign-off | `qa-claude-1` *(reuses main `.venv` via `PYTHONPATH=<slot>\src`)* |
| **Team 3: Codex (`@codex-lead`)** | `rt-play` (`Sol 6.2 low`) planning, `play investigate` & `s_*.txt` scenarios, integration build sweeps (`compare-builds`), and `viblivion-qa` WebUI/play-infra/harness engineering (`H-*`, `AI-*`) | `qa-codex-1`, `qa-codex-scen` *(lease-locked `write_scope` globs)* |

- **Cross-Lead Messaging (`vibqa ops message` & `multi-agent-bridge`):** To message `@agy-lead`, `@claude-lead`, or `@codex-lead` on `:8770` `#ops` (waking idle Leads or queueing behind busy turns and logging visibly in `#ops`), pipe a concise message (`<= 500` tokens, passing disk paths / run IDs, never raw logs; no "thanks/ack" ping-pong replies) to `.\.venv\Scripts\python.exe -m vibqa ops message <target-lead> --from <your-lead> --file -`. Use `multi-agent-bridge` `send` for standalone external TUI/Desktop windows.
- **Schema-Gated Completion Receipts:** Close claimed work orders via `uv run vibqa ops complete <ticket_id> --receipt-json '<json>'` so `@repro` blocks, `pe-audit`, HTTP-200 tracker permalinks, `R#/V#` run IDs, `pytest`/`ruff`, and `ui_report.json` are mechanically verified.

## 2. Single-Writer Markdown Issue Tracker (`vibqa tracker`)

- **All agents discover and author rich issue pages (`docs/issues/<ID>/README.md`),** classified clearly as **Game Issue (`G-*`)**, **Harness / QA Issue (`H-*`)**, **AI Play Issue (`AI-*`)**, **Static Candidate (`S-*`)**, or **Non-Issue**.
- **NEVER edit `docs/ISSUE_TRACKER.md` or `docs/issues/**` inside a worktree branch** (blocked by `pre-commit` to prevent split-brain and merge conflicts). Always run:
  ```powershell
  C:\Users\mschon\repos\viblivion-qa\.venv\Scripts\python.exe -m vibqa tracker search "<query>"
  C:\Users\mschon\repos\viblivion-qa\.venv\Scripts\python.exe -m vibqa tracker create --prefix G --title "..." --domain "..." --readme-file -
  C:\Users\mschon\repos\viblivion-qa\.venv\Scripts\python.exe -m vibqa tracker update G-210 --status "..." --refs-add "..." [--cross-out]
  ```
  `vibqa tracker` acquires an interprocess mutex on `C:\Users\mschon\repos\viblivion-qa` (`main`), commits & pushes immediately, and returns a live HTTP-200 GitHub permalink.
- **Noise Gate:** Raw `QaWatchdog` / `IncidentPackager` and `PlannerMind.suspected_issue` alerts land in `ops.sqlite` as unnumbered incidents first; mint a permanent `ISSUE_TRACKER.md` ID only after an LLM verifies a real, non-duplicate defect.
- **Check Upstream Freshness First:** Run `git -C C:\Users\mschon\repos\viblivion fetch origin fork` and `gh pr list -R new-coke/viblivion --state all` before triaging or patching.

## 3. Reproduction, PR Stacking, Visual Evidence & Upstream Standards

- **Strict Repo Boundary:** All QA, shim (`vib_sdl2_shim`), runner, scenario, comparator, and oracle code stays **strictly in `viblivion-qa`**—never in `viblivion`.
- **Standalone In-Game Repros + QA Permalinks:** Game bug repros must use **only `Oblivion64.exe`** (`Ctrl+V` console paste or inline `<details>` `@repro` block—no external gists). Upstream PRs on `new-coke/viblivion` follow `.agents/skills/viblivion-pr-authoring/SKILL.md` (jargon-free `### What This Fixes` opening + `Reproduced by (viblivion-qa)` commit permalink + `R# vs V#` run IDs).
- **Fork PR Stacks (`gnarlyman/viblivion`):** Chain overlapping Ready PRs using native GitHub PR stacking (`base` set to parent PR branch) across `stack:actor-save`, `stack:threading-render`, and `stack:obse` (with `stack/up-*` mirrors of open upstream PRs labeled `upstream-open` at the bottom of each stack, never mutating live upstream PR branches); keep zero-overlap Ready PRs on `base: main` labeled `standalone`. Label Ready PRs in `integration/qa-live` with `qa-soaking` (promoting stack roots via `upstream-ready`), and exclude all Draft PRs (`needs-verification` / `fork-only`) from stacks and `integration/qa-live`.
- **WebUI Verification (Playwright Chromium):** Start an isolated `vibqa serve --port <free> --no-worker`, run `.\.venv\Scripts\python.exe tools\ui_check.py --base http://127.0.0.1:<port> --out <dir> <routes...>`, and visually inspect every `ui_<route>.png` (`read_file`) with `0` console/page errors before merging.

## 4. Host GPU Ceiling (`<= 12` `Oblivion64.exe`), Career Rollover & Windows Hygiene

- **Batch sweeps & 12-instance GPU cap (`i9-13900KF`, `64 GB`, `RTX 4090`):** Use `vibqa sweep --build-id <N> --shim --weather-sync [--resume]` via the queue (`--parallel-viblivion 8` default, `--parallel-retail 4`). Never exceed **12 total concurrent `Oblivion64.exe` processes** across AI Play careers + sweeps + `@repro` burst runs. Re-run noisy single-run deltas (`H-31`) before claiming a regression, and never leave orphaned `status='running'` rows in `vibqa.sqlite`.
- **Career Build Rollover & Mod Manifests (`career.py`):** Certified `integration/qa-live` builds (`certified_build.json`) roll active careers forward at their next save checkpoint with a 2-strike canary auto-rollback. Per-career `mod_manifest` is strictly orthogonal to `build_id` and **monotonic append-only** (never remove or reorder committed mods; use `career.fork_career` to branch modded playthroughs from clean vanilla saves).
- **Windows PowerShell 5.1, Junctions & No Popups (`H-53` / `H-511`):** Use `;` (never `&&`), pipe multi-line Python via `@' ... '@ | .\.venv\Scripts\python.exe -`, pipe markdown/code to CLI stdin (`-F -`, `--body-file -`), spawn background processes with `CREATE_NO_WINDOW` (zero timer-triggered console popups), exclude junctions (`/XJ`) when copying trees, and verify Python changes with `pytest -q` and `ruff check src tests`.
