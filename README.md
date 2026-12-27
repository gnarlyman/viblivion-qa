# viblivion-qa

Automated parity, regression, and differential verification suite comparing **Retail 32-bit `Oblivion.exe` (v1.2.0416)** against **[viblivion](https://github.com/new-coke/viblivion) (`Oblivion64.exe` — 64-bit Vulkan port)**.

`viblivion-qa` runs identical scripted gameplay scenarios across both engines in isolated sandboxes — never touching your `Documents\My Games\Oblivion` saves or `Oblivion.ini` — and diffs every run across four tracks:

1. **Visual Parity** — Per-frame SSIM, tile-max RMSE, HUD vs. 3D scene separation, shift- and photometric-compensated match scores, and audited stochastic ROI exemptions.
2. **State & Binary Save (`.ess`) Parity** — Frame-aligned player/camera/world telemetry plus full binary `.ess` save checkpoint diffs (globals, quests, player record, created forms, skill XP/levels, and seed-delta mutations).
3. **Audio & Config Parity** — `RendererInfo.txt` shader capability parity, audio playback/voice/music counters, console error detection, and player movement/magic stats.
4. **Stability & Vulkan RHI Health** — Process exit codes, expected frame/screenshot completion, stuck-frame detection, Vulkan validation/device-loss checks, and x64 PE import hygiene.

Beside the scripted scenarios, **[AI characters play the game on their own](#ai-play)**, from a new game on. They reach places and situations that no script covers, and they find crashes there.

### Side-by-Side, Blink & `Diff ×4` Inspection (`s_city_chorrol` · `f2699`)

Both engines run the same deterministic `60 Hz` input script and reach the steps of the Chapel of Stendarr in Chorrol with `0 px` camera offset (`Shift +0px`, `91.7%` frame match).

- **Side-by-Side (`1` / `Both`):** Retail 32-bit (`#482`) and `viblivion` 64-bit (`#897`) next to each other, with the 4-track scorecard, the timeline of captured frames, and the RGB values of both engines under the cursor:

![Compare page: Retail and viblivion side by side in s_city_chorrol at frame 2699](docs/assets/compare_side_by_side.webp)

- **Blink (`5` / `Blink`):** Alternates Retail and `viblivion` in place on the same pixel grid. Small differences show as movement: the clouds, the leaves, the outline of the character.

![Compare page: blinking between Retail and viblivion in s_city_chorrol at frame 2699](docs/assets/compare_blink.gif)

- **Amplified `Diff ×4` (`4` / `Diff ×4`):** Shows `4 × |Retail − viblivion|` per RGB channel. Equal areas turn black, such as the walls and the steps here. What is left are the red channel of the sky, the leaves, and single pixels along edges:

![Compare page: amplified difference in s_city_chorrol at frame 2699](docs/assets/compare_diff_x4.webp)

---

## AI Play

AI characters play `viblivion` with the ordinary controls: they create a character, take quests, talk, fight, loot, train, trade and look after their gear. The game runs headless, and the **AI Sessions** page shows every character live, with picture and sound.

![AI Sessions page: three characters playing live, with what each of them is doing, the use of the decision model and the finished sessions](docs/assets/ai_sessions.webp)

- **The game never pauses (`rt-play`).** A fast decision model picks each next move from a list of moves that are possible right now, in well under a second. A larger model plans ahead in the background. Both can be chosen, see [models and modes](docs/AI_PLAY_MODELS.md#play-without-pauses-rt-play).
- **A career, not a demo.** `vibqa play career` plays one character from the new game on. After a death or a dead end it goes on from an earlier save by itself ([how it works](docs/issues/AI-379/README.md)).
- **Every character has a moral compass.** One of the nine alignments, chosen once and kept for life. It decides which quests they take and whether they may steal ([AI-553](docs/issues/AI-553/README.md)).
- **It is a test of the game.** One character finished the main quest from a new game, over many sessions and with fixes to the harness in between ([AI-712](docs/issues/AI-712/README.md)). On the way the sessions find crashes in `viblivion` that scripts did not reach, for example [G-200](docs/issues/G-200/README.md). `vibqa crashes` lists each one with its place in the code and its dump.
- **Saves form a tree.** The harness saves at quest steps and after fights. Any save can start a new branch, and an interaction found in play can become a [repeatable scenario for both engines](docs/AI_PLAY_INVESTIGATION.md).

A click on a character opens the session: the live picture, what the character does and why, every step so far, and panels for goals, character, gear, tactics, incidents and the walkthrough.

![Watching one character: live picture, current action with its reason, health, and the steps so far](docs/assets/ai_watch.webp)

```powershell
# A new character that plays on its own. The same command continues it later.
uv run vibqa play career my_hero --build-id 1 --character own_choice --alignment chaotic_good `
  --decision-mode rt-play --driver codex-cli --model <planner model> --reasoning-effort low

uv run vibqa rt-play providers                       # Which decision and planning models are ready to use
uv run vibqa play stop <session>                     # Stop. The career goes on from its last save next time
uv run vibqa rt-play review <session>                # Where a session lost time: repeats, loops, long actions
```

AI play needs a `viblivion` build, the proxy from `vibqa build-shim`, a key for the decision model (**Settings** page or `GEMINI_API_KEY`) and a planner, for example an installed and signed-in `codex` or `claude`. You can also start a session in the WebUI under **AI Sessions → Start run**.

More: [models, limits and costs](docs/AI_PLAY_MODELS.md) · [navigation](docs/AI_PLAY_NAVIGATION.md) · [from play to a sweep scenario](docs/AI_PLAY_INVESTIGATION.md) · [open AI play issues](docs/ISSUE_TRACKER.md)

---

## Issue Tracker & Differential Sweep Reports

All triaged findings, upstream PR verifications, and baseline sweep metrics are tracked in **[`docs/ISSUE_TRACKER.md`](docs/ISSUE_TRACKER.md)** alongside full run reports in **[`docs/reports/`](docs/reports/)**:

- **Strict Domain Classification:** Every discrepancy is classified into **Game Issue (`viblivion`)** (64-bit pointer/struct bugs, Havok x64, Vulkan/HDR/shader parity, high-FPS simulation drift, `.ess` serialization), **Harness / QA Issue** (kept strictly inside `viblivion-qa`), **AI Play Issue** (the AI characters and their harness), or **Non-Issue** (x87-vs-SSE2 float boundaries or stochastic engine behavior).
- **Standalone In-Game Repros:** Every reported game bug includes standalone `Oblivion64.exe` reproduction steps (console commands / in-game actions from a standard save or new game — no QA harness required to reproduce), visual evidence, and linked `new-coke/viblivion` issues/PRs.

---

## Requirements (Windows)

- **Windows 10 / 11 (x64)** with a **Vulkan 1.2+** GPU
- **Python 3.11+** and **[uv](https://docs.astral.sh/uv/)** (recommended) or `pip`
- **The Elder Scrolls IV: Oblivion GOTY (v1.2.0416)** installed via **GOG** or **Steam**
  - *Steam note:* Retail 32-bit `Oblivion.exe` on Steam includes a `.bind` SteamStub wrapper that blocks standalone command-line launches. Use the DRM-free GOG `Oblivion.exe`, or unpack Steam's `Oblivion.exe` once with [Steamless](https://github.com/atom0s/Steamless) and point `retail_exe` in `config.toml` to the unpacked executable.
- **Visual Studio 2022 Build Tools** (*Desktop development with C++*, MSVC x86 + x64) — used by `vibqa init` to compile the bundled 32-bit Retail stand-in DLLs (`tools/retail_standins/`) and 64-bit Tier-2 SDL2 proxy shim (`tools/vib_shim/`).

---

## Quickstart (Windows)

```powershell
# 1. Install Python environment
uv sync

# 2. Auto-detect Oblivion, write config.toml, compile helper DLLs, sync scenarios, and run preflight checks
uv run vibqa init

# 3. Fetch the latest viblivion release (or register a local Oblivion64.exe — see below)
uv run vibqa fetch-release --tag latest

# 4. Start the WebUI + background job worker on http://127.0.0.1:8770
uv run vibqa serve
```

Open **http://127.0.0.1:8770** in your browser.

### Registering a Local `Oblivion64.exe` Build

If you already built `viblivion` locally or extracted a release archive, register it via the **Builds** tab in the WebUI or from the CLI:

```powershell
uv run vibqa register-build C:\path\to\Oblivion64.exe --label my-local-build
```

If you have a local `viblivion` C++ checkout configured via `viblivion_repo` in `config.toml`, `vibqa` can also build arbitrary git refs inside clean detached worktrees:

```powershell
uv run vibqa build --ref HEAD --label local-head
```

---

## Configuration

`vibqa init` generates `config.toml` in the repository root (git-ignored) and auto-detects Steam/GOG Oblivion installs from the Windows Registry and Steam library folders. See [`config.example.toml`](config.example.toml) for all fields:

| Key | Description | Default |
|---|---|---|
| `artifacts_root` | SQLite database, captured screenshots/saves, logs, and extracted builds | `./var` (or `VIBQA_HOME` env var) |
| `game_dir` | Oblivion install folder containing `Data\Oblivion.esm` and `.bsa` archives | Auto-detected (Steam / GOG) |
| `retail_exe` | Unpacked 32-bit v1.2.0416 `Oblivion.exe` for Retail Golden captures | `<game_dir>\Oblivion.exe` |
| `standins_dir` | Directory containing `d3d9.dll`, `dinput8.dll`, `dsound.dll`, `binkw32.dll` | `./tools/retail_standins/out` |
| `viblivion_repo` | Optional local `viblivion` git repo (for `vibqa build`, `audit-x64`, `audit-coverage`) | `../viblivion` |
| `web_host` / `web_port` | Bind address and port for `vibqa serve` | `127.0.0.1` / `8770` |

Run `uv run vibqa doctor` at any time (or open the **System** tab in the WebUI) to verify every path, DLL, and dependency.

---

## WebUI Overview

`uv run vibqa serve` starts both the FastAPI/SSE web interface and a managed background job worker (pass `--no-worker` if running `uv run vibqa worker` separately):

- **Board** — At-a-glance grid of every scenario's latest Retail vs. `viblivion` parity score, 4-track breakdown, changes since the previous run, and active queue strip.
- **Runs** — Chronological timeline of every Retail and `viblivion` run with expandable screenshot strips and direct comparison links.
- **Compare** — Select a scenario to open its latest saved comparison. Click the run pair to [browse earlier comparisons](docs/assets/compare_history.webp) for Retail or build-to-build results with scores and timestamps. New results for that scenario open automatically, even while you’re viewing an earlier pair. The **⋯** menu next to the score holds the re-run and recompute controls.
  Inspect frames side by side, blink, split-wipe, overlay or amplify differences by `4x`. The other tabs cover telemetry, `.ess` save diffs and RHI/audio health.
- **Motion Lab** — Plays two recordings in step, frame by frame, with a chart of how far the scenery moved. For stutter, jitter and other faults that a single screenshot cannot show.
- **Queue** — Live SSE job queue, single-scenario launcher, stored-run re-differ, and batch ETA tracking.
- **AI Sessions** — Watch the [AI characters](#ai-play) play live, look back at finished sessions, and start new ones.
- **Ops & Chat (`#ops` / `Ctrl+.`)** — Locked-viewport [Multi-Team Operations Command Center](docs/MULTI_TEAM_OPS.md) and global slide-over chat drawer connecting persistent `@agy-lead`, `@claude-lead`, and `@codex-lead` sessions with GFM Markdown streaming, 5-pool quota routing, reusable worktree leases, PR stack status, and live issue tracker previews.
- **Scenarios** — Full catalog of the scripted gameplay scenarios (about 350 in this repository), filterable by subsystem, coverage, and parity status.
- **Annotations** — Per-check classification ledger (`MATCH`, `INTENTIONAL`, `KNOWN_BUG`, `NEW_DIFF`, `REGRESSION`) with notes, scoped `max_delta` waivers, and issue/PR links.
- **Builds** — Fetch GitHub releases, register local `Oblivion64.exe` binaries, inspect x64 PE delay-load audits, and run **Compare Builds (A vs B)** regression summaries.
- **Performance** — Frame rates of finished runs, compared only with runs under the same load, and suspected slowdowns.
- **System** — Live environment and dependency preflight (`vibqa doctor`).
- **Settings** — Model providers and API keys for AI play, live video quality, and the folder for recordings.

Press `?` anywhere in the WebUI to view keyboard shortcuts (`1`–`7` view modes, `Space` hold-to-peek Retail, `←`/`→` frames, `[`/`]` scenarios, `N`/`Shift+N` diff regions, `Ctrl+Wheel` zoom).

---

## CLI Reference

```powershell
# Setup & diagnostics
uv run vibqa init                           # Generate config.toml, build helper DLLs, sync DB, run doctor
uv run vibqa doctor                         # Run environment & dependency preflight checks
uv run vibqa build-standins                 # Compile 32-bit Retail stand-in DLLs (tools/retail_standins)
uv run vibqa build-shim                     # Compile 64-bit Tier-2 SDL2 proxy shim (tools/vib_shim)

# WebUI & background worker
uv run vibqa serve                          # Start WebUI + managed background worker
uv run vibqa worker                         # Run standalone job worker loop

# Builds
uv run vibqa fetch-release --tag latest     # Download & PE-audit a GitHub release of new-coke/viblivion
uv run vibqa register-build <exe>           # Register an existing local Oblivion64.exe binary
uv run vibqa build --ref main               # Compile a git ref from local viblivion_repo in a clean worktree
uv run vibqa build --pr 34 --pr 35          # Merge & compile open GitHub PR(s) in an isolated worktree
uv run vibqa pe-audit <exe>                 # Static x64 PE import / delay-load / architecture check

# Running scenarios & sweeps
uv run vibqa run-ab s_look_around --shim --weather-sync
uv run vibqa capture-retail s_look_around --weather-sync
uv run vibqa run-viblivion s_look_around --shim --weather-sync
uv run vibqa sweep --shim --weather-sync    # Batch sweep across confirmed scenarios
uv run vibqa compare-builds 1 2 --shim --weather-sync   # Build A vs. build B, by their IDs

# Specialized differential & static audits
uv run vibqa cross-save C:\path\to\save.ess  # Load a save in the other engine and compare (--direction)
uv run vibqa micro-fuzz --seeds 25          # Automated OBScript / console command differential fuzzer
uv run vibqa audit-x64                      # Static C++ scanner for 64-bit pointer truncation & FPS-unlock hazards
uv run vibqa audit-coverage                 # Scenario coverage audit across menus, console commands & macros
uv run vibqa diff-images ref.png cand.png   # Standalone image comparator
uv run vibqa crashes                        # Every crash of the game: where, its dump, its issue

# Mods in scenarios
uv run vibqa mods list                      # Pinned mods, whether they are ready, and who uses them
uv run vibqa mods fetch                     # Download and unpack them with your Nexus account

# AI play (see "AI Play" above)
uv run vibqa play career <name> ...         # One character from a new game on, continued by the same command
uv run vibqa play start ...                 # One session with a goal, also from any save (--from-node)
uv run vibqa play nodes                     # List the saves that play has reached
uv run vibqa play investigate ...           # Repeat an interaction from play on both engines

# Multi-team operations, worktree leases & atomic issue tracker (see docs/MULTI_TEAM_OPS.md)
uv run vibqa ops status --refresh-quotas    # Queues, leases, 5-pool quotas, PR stacks & bridge liveness
uv run vibqa ops claim --owner <id> ...     # Claim a work order (+ optional worktree slot lease)
uv run vibqa ops complete <id> --receipt-json "@receipt.json"
uv run vibqa ops message <lead> --from <sender> --file -
uv run vibqa ops wait-jobs --all-active     # Block in one call until queued/running jobs finish
uv run vibqa lease list                     # Inspect the 6 reusable worktree pool slots
uv run vibqa tracker search "<query>"       # Search or atomically create/update ISSUE_TRACKER.md on main
```

### Harness Modes (`Tier-0` vs. `Tier-2 --shim`)

- **Tier-0 (Built-in Harness):** Uses `viblivion`'s native `Oblivion.ini` `[General]` harness keys (`sHarnessLoadSave`, `sHarnessConsole`, `sHarnessShots`, `fHarnessQuitAfter`). Zero DLL injection; exercises console/save/render scenarios.
- **Tier-2 (`--shim` / `Shim 60Hz`):** Deploys `vib_sdl2_shim.dll` alongside `SDL2_real.dll` to intercept `QueryPerformanceCounter` / `SDL_GetTicks` at a deterministic virtual `60 Hz` step, replay keyboard/mouse input frame-for-frame, and capture aligned `state.log` telemetry. Recommended for full interactive scenarios (menus, combat, dialogue, stealth, physics).
- **Headless rendering:** After `uv run vibqa build-shim`, CLI `--shim` runs, sweeps and UI **Shim 60Hz** jobs render into a hidden SDL window by default. Tier-0 stays visible. See [running in-engine repro scripts](docs/repro/README.md#running-through-the-qa-harness) for timed inputs and named screenshots. The normal Vulkan swapchain and present clock still run, so Windows requires a GPU and an interactive session. Set `$env:VIBQA_HEADLESS = '0'` before launching the runner to show the window for debugging. Remove the override with `Remove-Item Env:VIBQA_HEADLESS`. Check `headless_active` in the run summary for confirmation from the proxy.
- **`--weather-sync` (`Weather sync`):** Pins deterministic Clear weather (`fw 00038EEE 1`) and noon `GameHour` (`12.0`) on both engines to eliminate random cloud/sky drift.

---

## Optional Windows Background Services

To register the WebUI (`:8770`), background QA job worker, and standalone `multi-agent-bridge` + shared Antigravity server supervisor as persistent per-user Interactive Windows Scheduled Tasks (`viblivion-qa-web`, `viblivion-qa-worker`, and `viblivion-qa-bridge`):

```powershell
powershell -ExecutionPolicy Bypass -File .\service\install-service.ps1 -WithWorker -WithBridge
```

---

## Platform Support (Windows, Linux, macOS)

- **Windows 10/11 x64 (Primary — Full Support):** Supports Retail 32-bit Golden capture, `viblivion` Tier-0 and Tier-2 (`vib_sdl2_shim.dll`) execution, binary `.ess` diffing, static C++ audits, and the WebUI.
- **Linux & macOS (Offline Analysis, WebUI & Static Audits):**
  - The FastAPI WebUI (`vibqa serve --no-worker`), SQLite ledger, image comparator (`diff-images`), `.ess` save parser/differ, and static C++ scanners (`audit-x64`, `audit-coverage`, `pe-audit`) are pure Python and run natively on Linux and macOS for inspecting artifacts or auditing `viblivion` source code.
  - Full A/B game capture requires Windows because the Retail 32-bit reference oracle (`Oblivion.exe` v1.2.0416 + Win32 `d3d9`/`dinput8`/`dsound`/`binkw32` stand-ins) and the Win32/MSVC Tier-2 `SDL2.dll` proxy shim (`dbghelp` PDB telemetry, Win32 virtual clock hooks) target Windows PE/Win32 APIs.

---

## Development

```powershell
uv run pytest -q
uv run ruff check src tests tools
```
