# Multi-Team Autonomous Operations (`#ops`)

Architecture and operator reference for continuous multi-agent collaboration across **Antigravity (`agy`)**, **Claude Code (`claude`)**, and **Codex (`codex`)** over `gnarlyman/viblivion` (fork staging stack for `new-coke/viblivion`) and `gnarlyman/viblivion-qa`.

---

## 1. Team Topology & Quota Routing

Each harness owns work matched to its strengths and independent subscription quota pool, surfaced under **Ops & Chat (`#ops`)** and the global **`Ctrl+.`** chat sidebar:

| Lead | Default Model | Primary Responsibilities | Reusable Pool Slots (`E:\ViblivionQA\worktrees\pool\`) |
| --- | --- | --- | --- |
| **`@agy-lead`** (`queue:engineering`) | `Orchestrator (Carbon)` *(Carbon root-cause + Helium/Hydrogen builds)* | `viblivion` C++ engine fixes (`G-*`, `S-*`), standalone `@repro` builds, native GitHub PR stacks (`stack:*` / `standalone`), non-draft `integration/qa-live` release candidates, 3P Opus cross-model PR verification | `vib-fix-1`, `vib-fix-2`, `vib-stack-int` *(preserve incremental `build/x64` `.obj` caches & `toolchain/deps` junctions)* |
| **`@claude-lead`** (`queue:qa-and-play-engineering`) | `Claude Opus 5.6` *(+ Sonnet Watchers)* | Live/graduated AI-play session supervision, career rollover & mod manifests, tactical/behavioral `rt-play` fixes (`AI-*`), WebUI UX specs & Playwright visual sign-off | `qa-claude-1` *(reuses main `.venv` via `PYTHONPATH=<slot>\src`)* |
| **`@codex-lead`** (`queue:scenarios-and-gates`) | `gpt-6.3-astra` *(+ `gpt-6.1-sol` / low-effort `rt-play` planner)* | Integration build parity sweeps & `compare-builds` certification gates, `play investigate` scenario mining (`s_*.txt`), and `viblivion-qa` Python/WebUI/harness coding (`H-*`, `AI-*`) | `qa-codex-1`, `qa-codex-scen` |

Live 5-pool quota telemetry (`gemini`, `agy_claude` 3P, `codex_cli`, `claude_cli`, `deepseek_pi` fallback) is read by `src/vibqa/ops/quotas.py` and computes automatic circuit-breaker assignments when any pool drops below its conservation threshold.

---

## 2. Reusable Worktree Pool & Path-Scope Leases (`vibqa lease`)

Agents never edit code directly inside the main checkouts:
- `C:\Users\mschon\repos\viblivion` is reserved for personal IDE work.
- `C:\Users\mschon\repos\viblivion-qa` stays pinned strictly to `origin/main` so the live `:8770` `vibqa serve` daemon and atomic issue tracker never experience dirty-tree conflicts.

Instead, workers lease one of the 6 persistent slots in `E:\ViblivionQA\worktrees\pool\*` with explicit relative glob `write_scope` locks stored in `E:\ViblivionQA\db\ops.sqlite`:

```powershell
uv run vibqa lease list
uv run vibqa lease acquire qa-codex-1 --owner codex-lead --model gpt-6.3-astra `
  --branch feat/my-change --scope "src/vibqa/web/**" --ttl-min 120
uv run vibqa lease release qa-codex-1 --owner codex-lead
```

Overlapping `write_scope` globs across active leases on the same repository are rejected atomically, allowing Claude and Codex to work concurrently on `viblivion-qa` without merge collisions.

---

## 3. Single-Writer Atomic Markdown Issue Tracker (`vibqa tracker`)

`docs/ISSUE_TRACKER.md` and `docs/issues/<ID>/README.md` remain the single human- and agent-readable source of truth, without worktree split-brain:

1. Git `pre-commit` hooks block committing `docs/ISSUE_TRACKER.md` or `docs/issues/**` on any worktree branch.
2. Any agent can file or update issues from any directory via `vibqa tracker`, which acquires an interprocess file lock (`ops/tracker.lock`) on `C:\Users\mschon\repos\viblivion-qa` (`main`), runs `git pull --rebase origin main`, writes the issue page and table row, commits, pushes to `origin/main`, and returns the live GitHub permalink:

```powershell
uv run vibqa tracker search "SaveGame" --open-only
uv run vibqa tracker get G-208

@'
# G-210 · Short factual title
...
'@ | uv run vibqa tracker create --prefix G --title "Short factual title" `
  --domain "Game Issue (viblivion)" --readme-file - --enqueue queue:engineering

uv run vibqa tracker update G-210 --status "**FIXED (PR #92)**" --refs-add "PR #92" --cross-out
```

### Two-Stage Incident Noise Gate

Zero-extra-input-token `PlannerMind.suspected_issue` flags (`src/vibqa/play/rt/minds.py`) and `QaWatchdog` alerts (`src/vibqa/play/rt/watchdog.py`) land in `ops.sqlite` (`raw_incidents`) first with `dedupe_key` hit counters. Only verified, non-duplicate defects are promoted to permanent `ISSUE_TRACKER.md` IDs.

---

## 4. Typed Work Orders, Receipts & Peer Messaging (`vibqa ops`)

Work orders in `ops.sqlite` enforce schema-validated completion receipts (`fork_pr_url`, `repro_verified`, `pe_audit_ok`, `issue_id`, `run_ids`, `pytest_ok`, `ruff_ok`, `ui_check_ok`) before closing a ticket and auto-releasing its leased worktree slot:

```powershell
uv run vibqa ops status --refresh-quotas
uv run vibqa ops enqueue --queue queue:engineering --kind ENGINE_FIX --issue-id G-209 --title "..."
uv run vibqa ops claim --owner agy-lead --queue queue:engineering --slot vib-fix-1
uv run vibqa ops complete 3 --receipt-json "@receipt.json"

# Block in a single CLI call until queued/running vibqa jobs finish (avoids multi-turn LLM polling):
uv run vibqa ops wait-jobs 771 772 --timeout 1800
uv run vibqa ops wait-jobs --all-active --timeout 1800
```

### Direct Lead-to-Lead Handoffs (`vibqa ops message` & `multi-agent-bridge`)

- **Between `:8770` `#ops` Leads (`@agy-lead`, `@claude-lead`, `@codex-lead`):**
  ```powershell
  @'
  Build #393 sweep finished (113/113 scenarios). Full report in var/gate_393.md.
  '@ | uv run vibqa ops message claude-lead --from codex-lead --file -
  ```
  `vibqa ops message` posts to `:8770/api/ops/chat/{lead_id}/send`, waking idle headless Leads or queueing behind active turns on their persistent `native_session_id`, rendering visibly as `Peer · @<sender>` bubbles in `#ops`, and framing messages against thank-you/ack ping-pong loops.
- **Across External TUI / Desktop Windows (`viblivion-qa-bridge`):**
  `service/start-bridge.ps1` runs as a standalone per-user Interactive Windows Scheduled Task (`viblivion-qa-bridge`), supervising the shared local `agy server` (`~/.gemini/antigravity-cli/daemon/cli-server.json`) and `multi-agent-bridge`'s `antigravity-host.mjs` in memory (zero tokens written to logs/disk, zero console popups).

---

## 5. `#ops` Command Center & Global Chat Sidebar (`Ctrl+.`)

On desktop, **Pools & Routing** and **Worktrees** are on the left. **Queues**, **PR Stacks**, **Worker Peek** and **Tracker** share the middle pane. Queues hides done work orders by default. Use the status and queue filters to review previous tickets.

The same chat sidebar stays on the right as you navigate. Drag its left edge or focus the divider and press the arrow keys. Double-click the divider to reset its width. The browser remembers your preferred width and whether chat is open. On narrow screens, collapse chat to return to the page.

**Ctrl+.** toggles chat. **Shift+Enter** inserts a new line. **Attach view context** includes the current page with the next message. The sidebar keeps your selected agent, draft, transcript and scroll position when you switch pages.

- **Enter**, **Send now** and Ops peer handoffs steer the active task. Claude reads input at its next opportunity, sometimes after a foreground tool finishes. Codex targets the active turn by ID. Antigravity uses overlapping ACP prompts and can finish a running tool before responding. Agy may show **Sending** until its response completes.
- **Queue for later** saves a separate task. Use **Steer now** on a queued message to send it into the current task once, keeping its original sender and context. The other messages keep their order. With a Claude background monitor active, the next queued task starts after the current reply.
- **Force send** is available only on Antigravity. Confirmation cancels the displayed task and runs the chosen message first. The interrupted task does not resume automatically. If the installed Agy CLI lacks ACP support, automatic delivery queues while busy. A stale confirmation leaves the new task alone.
- **Stop** cancels the current task and can terminate its tools. Queued work still runs. **New** starts a fresh conversation when idle.
- **Delivered** means the provider acknowledged the follow-up. **Delivery unconfirmed** means the connection ended without an acknowledgment. Check the transcript before resending. Unsent messages and explicitly rejected steers fall back to the queue when the active turn ends normally.

### Restarting the WebUI during a chat

The `viblivion-qa-chat` task owns Claude, Codex and Antigravity. It keeps reading provider output, handling live inputs and draining queues even while the HTTP server is offline. Restart only the web task with `service\start-web.ps1 -Restart`. An open browser reconnects and refreshes the transcript, including replies posted during the outage. Wait for reconnection before submitting a new message. A full browser reload can discard unsent drafts.

- Check `GET /api/ops/overview` before and after a restart. The `chat_service.pid` and active turn IDs should stay the same for ongoing work. A service restart can interrupt work. Wait until leads are idle to update the chat service itself.
- For an initial installation, wait for any older web-owned chats to finish. Install with `service\install-service.ps1 -WithChat` for separate logon tasks. Portable installs start the service on the first chat command. To start it explicitly, use `python -m vibqa.ops.chat_service` from the QA checkout. Use a separate `VIBQA_HOME` for tests. One owner per artifacts directory is enforced with an OS-backed lock.
- For a local preview, export `src/vibqa/web`, `src/vibqa/ops` and `service/run-local.py` together from the tested revision. Launch the script using the main checkout as the working directory and its virtual environment. Use the `web` argument for the HTTP task and `chat` for the independent chat task. A later UI-only release can update just the web task.

---

## 6. Fork PR Stacks & Career Build/Mod Rollover

- **Native GitHub PR Stacks on `gnarlyman/viblivion` (`E:\ViblivionQA\worktrees\pool\stack_manifest.json`):**
  - Overlapping Ready PRs are chained via GitHub PR `--base` branches into 3 domain stacks (`stack:actor-save`, `stack:threading-render`, `stack:obse`) with `stack/up-*` mirrors (`upstream-open`) of open `new-coke/viblivion` PRs at the stack roots; disjoint Ready PRs target `main` (`standalone`).
  - `integration/qa-live` merges `staging/upstream-pr144` + the 3 stack tips + `standalone` Ready PRs (`qa-soaking`, `<= 12` concurrent `Oblivion64.exe` GPU cap across sweeps + AI play). Draft PRs (`needs-verification`, `fork-only`) are strictly excluded from stacks and `integration/qa-live`.
- **Career Rollover & Orthogonal Mod Manifests (`src/vibqa/play/career.py`):**
  - Certified `integration/qa-live` builds (`ops/certified_build.json`) roll active AI-play careers forward at their next save checkpoint with a 2-strike zero-save canary auto-rollback (`check_post_swap_canary`).
  - Per-career `mod_manifest` is orthogonal to `build_id` and strictly monotonic append-only (`append_mods`, `fork_career`) so saves remain load-order compatible across engine builds.
