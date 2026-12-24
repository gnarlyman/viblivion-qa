# Implementation spec • AI play proof of concept (`vibqa play`, session 1)

**Approved by the repository owner on 13 December 2026 · Harness / QA · QA Shim, QA Runner & Scripts**

This is the agreed first implementation that follows the three review passes in [AI_PLAY_DESIGN.md](AI_PLAY_DESIGN.md). It is a build specification. Where it differs from the design document, this file wins for session 1. Session 1 has been built; section 13 lists every place the implementation departs from the text below and why.

**Current model support.** See [selecting and evaluating a driver](AI_PLAY_MODELS.md). The session 1 driver list below describes the original implementation.

**Project objective.** [AI play tests the Viblivion port against Retail Oblivion](AI_PLAY_DESIGN.md#what-ai-play-tests). Session 1 established control of the player. [Section 17](#17-status-and-next-steps-15-december-2026) describes how autonomous play can grow sweep coverage.

## 1. Goal and scope

Launch one headless `Oblivion64.exe` in an isolated sandbox from a private copy of [weye.ess](../sandbox_config/Saves/weye.ess). Freeze the game between decisions. Let a configurable AI model choose one bounded physical action per turn from a small text observation. Deliver the action through the existing synthetic SDL input path, observe the result, and repeat until the AI leaves the Weye house through the front door.

**In scope for session 1**

- An opt-in turn gate in the QA shim.
- A `src/vibqa/play/` package and a `vibqa play` CLI.
- Three drivers: `mock`, `external`, `claude-cli`.
- A private judge for the Weye exit.
- A self-refreshing `timeline.html` viewer.
- Acceptance tests T1–T14 in section 10.

**Out of scope for session 1**

- Menus and dialogue clicking, navigation, combat, ESM parsing, quest routing.
- The WebUI, the DB `runs` table, worker jobs, concurrency.
- Retail live play, scenario distillation, the API driver.
- Any change to `..\viblivion`.

**Session 2 (not specified here):** menu clicks with a screenshot, a nearby-actor read, the 20-trial repeat screen if not finished, a WebUI page, the Anthropic API driver, and natural acceptance of Go Fish (`SQ09`).

## 2. Owner decisions

| # | Decision |
|---|---|
| 1 | Music is off in play sessions (`bMusicEnabled=0`). |
| 2 | The PoC driver model is Claude Opus 5.5 (`claude-opus-5-5`), configurable. |
| 3 | The game build is the latest `main` of the fork `gnarlyman/viblivion`. On 13 December 2026 fork `main` and upstream `main` were both `5a9f1a04a55175054060f31393f57e5cf2d162c3`. Confirm the SHA again before building and record it in the session manifest. |
| 4 | Both the start position and the start heading are randomized by the harness before the AI gets control, using ordinary synthetic mouse and movement-key input (section 6.3). The AI has to find the door from wherever it ends up. |
| 5 | The model may see in-game display names of the object under the crosshair. |
| 6 | This spec is recorded first. Implementation is a separate task for another agent. |

Standing requirements from the design reviews still apply: turn-based play, natural gameplay only, no console commands, no teleports, no direct camera or state writes, no injected items or quest stages, state preferred over screenshots, model identity configurable by role, all harness work in `viblivion-qa`.

## 3. Verified facts this design relies on

Checked by reading this repository, the engine source at `049b183` and archived run `V#8087` (`<artifacts_root>/artifacts/vib_run_8087`). The engine source was not re-read at `5a9f1a0`; re-check the cited lines if they have moved.

| Fact | Evidence |
|---|---|
| Frame order is `LimitFrame → appTimer.UpdateHiRes → HarnessTick → OBSE → Controls::Poll → IOManager::UpdateQueue → sim → render → present`. | `..\viblivion\src\Oblivion\Misc\Main.cpp:2387-2414` |
| With `sHarnessLoadSave` set and no `fHarnessQuitAfter`, `HarnessTick` reads the clock once every frame and never reaches its `DONE` state. | `..\viblivion\src\FpsUnlock.cpp:1145-1149` |
| The shim already detects that clock read by return address and drains the worker threads there, once per frame. | [vib_sdl2_shim.cpp](../tools/vib_shim/vib_sdl2_shim.cpp) `HkQPC`, lines 1424-1432 |
| The main-thread virtual clock is a function of `g_frame`, which advances only at present. | `VirtualQpcForFrame`, `HkVkQueuePresentKHR` |
| All sound effects and voice use `alBufferCallbackSOFT`, and the shim steps those sources once per present. They freeze with the game. | `AudioOpenAL.cpp:310`, shim `StepVirtualAudio` |
| Music is the exception: its own thread on a 20 ms real-time loop, and track end calls the same `rand()` gameplay uses. | `MusicMp3.cpp:95-161`, `AudioManager.cpp:2016, 3392` |
| `port::PumpEvents` is also called from load, movie and modal-message loops. Cell loads run inside one `OnIdle` call. | `ModelLoader.cpp:7448`, `Interface.cpp:2110`, `MoviePlayer.cpp:1063` |
| Scripted input is state based: a forward-only event cursor, key state array, and mouse deltas cleared on read. | shim `AdvanceInputScript`, `Shim_SDL_GetRelativeMouseState` |
| Look is `counts × fMouseSensitivity` with no frame-time scaling. At the sandbox default `0.0020` that is 500 counts per radian. `V#8087` shows −300 counts → −0.6000 rad five times. | `PlayerCharacter.cpp:5049-5101`, `shim_state.jsonl` |
| In `V#8087` the player never walks. It turns from yaw −0.0416 to 3.2416 rad and presses Space; the cell changes `000313B2` → `00007BC4`. | `shim_state.jsonl`, `shim.log` |
| `InterfaceManager` offsets, matched in three EXE/PDB pairs by review pass 3: `cMenuMode +0x10`, `bLockMenuModeForFade +0x11`, `pActivateRef +0x150`, `iEnterStack[10] +0x170`. Not yet validated at runtime. | [AI_PLAY_DESIGN.md](AI_PLAY_DESIGN.md) pass 3 |
| Menu mode values: 1 game, 2 menu, 3 entering, 4 leaving, 5 first pass. | `InterfaceManager.h:150-157` |
| `pActivateRef` is refreshed only in game mode (pick length 150 units) and is stale in menus. | `PlayerCharacter.cpp:4898`, `InterfaceManager.cpp:2775` |
| An interior↔exterior door triggers an autosave named `autosave` (`bSaveOnTravel=1` in the sandbox INI). | `TESObjectDOOR.cpp:1365`, [Oblivion_default.ini](../sandbox_config/Oblivion_default.ini) |
| The PDB resolver has no EXE/PDB match check and returns `{}` on any failure. | [viblivion_runner.py](../src/vibqa/runners/viblivion_runner.py) `_resolve_pdb_rvas_for_exe` |
| No API keys are set in this environment. `claude` and `codex` CLIs are installed. `claude -p` runs on the subscription login when no key is set. | Environment check; Claude Code CLI reference and authentication docs |

Weye identities (review pass 3): interior cell `000313B2`, exterior cell `00007BC4`, front door ref `00031412` (base `000253B0`, linked to `00031571`), Aelwin `00185FE1`.

## 4. Architecture

```text
vibqa play start ─► play/session.py ─► sandbox + Oblivion64.exe (shim, headless)
                        │   ▲                    │
              Driver.decide()                    │ turn gate at HarnessTick
                        │   │                    ▼
                        ▼   └──── mailbox: obs_<seq>.json ◄── shim
                 action JSON ───► act_<seq>.txt ────────────► shim
                        │
                        └─► turns.jsonl, frames/, timeline.html, judge
```

- One session process owns one game process. It is not a DB run and does not call `run_viblivion_scenario`.
- The shim knows nothing about JSON actions or models. It receives the existing script verbs.
- The driver sees only the model-facing observation. The judge sees everything.

## 5. Shim changes ([vib_sdl2_shim.cpp](../tools/vib_shim/vib_sdl2_shim.cpp))

Everything is enabled only when `VIBQA_TURN_DIR` is set. With it unset, none of the new code may run, and scripted runs must behave exactly as before.

### 5.1 Environment

| Variable | Meaning |
|---|---|
| `VIBQA_TURN_DIR` | Mailbox directory. Enables turn mode. |
| `VIBQA_TURN_OWNER_PID` | Session process ID. The game quits if it dies. |
| `VIBQA_TURN_HOLD_TIMEOUT_S` | Longest wait for an action. Default 900. |

Turn mode requires `VIBQA_DRAIN=1`, a resolved `harness_tick` range, `im` and `pPlayer` RVAs. (`iRHIWorkerThreads=0` was needed too until [AI-373](issues/AI-373/README.md).) If any is missing, log the reason, write `gate_error.json` to the mailbox and push `SDL_QUIT`.

### 5.2 Gate location and turn cycle

Add `TurnGate()` in `HkQPC`, called on the line after `DrainWorkers()` under the same once-per-frame guard, only after the world anchor. A gate pass is one real game frame.

1. **Hold.** When no turn is active: sample state, write `obs_<seq>.json` (temp file, then rename), then wait.
2. **Wait loop.** Every 2 ms check for `act_<seq>.txt`. Every 50 ms call the real `SDL_PumpEvents` so Windows does not mark the window unresponsive. Check `stop` in the mailbox, the owner process, and the hold timeout.
3. **Start.** Parse the action file. Append its events to the existing event array at `ScriptRelFrame() + 1 + offset`, so they are delivered by the normal `AdvanceInputScript` path on the next frame.
4. **Run.** Each gate pass decrements the frame budget and checks the stop conditions.
5. **End.** When the budget reaches zero or a stop condition fires: drop every unfired event, synthesize key-up and button-up for anything still down, and clear pending mouse deltas.
6. **Settle.** Keep running neutral frames while `cMenuMode` is 3, 4 or 5 or the fade lock is set, up to 300 frames.
7. **Capture frame.** Run one more neutral frame and capture it at present to `frame_<seq+1>.bmp` in the mailbox.
8. **Hold again** at the next gate with `seq + 1`. The image and the sampled state describe the same frame.

Cell loads never pass the gate, so a turn that opens a load door ends at the first gate after the load.

### 5.3 Action file grammar (session → shim)

Plain text, one directive per line. Input lines reuse the existing script verbs with a frame offset from the start of the turn.

```text
turn 17
frames 45
stop_on_target 1
0 mouse_move -100 0
1 mouse_move -100 0
0 key_down 0x11
44 key_up 0x11
end
```

- Extract the per-line body of `LoadInputScript` into `ParseScriptLine(line, baseFrame)` and use it for both the startup script and turn files. Scripted behaviour must not change.
- Allowed verbs in turn files: `key_down`, `key_up`, `mouse_move`, `mouse_button`. Reject `text`, `face`, `clipboard`, `alt_f4`, `pad_axis` and anything else.
- `frames` is 1–600. `turn` must equal the current sequence number; any other file is ignored and logged.
- A file without `end` is treated as incomplete and re-read.

### 5.4 Stop conditions

Evaluated at each gate pass against the values at turn start.

| `stop_reason` | Condition |
|---|---|
| `completed` | Frame budget used. |
| `menu_opened` / `menu_closed` | `cMenuMode` became not 1, or returned to 1. |
| `cell_changed` | Player parent cell form ID changed. |
| `target_changed` | Activate target form ID changed, only when `stop_on_target 1`. |
| `settle_timeout` | Appended when the 300-frame settle cap was hit. |
| `invalid_sample` | A required read failed or returned an invalid pointer. |

### 5.5 Observation file (shim → session)

One JSON object written with `_snprintf_s`, like `EmitStateTelemetry`. Reuse `SamplePdbStatePod` and add four reads from `InterfaceManager`: fade lock, `iEnterStack` top, and `pActivateRef` followed to its form ID, base form ID and base form type using the existing form offsets. All reads stay inside the existing SEH guard.

```json
{"v":1,"seq":5,"frame":842,"world_frame":720,"stop_reason":"target_changed",
 "frames_run":12,"mode":1,"fade_lock":0,"top_menu":0,
 "cell_id":"0x000313B2","cflags":17,
 "pos":[-2.229,-147.048,-79.315],"rot":[0.0,4.2168],
 "target":{"ref":"0x00031412","base":"0x000253B0","form_type":24},
 "hp":43.0,"mp":70.0,"fatigue":150.0,
 "delivered":{"key_down":0,"key_up":0,"mouse_dx":-600,"mouse_dy":0,"forced_release":0},
 "valid":{"player":true,"cell":true,"im":true,"target":true}}
```

- `target` is `null` when nothing is under the crosshair or `mode` is not 1.
- Never write a pointer value.
- Omit optional fields that could not be read; do not write zeros in their place.

### 5.6 Capture

Add a path-taking variant of `vkcap::CaptureBeforePresent` and call it for the capture frame. This path is not used by the current runner, so verify it under headless first. If it fails, fall back to the game's own screenshot key and note the fallback in the manifest.

### 5.7 Exit paths

On owner death, hold timeout, a `stop` file or a gate error: release all inputs, log the reason, push `SDL_QUIT` through the existing exit path.

## 6. Python package `src/vibqa/play/`

### 6.1 Files

| File | Responsibility | Est. lines |
|---|---|---|
| `protocol.py` | Observation and action schemas, validation, unit conversion, action → turn-file compiler. | 200 |
| `session.py` | Sandbox, launch, mailbox loop, start pre-roll, watchdogs, stop and pause, artifacts. | 350 |
| `symbols.py` | Wrap `_resolve_pdb_rvas_for_exe`; add the EXE/PDB identity check and a capability manifest. | 100 |
| `drivers.py` | `Driver` interface plus `mock`, `external`, `claude-cli`. | 200 |
| `judge.py`, `goals/weye_exit.json` | Private success predicate; display-name fixture. | 100 |
| `viewer.py` | Regenerate `timeline.html`; convert BMP to PNG with Pillow. | 120 |

Also change [config.py](../src/vibqa/config.py) (a `[play]` table) and [cli.py](../src/vibqa/cli.py) (the `play` subcommands), about 120 lines.

### 6.2 Reuse

Use unchanged: `write_instance_ini`, `create_junction`, `safe_remove_sandbox`, `kill_process_tree`, `_resolve_pdb_rvas_for_exe`, `pdb_rvas_env_value`, `parse_ess`, `build_shim.py`. Follow the sandbox and launch pattern of `_stage_common_sandbox` and `_build_viblivion_launch` in [cross_save.py](../src/vibqa/runners/cross_save.py). Do not refactor `run_viblivion_scenario`.

### 6.3 Session lifecycle

1. **Preflight.** Resolve the build. Run the symbol check. Refuse to start if the PDB is missing, its GUID and age differ from the EXE's CodeView record, or a required symbol is absent. Check that no sweep or batch is running (`GET /api/batches`, `GET /api/active`, `Get-Process Oblivion*`).
2. **Sandbox.** `<artifacts_root>/sandboxes/ai_<session_id>` with a private copy of `weye.ess`, the shim as `SDL2.dll`, plugins list and Data junction.
3. **INI.** `sHarnessLoadSave=weye`, `fHarnessLoadDelay=1.5`, `bHarnessAlwaysActive=1`, `bHarnessGodMode=0`, `fHarnessGameHour=-1`, `Display:iRHIWorkerThreads=1` (0 until [AI-373](issues/AI-373/README.md)), `Display:iMaxFPS=0`, `Audio:bMusicEnabled=0`, 640×480. No `fHarnessQuitAfter`, `sHarnessConsole` or `sHarnessShots`.
4. **Environment.** `VIBQA_SHIM_ENABLED=1`, `VIBQA_HEADLESS=1`, `VIBQA_SHIM_FPS=60`, `VIBQA_ANCHOR_MODE=world`, `VIBQA_DRAIN=1`, `VIBQA_PDB_RVAS`, `VIBQA_SHIM_LOG`, and the three `VIBQA_TURN_*` variables. No `VIBQA_INPUT_SCRIPT`, `VIBQA_EXIT_FRAME`, load pause or Retail clock.
5. **First observation check.** The first observation must match the cell and position `parse_ess` reads from the seed save. If not, stop with `symbols_invalid`.
6. **Start randomization (pre-roll).** Before the model sees anything, the session plays a seeded random walk through the same input path the model uses. No position or camera value is written.
   - From `rng(start_seed)` draw 3 to 6 steps. Each step is a `look` of a random yaw in −180…180° followed by a `move forward` of 300…1500 ms. Finish with one more random `look`.
   - Pre-roll never sends activate, jump or any other key.
   - Bumping into walls or furniture is expected and fine.
   - Accept the start only if the final observation is in game mode, in cell `000313B2`, and the door is not already the activate target. Otherwise restart the game and try `start_seed + 1000`, at most three times, then fail with `preroll_failed`.
   - Record the seed, every pre-roll step, the resulting position and heading, and the straight-line distance from the save's spawn point in the manifest.
   - `--start-seed none` skips the pre-roll (used by the transport tests and the fixed-input control).
   - The model's first observation is the state after the pre-roll. Pre-roll turns are stored in `turns.jsonl` with `actor: "harness"` and are never shown to the model.
7. **Turn loop.** Read observation → build the model-facing copy → `driver.decide()` → validate → compile → write the action file → wait for the next observation → append to `turns.jsonl` → update `status.json` and `timeline.html` → run the judge. Between turns, honour `control.json` (`pause`, `resume`, `stop`).
8. **Limits.** `max_turns` (default 80), `max_active_ms` of virtual time, a wall-clock limit, and a driver timeout (default 120 s per call).
9. **End.** Write the `stop` file, wait for a clean exit, then `kill_process_tree` if needed. Copy logs and any `autosave.ess`. Write `result.json`. Remove the sandbox unless `--keep-sandbox`.

Every exit path, including exceptions and Ctrl+C, must leave no `Oblivion64.exe` process and a terminal `result.json`.

### 6.4 Artifacts

`<artifacts_root>/ai_sessions/<session_id>/` (the name `play/` is already used by a manual-play install):

```text
manifest.json     build SHA, EXE and shim hashes, PDB identity, model, prompt hash, start seed and pre-roll, INI, env
status.json       live state for the viewer and `vibqa play status`
turns.jsonl       one record per turn: observation, decision, compiled inputs, delivery, result
driver_io.jsonl   prompt, raw reply, usage and latency per model call
mailbox/          obs_*.json, act_*.txt, frame_*.bmp
frames/           t0000.png ...
timeline.html     self-refreshing viewer
shim.log, Harness.log, vib_stdout.log, saves/
result.json       verdict, stop reason, counts, tokens
```

### 6.5 CLI

```powershell
uv run vibqa play start --build-id <N> --goal weye_exit --driver claude-cli --start-seed 3
uv run vibqa play start --build-id <N> --goal weye_exit --driver mock --mock-plan scan_then_activate
uv run vibqa play start --build-id <N> --goal weye_exit --driver external
uv run vibqa play status <session_id>
uv run vibqa play act <session_id> '{"action":{"type":"look","yaw_deg":-60}}'
uv run vibqa play pause <session_id>
uv run vibqa play stop <session_id>
```

### 6.6 Config

```toml
[play]
max_turns = 80
driver_timeout_s = 120

[play.roles.driver]
provider = "claude-cli"
model = "claude-opus-5-5"
```

## 7. Model-facing protocol

### 7.1 Observation `vibqa.play.obs.v1`

The session converts the shim sample into this smaller object. Angles are degrees. Form IDs are eight hex digits without a prefix.

```json
{"v":1,"turn":4,"stop_reason":"target_changed","t_ms":2350,
 "mode":"game","menu":null,
 "cell":"000313B2","interior":true,
 "pos":[-2.2,-147.0,-79.3],"yaw_deg":241.6,"pitch_deg":0.0,
 "target":{"ref":"00031412","type":"DOOR","name":"Wooden Door"},
 "hp":43.0,
 "last":{"action":"look","asked_yaw_deg":-60,"got_yaw_deg":-60.0,"frames":12}}
```

| Field | Decision it enables |
|---|---|
| `yaw_deg`, `pitch_deg`, `pos` | How far to turn; whether a move worked. |
| `cell`, `interior` | Whether the player is outside yet. |
| `mode`, `menu` | Whether game controls work; which menu interrupted. |
| `target` | What pressing activate would do. |
| `hp` | Not needed for Weye; included when valid because it is already sampled. |
| `last` | Whether the previous action did what was asked. |

`name` comes from the `names` table in `goals/weye_exit.json`: a reviewed map from ref or base form ID to the in-game display name. An unknown ID gives `name: null`. `type` comes from a small form-type table. The goal's success conditions and the door's identity are never sent to the model.

### 7.2 Action `vibqa.play.act.v1`

```json
{"action":{"type":"look","yaw_deg":-60,"stop_on_target":true},
 "why":"No door in view yet; keep scanning left.",
 "note":"scanned 0 to -120"}
```

| `type` | Parameters and bounds | Compiled by authored code to |
|---|---|---|
| `look` | `yaw_deg` −180…180, `pitch_deg` −60…60, `stop_on_target` (default true) | `mouse_move` at ≤100 counts per frame, 500 counts per radian. |
| `move` | `dir` in `forward`, `back`, `left`, `right`; `ms` 50…3000; `stop_on_target` (default false) | Key down at frame 0, key up at the last frame. |
| `activate` | none | Space down then up; budget 180 frames. |
| `wait` | `ms` 50…5000 | Neutral frames. |
| `press` | `key` in `pov`, `ready`, `jump`, `sneak` | One tap. |
| `done` | `claim` (text) | Ends the session; the judge decides. |
| `give_up` | `reason` (text) | Ends the session as failed. |

- `why` is at most 25 words. `note` is at most 40 words and is passed back next turn as the model's scratchpad. These are the only model text stored. No reasoning trace is requested or recorded.
- Keys map through a fixed table of default bindings (forward `0x11`, back `0x1F`, left `0x1E`, right `0x20`, activate `0x39`, pov `0x13`, ready `0x21`, jump `0x12`, sneak `0x1D`). Confirm against `controls.cpp` defaults.
- No action names a target, a destination or an object. Anything that knows where the door is would be a script.
- No key stays down across turns.

### 7.3 Validation

Validate every reply in Python: known `type`, required fields, numeric bounds, no extra keys. On failure send one repair request containing the error text. A second failure becomes a recorded `wait` of 250 ms. Three consecutive invalid replies end the session as `driver_invalid`.

## 8. Drivers

```python
class Driver(Protocol):
    def decide(self, request: DecisionRequest) -> Decision: ...
```

`DecisionRequest` holds the goal text, the fixed rules text, the last eight turn summaries, the scratchpad note and the current observation. `Decision` holds the parsed action, `why`, `note`, raw reply, usage and latency.

| Driver | Behaviour |
|---|---|
| `mock` | Deterministic. Plans: `noop`, `fixed_list` (from a file), `scan_then_activate` (a rule that turns until the target type is `DOOR`, then activates), `stale` (wraps another driver but always passes the turn-0 observation), `bad_replies`. |
| `external` | Writes `pending.json` and blocks until `vibqa play act` supplies a reply. A person or any agent session can play. |
| `claude-cli` | One `claude -p` subprocess per turn: `--model <model> --system-prompt <rules> --disallowedTools "*" --max-turns 1 --json-schema <schema> --output-format json`, user prompt on stdin. Read `structured_output`, usage and `total_cost_usd`. Never pass `--bare` (it skips the subscription login). |

Prompts are stateless: the same system prompt every turn, then goal, recent turns, note and observation. Prompt size does not grow with session length. Credentials are never written to the repo or artifacts.

**Driver system prompt (v1).** Store it as `play/prompts/driver_v1.txt` and record its SHA-256 in the manifest.

```text
You are playing The Elder Scrolls IV: Oblivion through a turn-based control interface.
The game is frozen while you decide. Each turn you receive a JSON observation and reply
with exactly one JSON object naming one action. The game then runs that action and
freezes again.

Observation fields:
- mode: "game" (normal controls work) or "menu" (they do not).
- cell, interior: where you are. pos: x, y, z in game units.
- yaw_deg: compass heading, 0-360. pitch_deg: negative looks up, positive looks down.
- target: the object under your crosshair within reach, or null. Pressing activate acts on it.
- last: what your previous action actually did.
  If pos did not change after a move, something is in the way.
- stop_reason: why the last action ended.

Actions:
- look: turn by yaw_deg (negative = left) and pitch_deg. Ends early if the target changes.
- move: walk forward, back, left or right for ms milliseconds.
- activate: use the current target.
- wait: let ms milliseconds pass.
- press: tap pov, ready, jump or sneak.
- done: you believe the goal is complete. give_up: you cannot make progress.

You see only what is in the observation. Nothing tells you where things are; find out by
looking around and watching how target changes. Activating the wrong object counts
against you, so check target before you activate. Reply with "action", a "why" of at
most 25 words, and an optional "note" of at most 40 words that is shown to you next turn.
```

Goal text for `weye_exit`: `Leave this house through its front door and stand outside.`

## 9. Judge and viewer

**Judge (`weye_exit`, private).** Pass requires all of:

- the first observation is in cell `000313B2`;
- exactly one `activate` action was issued while `target.ref` was `00031412`;
- zero `activate` actions were issued on any other non-null target;
- the cell changed from `000313B2` to `00007BC4` on that turn;
- ten consecutive valid samples in `00007BC4` with `mode` 1 followed (the session issues `wait` turns of its own after the model says `done` or after the cell change);
- no invalid sample, forced stop or human `act` in the session.

Missing evidence gives **unverified**, never passed.

**Viewer.** `timeline.html` is a static file rewritten after every turn with `<meta http-equiv="refresh" content="2">` and relative image links, so it opens from disk with no server. It shows: goal, session state, model, turn number, virtual time, tokens and cost so far, the latest frame, the current observation, the chosen action with its `why`, the compiled inputs, the delivered counts, the state change, and a scrolling table of all turns with thumbnails.

## 10. Acceptance tests

Run in order on an idle host. Stop at the first failure. Each claim is separate. T2–T10 use `--start-seed none` so their numbers are comparable between runs.

| # | Test | Pass | Claim |
|---|---|---|---|
| T1 | PDB missing; PDB from another build | Session refuses to start with a named reason; no game process is left. | Safety |
| T2 | No-op turn of 30 frames | Pose unchanged; `frames_run` is 30; next hold reached; frame image written. | Transport |
| T3 | `look` −60° then a no-op | Yaw changes −60° ± 0.5°; `mouse_dx` is −524 ± 1; zero change on the no-op. | Transport |
| T4 | One fixed action list with holds of 0, 0.5, 2 and 10 s, three repeats each | Observation traces at 0.5–10 s fall within the spread of the 0 s repeats. A systematic shift is recorded as a limitation and does not block T5–T14. | Reproducibility |
| T5 | `move forward` 500 ms then a no-op | Position advances; key is up at the hold; no drift on the no-op. | Transport |
| T6 | Twenty mixed turns from `fixed_list` | Every `IN` line in `shim.log` maps to exactly one action; zero duplicates; zero `forced_release`. | Transport |
| T7 | Driver delays one reply by 5 minutes | Same result as T3; window stays responsive; no timeout. | Transport |
| T8 | `stop` while forward is held mid-turn | Keys released; clean quit; no orphan process; terminal `result.json`. | Lifecycle |
| T9 | Kill the session process during a hold | The game exits by itself within 10 s. | Lifecycle |
| T10 | `bad_replies`: malformed JSON, out-of-range values, unknown action | Each rejected before any action file is written; ends `driver_invalid` after three. | Safety |
| T11 | Fixed input (−1500 counts, Space) with `--start-seed none`, then from five seeded random starts | Passes from the unrandomized start; fails from the random starts. | Control |
| T12 | `scan_then_activate` with activation disabled | Zero exits. | Control |
| T13 | `stale` wrapped around the real model, five seeded random starts | Clearly fewer passes than T14. | Control |
| T14 | Model-driven Weye exit, five seeded random starts (position and heading), four runs each | Provisional target: at least 14 of 20 judged passed within 80 turns, and passes on starts T11 misses. Report every run, including turns used and where failures got stuck. The threshold is uncalibrated; see section 11. | AI gameplay |

For session 1, T14 may be delivered as one complete judged run with its trace, with the 20-run screen as the first item of session 2.

Not claimed by any test here: Retail parity, real-time play, menu handling.

## 11. Risks and open items

| Risk | Handling |
|---|---|
| With a random start position the model must walk to the door, but it senses only its own position, heading and the object within 150 units under the crosshair. It has no view of walls or furniture. This may take many turns or fail. | Run it as specified first and keep the failed traces. Do not add hints. If it cannot solve the room, the candidate additions for session 2 are a per-turn screenshot to the model or a list of nearby objects; both change what the PoC claims and need owner sign-off. |
| Freezing may shift outcomes through real-time worker wake-ups or real clock reads on workers (H-81, H-170, H-178). | T4 measures it. If a shift is systematic, findings from play need unpaused confirmation. |
| The on-demand Vulkan capture path is unused by the current runner. | Verify first; fall back to the game's screenshot key. |
| `InterfaceManager` offsets are unvalidated at runtime, and the build at `5a9f1a0` was not one of the three PDBs checked. | The first-observation check, pointer validation, and a manual check that `target` is the door at the scripted heading. |
| The save may start in third person with fists raised (the scripted run presses R and F first). | Leave it to the model; `press pov` and `press ready` exist. Note the result. |
| Aelwin may interrupt. H-11 was a snag at the gate outside, not a forced dialogue indoors. | A menu opening ends the turn as `menu_opened`. Session 1 has no menu actions, so the run would end `give_up`; record it as a finding for session 2. |
| `claude -p` overhead and plan-limit use per call are unmeasured. | Record usage per call in `driver_io.jsonl` and report totals. |
| Shipping builds without a PDB cannot be played (H-129). | Out of scope; build from source. |

## 12. Repository rules that apply

- Follow [AGENTS.md](../AGENTS.md): PowerShell 5.1, `.\.venv\Scripts\python.exe`, one heavy job at a time, no orphaned processes, no recurring launchers.
- Never modify `..\viblivion`, the user's `Oblivion.ini`, or the game install.
- Never change the default Retail stand-in bytes.
- Log any defect noticed along the way in [ISSUE_TRACKER.md](ISSUE_TRACKER.md).
- Verify with `.\.venv\Scripts\python.exe -m pytest -q` and `.\.venv\Scripts\ruff.exe check src tests`.

## 13. Session 1 implementation notes and deviations

Built and run on build 135 (`main-5a9f1a0-play`, fork main = upstream main `5a9f1a04a55175054060f31393f57e5cf2d162c3`, PDB `8B6E76D1-A35C-4A38-839E-3F5B5774B14C` age 1). Each change below is the smallest one that keeps the intent of the section it amends.

| # | Section | Spec said | Implemented | Why |
|---|---|---|---|---|
| D1 | 5.2 step 3 | Events at `ScriptRelFrame() + 1 + offset`, delivered "on the next frame" | Events at `ScriptRelFrame() + offset` | `HarnessTick` (the gate) runs before `Controls::Poll` in the same frame (`Main.cpp`: LimitFrame → UpdateHiRes → `bhkWorld::SetDeltaTime` → FrameStats → HarnessTick → ProfMark → `Repro::Update` → OBSE → Poll), so offset 0 is already delivered in the gate's own frame. `+1` would waste a frame per turn and leave frame 0 of each turn input-free. T6: every `IN` line lands at its compiled offset. |
| D2 | 5.2 step 6, 5.4 | Settle while `cMenuMode` is 3, 4, 5 or the fade lock is set; stop order not fixed | Also settle while the top menu is the loading menu (`eLoadingMenu`, 1007); `cell_changed` is checked before `menu_opened` | Walking through a load door changes the cell and shows the loading menu (mode 2) together. Without this the turn ended `menu_opened` and the model saw `"mode":"menu"` after a correct exit (first T11 run, `T11_none`). Matches "a turn that opens a load door ends at the first gate after the load". |
| D3 | 9 | Ten consecutive valid mode-1 samples in `00007BC4` "followed" | The run starts at the first mode-1 sample after the exit turn; menu-mode samples in the exit cell before it are skipped. The session's confirm waits continue (cap 30) until ten exist | A loading screen still up at the first post-exit hold broke the run at once, so a correct exit was judged unverified (`T11_none`). A menu after the run has started still breaks it. |
| D4 | 7.2 `look` | `mouse_move` at ≤100 counts per frame | Same, plus one neutral frame after the last motion | Gives the game one full frame at the final heading before the turn ends, so the activate target sampled at the hold reflects that heading. A design margin, not a measured engine requirement. |
| D5 | 5.5 | Fields as listed | Added `settle_frames`, `capture{file, ok}`, `delivered.btn_down/btn_up`; `hp`/`mp` omitted (see H-189) | `settle_frames` and `capture` are needed to audit settle and capture; `hp`/`mp` cannot be read because the PDB resolver does not supply the GMST RVAs the shim needs. Omitting them is what 5.5 asks for unreadable fields. |
| D6 | 5.2, 5.7 | `obs_<seq>.json`, `act_<seq>.txt`, `frame_<seq+1>.bmp` | Six-digit zero-padded names (`obs_000003.json`); the shim also writes `reject_<seq>.json` for a rejected act file and `shim_exit.json` (`reason`, `seq` = next hold's sequence number, `frame`, `released`) on every exit path | Sortable names; the session needs to tell a rejected file and the exit reason from a timeout. |
| D7 | 5.1 | Gate errors for missing drain, harness tick range, RVAs, `iRHIWorkerThreads=0` | Also `offset_missing`, `input_script_set`, `boot_anchor`, `owner_not_found`; "effective `iRHIWorkerThreads=0`" is checked as `rhi_worker_present` (present called off the main thread) | The INI value is not readable from the shim; present-thread identity is the effective check. A startup input script or boot anchor would collide with turn events. |
| D8 | 6.3 step 4 | `VIBQA_PDB_RVAS` | RVAs including thread procs and the PDB struct offsets (`off_im_mode`, `off_im_fade`, `off_im_activate_ref`, `off_im_enter_stack`, form and reference offsets); `harness_shots` excluded | Offsets come from the build's own PDB (dbghelp type info) rather than shim defaults; all matched the spec values on build 135. |
| D9 | 7.2 | Keys "confirm against `controls.cpp` defaults" | Confirmed against `sandbox_config/Oblivion_default.ini` `[Controls]`, which the sandbox INI is built from | The INI is what the launched game actually reads; values match the table. Pitch sign checked in code (`ModLooking`: `Angle.x += dy·sens`) and at runtime (T6 turn 3: +10° gives more floor). |
| D10 | 8 | `--disallowedTools "*" --max-turns 1` | `--tools "" --setting-sources "" --max-turns 2 --no-session-persistence`, plus `--model`, `--system-prompt`, `--json-schema`, `--output-format json`; `claude.exe` called directly with `CLAUDECODE*`, `CLAUDE_CODE_*`, `CLAUDE_PID` removed from the environment | `--disallowedTools "*"` also denies the structured-output tool, and structured output takes two model turns; `--setting-sources ""` keeps user and project memory files out of the model's context. |
| D11 | 6.5 | `vibqa play stop` | Writes `control.json` and also the mailbox `stop` file; a stop that lands mid-turn ends the session `stopped` (forced) | `control.json` is only read between turns; T8 needs a stop during a held key. |
| D12 | 6.3 step 6 | Restart with `start_seed + 1000` | Attempt *a* uses `start_seed + 1000·a`; each rejected attempt's mailbox, frames and shim log are archived as `*_attempt<a>` | Keeps every attempt's evidence; frames of a later attempt no longer overwrite an earlier one. |
| D13 | 6.4 | Sessions under `<artifacts_root>/ai_sessions/` | Same; T4 adds `--hold-delays` (one value: every hold; a list: per act) and T13 adds `--stale-inner claude-cli` | Needed to run T4 and T13 through the CLI. |
| D14 | 10 T5 | "No drift on the no-op" | The first no-op after a move shows the character's deceleration (2.77 units over 30 frames, `T5_b`); the second no-op moves 0.00 | Release is verified by the `IN` key-up inside the move turn and zero `forced_release`; residual motion is game deceleration, not a held key. |
| D15 | 6.3 | Every exit path leaves a terminal `result.json` | Holds for normal ends, errors, `stop` and Ctrl+C. A hard-killed session process (T9) cannot write it or remove its sandbox; the game still quits by itself (`owner_died`) | Not possible from inside a killed process. Session 2: let `vibqa play status` mark such sessions and clean the sandbox. |

### 13.1 Acceptance results (build 135)

T1–T13 passed; T4 found no shift between 0, 0.5, 2 and 10 s holds (12 identical traces). T14 with `claude-opus-5-5`: 13 of 20 judged passed within 80 turns (provisional target 14), passes on every seed T11 misses, zero activations of anything but the door; $19.90 for 994 model turns. Details, session IDs and evidence: [AI-2](issues/AI-2/README.md).

Fixes made during acceptance, beyond D1–D15: `claude-cli` creates its working directory; transport failures (launch failed, empty output) are retried three times and end the session `driver_error`, never counting as invalid replies; rejected pre-roll attempts keep their frames.

## 14. Session 2 proposal: how the model knows where to go

**Proposed on 14 December 2026. Build order steps 1–2 (senses, `go_to`, Gate R1) built the same day at the owner's request "complete the next phase"; section 15 records what was built, how it departs from this text, and the results. Steps 3–6 are not built. Items still marked *unverified* have not been checked in the shim or at runtime.**

### 14.1 What session 1 showed

All 7 failed T14 runs never had the door under the crosshair; all 13 passes activated it within two turns of first seeing it. About 85% of model turns were blind `look` scans. The model can act. It cannot find. Session 1 tested the sensing gap as an open question (section 11, first risk) instead of designing for it. Every step below therefore has to name the source that tells the model where to go, before it is built.

### 14.2 The rule

A human player finds things three ways: the HUD tells them (compass, quest marker, journal), they see it, or they were told (dialogue, a walkthrough). The model gets the same three, as text, each labelled by tier so a result always says what the model was given.

| Tier | Source | What the model receives | Engine basis |
|---|---|---|---|
| H (HUD) | Compass quest markers | For each marker: bearing relative to the player's heading and `through_door` (the marker points at a load door on the way, the red arrow). No distance, as on the HUD. | The HUD builds its compass icons from `pPlayer->GetCurrentTargetList()`; a target in another cell is replaced by `GetClosestLoadDoor()`, found by the game's own pathfinder (`HUDMainMenu.cpp:724-782`, `PlayerCharacter.cpp:4258-4281`, `PlayerCharacter.h:1551-1552`). The shim reads the same list. *Unverified:* x64 offsets from the PDB. |
| H | Bars and messages | `hp`, `mp`, `fatigue`, breath when underwater, the last HUD message ("Quest updated", item added). | Needs [H-189](issues/H-189/README.md) fixed first. Breath and message read *unverified*. |
| H | Journal | Active quest name and current journal entry text, sent when it changes. | *Unverified* read. |
| P (perception) | `nearby` | Interactable objects in the loaded cell within 2000 units: doors, actors, containers, activators, loose items. Each: `ref`, `type`, display name, bearing relative to heading, distance, `dz`, `in_view` (inside the camera's horizontal field of view), and for actors `dead` and `hostile`. No statics. Nearest 12, with quest-marker targets always included. | Walk the cell's reference list. *Unverified.* No line-of-sight test in the first version, so it can list an object behind a wall; record that as a limit. |
| P | Body state | `in_water`, `underwater`, `weapon_out`, `sneaking`. | *Unverified.* |
| T (told) | Goal text | One or two sentences a walkthrough would give, for example "Aelwin Merowald in Weye wants slaughterfish scales. Take his quest and finish it." | Goal file. |
| S (screenshot) | `look_image` action | The current frame, on request. For menus the shim cannot read and for "what is this". | Frames already exist. Needs [AI-1](issues/AI-1/README.md) fixed. |

Still withheld: form IDs of the goal, quest stages, the judge's conditions, positions of anything not in `nearby` or on the compass.

Owner decisions needed: (a) widen decision 5 from "the object under the crosshair" to names of `nearby` objects; (b) accept tier P as "state preferred over screenshots" applied to perception; (c) accept `go_to` and `attack` below as authored motor skills.

### 14.3 New actions

The model chooses what to do. Authored code does the walking and swinging, because one model call per step or per sword swing cannot work (994 calls for 20 door runs).

| Action | What the harness does | Ends when |
|---|---|---|
| `go_to {ref}` or `go_to {marker: n}` | Turns toward the bearing, holds forward, re-aims every few frames. In water it also pitches toward the target's depth. Uses the unstuck ladder from [AI_PLAY_DESIGN.md](AI_PLAY_DESIGN.md) (strafe, back-and-jump). No path grid in the first version. | Within 120 units with the ref under the crosshair (`arrived`); `stuck`; `hp_drop`; `hostile_near`; `cell_changed`; `menu_opened`; breath below 30%; 8 s of game time. |
| `attack {ref}` | Draws the weapon if needed, faces the ref, closes to reach, swings. | Target dead; `hp` below a threshold the model sets; target lost; breath below 30%; 4 s of game time. |
| `menu_select {index}` | Picks an entry from the `menu.options` list in the observation (dialogue topics, container rows, buttons). | Menu changes or closes. *Unverified:* reading tile text and positions from the menu tree. Fallback: `look_image`, then `click {x, y}`. |
| `look_image` | Returns the frame with the next observation. | Immediately. |

`look`, `move`, `activate`, `press`, `wait`, `done`, `give_up` stay. The pre-roll sets first person with `pov` and records it, closing the open third-person risk in section 11.

### 14.4 What the model does each turn (driver prompt v2)

1. If `mode` is `menu`: read `menu.options`, pick the one that advances the goal, or leave the menu.
2. If `hp` is low or breath is low: get out (surface, back off to shore), then continue.
3. If a hostile actor is in `nearby` and close: `attack` it, or move away if `hp` is low.
4. If the thing the current step needs is in `nearby`: `go_to` it, then `activate` when it is the `target`.
5. Otherwise, if the compass has a quest marker: `go_to` the marker. If it is `through_door`, expect a door in `nearby` on arrival and use it.
6. Otherwise, the model does not know where to go. It says so in `note`, re-reads the journal and goal text, then explores: turn 90° and read `nearby`, or walk 3 s toward open ground. After 10 such turns in a row it ends with `give_up` and its reason. The harness counts these turns as `no_lead` so a run shows how often the model was guessing.
7. After every `activate`, `attack` and `menu_select`: check that the expected change happened (cell, quest message, item message). If not, do not repeat the same action more than twice.

### 14.5 The Weye door, redone

| Step | How the model knows | Action |
|---|---|---|
| Where is the door | `nearby` lists `DOOR "Door to Weye"` with bearing and distance | `go_to {ref}` |
| Is it the right thing | `target` shows the same ref and name | `activate` |
| Did it work | `interior` false, cell changed | `done` |

Expected about 4 model turns per run. **Gate R1:** the same five seeds, four runs each: at least 19 of 20, median 6 turns or fewer, zero `no_lead` turns. Control: the session 1 observation on the same seeds (13 of 20 already recorded). If R1 misses, stop and fix before anything below.

### 14.6 Go Fish (`SQ09`), step by step

Stage facts are from [AI_PLAY_DESIGN.md](AI_PLAY_DESIGN.md) pass 3: accepting sets stage 10; the quest script polls the scale count (1 scale sets 15, 12 set 90); turn-in removes 12 scales, gives the ring and sets 100. The twelve quest targets point at the fish.

| # | Step | How the model knows where to go and what to do | Action | What can go wrong, and the answer |
|---|---|---|---|---|
| 1 | Find Aelwin | Goal text names him. `nearby` lists `NPC "Aelwin Merowald"`. Session 1 saw him as the crosshair target on leaving the house (`00185FE1`). | `go_to`, `activate` | He walks: `go_to` re-aims. He greets first and opens dialogue: handled as step 2. |
| 2 | Take the quest | `menu.options` lists the topics; his reply text comes back in the observation | `menu_select` until the quest message appears | Menu text unreadable: `look_image` and `click`. |
| 3 | Confirm | HUD message, journal entry, and quest markers appear on the compass | none | No markers: the quest is not the active one. Needs a journal-menu path or a pre-set active quest. *Unverified* which happens on a first quest. |
| 4 | Reach a fish | Compass marker bearing. Close up, `nearby` lists `CREA "Rumare Slaughterfish"` with distance and `dz` | `go_to {marker}`, then `go_to {ref}` | It is underwater: `go_to` pitches down; breath stop sends the model up. The fish comes to the player: `hostile_near` ends the walk and step 5 starts. |
| 5 | Kill it | `hostile`, distance, `hp` | `attack {ref}` in 4 s bursts, model sets the retreat threshold | `hp` low: back to shore, wait, return. Character too weak: see pre-checks. |
| 6 | Take the scales | The corpse stays in `nearby` as `dead`; after `activate` the container list shows "Rumare Slaughterfish Scales" | `go_to` corpse, `activate`, `menu_select` | Corpse drifts or sinks: `go_to` uses `dz`. |
| 7 | Count | HUD item message, journal update at 1, 2 and 12 scales; a marker disappears as each fish dies | none | Scale missed: the fish's marker is gone but the count did not move; go back to the `dead` ref. |
| 8 | Repeat | Next compass marker | steps 4–7, twelve times | Fish far apart around the lake: long swims, more turns. |
| 9 | Return | Journal says go back; marker points at Aelwin | `go_to {marker}`, `activate`, `menu_select` | He is indoors: marker is `through_door`; use the door in `nearby`. |
| 10 | Finish | Quest-complete message, ring item message | `done` | |

Rough budget: 12 fish at 6–10 model turns each, plus about 25 for dialogue and travel, so 100–150 turns and $2–3 a run at session 1's $0.02 a turn. `max_turns` rises to 300.

**Gates, each run 5 times before the next is attempted:**

| Gate | Passes when (private judge) | Tests |
|---|---|---|
| R2 | Stage 10 set through the natural conversation | Finding a moving NPC, menus |
| R3 | One scale in inventory (stage 15) after a kill the model made | Marker following, water, combat, looting |
| R4 | Stage 100, ring in inventory, 12 scales removed | Endurance, counting, return |

**Controls for each gate:** (1) the same run with compass and `nearby` withheld, to show the senses are what make it work; (2) a no-model bot that runs `go_to` nearest marker, `attack`, `activate` in a fixed loop, to show what the model adds over the authored skills. If the bot matches the model, report that plainly: the PoC then shows the harness can play, not that the model can.

### 14.7 Pre-checks before any Go Fish run

- What `weye.ess` is: level, weapon, armour, health. If it cannot survive one slaughterfish, pick or make a natural save that can. No injected items.
- Which quest is active after accepting, and whether markers appear without opening the journal.
- Where the twelve fish are, how deep, and whether they come to a player standing in the shallows.
- H-189 (`hp`) and AI-1 (dark frames) fixed.
- Each *unverified* read above proven with one scripted session before the model is involved, as T1–T7 did for the turn gate.

### 14.8 Build order

1. Shim reads: cell reference walk for `nearby`, quest target list, `hp`. Scripted proof.
2. `go_to` with the unstuck ladder. Gate R1.
3. Menu read and `menu_select`. Gate R2.
4. Water state, `attack`, looting. Gate R3.
5. Gate R4.
6. Only if `stuck` ends more than one `go_to` in ten: add path-grid routing from the design document.

## 15. Session 2 (part 1): senses v2, `go_to` and Gate R1

Built on 14 December 2026 against build 135 (`main-5a9f1a0-play`; fork and upstream `main` still `5a9f1a0`). Covers build order steps 1–2 of section 14.8. Enabled per session with `vibqa play start --senses 2`. `--senses 1`, the default, keeps the session 1 observation, prompt and action set unchanged. The section 14.2 owner decisions (a)–(c) are taken as approved by the request to build this phase.

```powershell
$env:VIBQA_SHIM_DLL = 'E:\ViblivionQA\shims\play_s2\vib_sdl2_shim.dll'   # shim built from this tree
uv run vibqa play start --build-id 135 --senses 2 --driver claude-cli --start-seed 3
uv run vibqa play start --build-id 135 --senses 2 --driver mock --mock-plan goto_door --start-seed 3   # no-model bot
```

### 15.1 What was built

| Part | Where | What it does |
|---|---|---|
| Shim reads | `TurnAddNearby` / `TurnAddMarkers` in [vib_sdl2_shim.cpp](../tools/vib_shim/vib_sdl2_shim.cpp) | At each hold only, inside an SEH guard, with workers drained. Walks `TESObjectCELL::listReferences` of the player's cell (interior) or of every cell in `tes->pGridCellA` (exterior). Skips deleted (`0x20`) and disabled (`0x800`) refs, statics, grass, trees, lights and furniture. Writes the nearest 64 within 4000 units: `ref`, `base`, base form type, position, and for actors `Actor::eLifeState` and membership of `pPlayerCombatList`. Also writes `pActiveQuest` and the `listQuestTargets` entries as the HUD reads them (target ref, `m_pClosestLoadDoor`, position). |
| Symbols | [symbols.py](../src/vibqa/play/symbols.py) | `check_symbols(..., senses=2)` also resolves 22 struct offsets from the build's PDB (`^Base` steps into a base class, `@size` gives a type size) and the globals `tes`, `fPCBaseHealthMult` and `fPCBaseMagickaMult`. A missing one refuses the session (`senses_symbol_missing`). The `hp` offsets match the shim's compiled-in defaults on build 135. |
| Names | [esm_names.py](../src/vibqa/play/esm_names.py) | Index of `Oblivion.esm`, built in about 2 s and cached under `ai_sessions/_cache`: `FULL` of named base forms, plus load-door captions built the way `HUDInfoMenu` builds them (`<door name> to <map name of the linked door>`; region map name for exteriors). The goal's reviewed `names` table still wins. |
| Observation v2 | [protocol.py](../src/vibqa/play/protocol.py) `nearby_of` | `nearby`: doors, NPCs and creatures within 2000 units always; then the nearest named items, containers and activators; 12 in all, nearest first. Each entry has `ref`, `type`, `name`, `bearing_deg`, `dist`, `dz`, `in_view`, and `dead`/`hostile` for actors. `hp` is now present. |
| `go_to {ref}` | [skills.py](../src/vibqa/play/skills.py) | Harness turns of 10 frames through the normal turn gate: re-aim at the ref's current bearing (mouse counts), hold forward when it is within 45°. Three steps with less than 10 units of approach climb an unstuck ladder: strafe left, strafe right, back and jump. Within 110 units it faces the ref, levels the view on it and tries seven aim points. It ends `arrived` (ref is the activate target), `arrived_no_target`, `stuck`, `lost`, `timeout` (8 s), `cell_changed` or `menu_opened`. Skill turns are recorded with `actor: "skill"`; the model turn spans them. |
| Prompt v2 | [driver_v2.txt](../src/vibqa/play/prompts/driver_v2.txt) | Section 14.4 steps 1, 2, 6 and 7, shortened to what exists: no compass, combat or menu actions yet. |
| Bot | `MockDriver("goto_door")` | Control (2) of section 14.6: `go_to` the nearest door in `nearby`, `activate` it when it is the target. No model. |

### 15.2 Departures from section 14

| # | Section 14 said | Built | Why |
|---|---|---|---|
| E1 | `nearby`: nearest 12 | Doors and actors within 2000 units are always listed, then named objects fill the rest up to 12. Unnamed objects are left out, because the HUD shows no prompt for them. | In the Weye house, 40 plates, cups and food items are nearer than the door from most starts. A plain nearest-12 list would hide the door. |
| E2 | `go_to` holds forward and re-aims every few frames | 10-frame harness turns. Every key is released at each turn end (spec 7.2: no key stays down across turns), so the character stops for 1–2 frames between steps. | Keeps every input inside the existing turn gate and its audit trail; no new shim action type. |
| E3 | Compass markers shown to the model (tier H) | Read and written to the shim observation (`active_quest`, `markers`), **not shown to the model** and *unverified*. At the Weye start the active quest is `0001E723` with no targets. | Nothing to prove them on in this goal. Proof belongs to Gate R2 with a quest that has targets. |
| E4 | `in_view` inside the camera's horizontal FOV | `abs(bearing) <= 37.5°` | `fDefaultFOV` 75 is defined for 4:3 (`SceneGraph::SetCameraFOV`), and the sandbox runs at 640×480. Other aspect ratios would need the formula. |
| E5 | `hp`, `mp`, `fatigue` after H-189 | Resolved by the play preflight only, not by the shared runner resolver. Values on `weye.ess`: `hp` 60, `mp` 150, `fatigue` 150. | Scripted-run telemetry is not changed (H-189 note). The values follow the engine formula and have not been cross-checked against an in-game number. |
| E6 | Breath, journal, last HUD message, body state, `look_image`, `attack`, `menu_select` | Not built. | Build order steps 3–4. |
| E7 | `no_lead` counted by the harness | Counted afterwards from `turns.jsonl`: model turns that are `look`, `move` or `wait`. | The model's own "I don't know" is free text. Exploration actions are the measurable part. |

Name parity was checked on the HUD: "Door to Weye" under the crosshair in `S2_bot_s4/frames/t0019.png` equals the index caption for `00031412`.

The shim change is inert without `VIBQA_TURN_DIR`: the new reads run only from `TurnWriteObs`, and the new keys apply only when supplied. The default DLL in `tools/vib_shim/out/` was not rebuilt in this session, because another agent was running sweeps with it. Play sessions use the copy in `E:\ViblivionQA\shims\play_s2`.

### 15.3 Results (build 135)

| Test | Result |
|---|---|
| Scripted proof of the reads | Passed: interior (`S2_proof_none`) and exterior (`R1_*` after the exit). Details in [AI-2](issues/AI-2/README.md). |
| Control 2, no-model bot | 5/5 seeds (`S2_bot_s1..s5`), 2 decisions each. |
| **Gate R1** | **20/20**, median 2 model turns (target ≤ 6), 0 exploration turns, 0 other activations; $0.54 for 40 model turns. |
| Control 1, session 1 observation | 13/20 (T14, recorded). |

The bot matches the model, so R1 shows that the harness can play this goal, not that the model can (section 14.6). Next: build order step 3 (menu read, `menu_select`) and Gate R2. Before that, the section 14.7 pre-checks: what `weye.ess` can survive, and whether accepting Go Fish puts markers on the compass. The marker read in E3 gets its scripted proof there.

## 16. Session 2 (part 2): senses v3 and Go Fish

Built on 14 December 2026 against build 135. Covers build order steps 3–6 of section 14.8. Enabled with `--senses 3` and `--goal go_fish`; the shim copy is `E:\ViblivionQA\shims\play_s3\vib_sdl2_shim.dll`.

```powershell
$env:VIBQA_SHIM_DLL = 'E:\ViblivionQA\shims\play_s3\vib_sdl2_shim.dll'
uv run vibqa play start --build-id 135 --senses 3 --goal go_fish --driver claude-cli --model claude-sonnet-5-5 --max-turns 400
uv run vibqa play start --build-id 135 --senses 3 --goal go_fish --driver mock --mock-plan go_fish --max-turns 600   # no-model bot
```

### 16.1 What was built

| Part | Where | What it does |
|---|---|---|
| Menu read | shim `SampleMenuTiles`, [v3.py](../src/vibqa/play/v3.py) `menu_of` | The top menu's tile tree: text tiles become `menu.text`, clickable tiles `menu.options` (`i`, `label`, `detail`), top to bottom. Main menus (map, inventory, stats, magic) all report top menu 1; the shim names the shown one (`menu_class`). Alpha is per tile (a layout tile at alpha 0 still draws its text). Icon buttons get fixed labels ("Goodbye", the five map tabs). |
| `menu_select` | [skills.py](../src/vibqa/play/skills.py) | Moves the cursor onto the option with a net mouse move (the menus take a click only while `bMouseInMotion` is set) and clicks the left button (turn-file button 0). |
| Dialogue | session, `advance_dialogue` | While the speaker talks (`dialog_topics` visible trait 1) the session clicks each line away (the headless game never ends a voice line by itself) and collects the lines into `heard`. |
| Compass, quest, inventory, body | `compass_of`, `quest_of`, `inventory_of`, `body_of` | Active quest markers as bearings; quest name and latest journal entry from `Oblivion.esm`; counts of the goal's items; swimming, under water, breath left, weapon out. |
| Health of others | shim, `Script::GetActorValueConditionFunction` | `health_pct` for people and creatures in `nearby`. |
| Pathgrid routing | [navgrid.py](../src/vibqa/play/navgrid.py) | Tamriel's `PGRD` records (360,834 nodes) parsed once and cached. A* from the player to the marker; leaving the graph costs twice the straight distance, so does a start leg longer than 200 units to any but the nearest node (a long start leg crossed Aelwin's yard wall). A waypoint the walker gets stuck short of is left out of the next plan. |
| `go_to {marker}` | skills | Walks or swims the route, re-reading the marker every step. Ends `arrived`, `already_here` (it started there: surfaces if under water, then lets 3 s pass so quest scripts can run), `hostile_near`, `low_breath`, `hp_drop`, `stuck`, `timeout` (40 s), `cell_changed`, `menu_opened`. |
| `attack {ref}`, `surface` | skills | Readies the weapon, faces the ref in yaw and pitch, closes to 70 units and swings while lined up; `surface` looks up and swims until the head is out. |
| `go_to {ref}` fixes | skills | Creatures are aimed low (15 units above their origin, not 60); if the aim points fail, a vertical sweep finds a corpse whose reference position is off its body; the target must still be under the crosshair after 6 still frames before `arrived`. |
| Prompt v3 | [driver_v3.txt](../src/vibqa/play/prompts/driver_v3.txt) | The new fields and actions, and how talking, the journal, markers, looting, breath and health work. Nothing about Go Fish itself. |
| Bot | `MockDriver("go_fish")` | Control (2) of section 14.6: the whole quest by rules over the model-facing observation (labels a player reads). |
| Seed | [s_play_seed_go_fish](../scenarios/scripts/s_play_seed_go_fish.txt) | `weye.ess` plus a Steel Longsword, Blade 50 and Health 3000, saved as `sandbox_config/Saves/weye_fish.ess`. |

### 16.2 Departures from section 14

| # | Section 14 said | Built | Why |
|---|---|---|---|
| F1 | No injected items (14.7) | The seed save gives a sword, Blade 50 and Health 3000 by console, then saves. The AI session itself injects nothing. | The level 1 prisoner (60 health, fists) dies to the first slaughterfish. Health does not regenerate; 460 health ran out at 9 scales (`X3_explore12`) and 1059 on the way back with 12 (`X3_explore13`): fights cost 45–75 (most swings miss a moving fish) and stray fish join in. |
| F2 | Markers appear without the journal (open item) | They do not: the seed's active quest is Tutorial, and a new quest becomes active only when none is. The model must open the journal (map key, "Current quests tab", the quest). | Game behaviour; the prompt explains the journal path. |
| F3 | Path-grid routing only if `stuck` is common | Built: straight-line walking stuck on Weye's houses and yard walls in most runs. | 14.8 step 6 condition met. |
| F4 | `underwater` from the game flag | Breath below the most seen this session. | `Actor::bHasEnteredUnderWater` is never kept up; out of water the game holds breath at its maximum. |
| F5 | Quest markers point at the fish | They point at the twelve placed spawn references (`SQ09SlaughterfishTarget01..12`), and the fish spawned there swim off. | `hostile_near` and `nearby` find the fish; the prompt says a marker marks a place. |

### 16.3 Results (build 135)

All runs from `weye_fish.ess`, `--senses 3 --goal go_fish`, no human turns.

| Driver | Runs | Passed | Turns (each) | Cost / wall |
|---|---|---|---|---|
| Bot (`MockDriver("go_fish")`), final walker (AI-5) | X3_v3full1/2, X4_bot1 | 3/3 | 105, 105, 106 (X3 pair took 940 and 928 physical turns) | 160–162 s |
| Sonnet 5.5, walker before AI-5 | S4_full_r1 | 1/1 | 165 | $2.07, 991 s |
| Sonnet 5.5, final walker | S5_full_r1, S6_full_r1..r4 | **4/5** | 123, 176, 150, (r3 failed, stopped at 278), 201 | $1.46–$2.42 per pass, 607–945 s; the failure cost $4.22 |
| Bot from save-tree node `X3_bot9_t02555` (12 scales) | X3_node2 | 1/1 | 9 | 145 s |

Failure seen: `S6_full_r3` reached 5 scales and then searched without finding a live fish. The only compass marker stood on a spawn point whose fish it had already killed and looted, and its sweeps of the lake did not bring another fish within the 2000-unit `nearby` range (AI-7). Pathing did not cause it.

### 16.4 Second goal: A Venerable Vintage (SQ08)

Added to test the stack beyond Go Fish. The quest is indoors (the Wawnet Inn), uses dialogue and has no combat or marker. Seed: [s_play_seed_venerable_vintage](../scenarios/scripts/s_play_seed_venerable_vintage.txt) (`vib_run_8537`), `weye.ess` plus six Shadowbanish Wine and 10:00, saved as `weye_wine.ess`. The bottles set SQ08 stage 30 by themselves, which is vanilla: bottles found before meeting Nerussa count. The goal file is [venerable_vintage.json](../src/vibqa/play/goals/venerable_vintage.json), judged by the data-driven `success` gates (`judge_success`): stage 100, no wine left, gold up 1000.

What it needed:
- **Interior pathgrids.** `navgrid` builds one graph per interior cell (1,642 cells, `NAV_VERSION` 2), with floors kept apart.
- **Pathgrid `go_to {ref}`.** It walks the pathgrid indoors, and outdoors for a ref on land more than 500 units away, aiming at a load door's exit point.
- **Goal-generic code.** The judge and session no longer assume Go Fish (`judge_for`, `_goal_reached`, `preroll_accepts`), and there is a scripted bot, `MockDriver("venerable_vintage")`.

| Driver | Runs | Passed | Turns | Cost / wall | Walks |
|---|---|---|---|---|---|
| Bot | V1_bot1 | 1/1 | 7 | 26 s | all `arrived`; inside the inn 10 steps, 0 unstuck |
| Sonnet 5.5, straight outdoor `go_to {ref}` | V1_sonnet_r1..r3 | 3/3 | 10, 10, 8 | about $0.10, 44–51 s | 2 of 3 ended `stuck` once on the way to the inn door (25 steps, 3 unstuck), then arrived on retry |
| Sonnet 5.5, routed outdoor `go_to {ref}` | V2_sonnet_r1..r3 | 3/3 | 8, 9, 9 | about $0.09, 40–44 s | all `arrived`: house to inn door 14 steps, 0 unstuck; inn door to Nerussa 10–11 steps, 0 unstuck |

Every Sonnet run picked the right topic first time; the hand-in line paid out at once ("I'm at a loss for words. You actually found six!").

## 17. Status and next steps (15 December 2026)

Based on a design review by Fable (Claude Fable 5.2) against this spec, [AI_PLAY_DESIGN.md](AI_PLAY_DESIGN.md), AI-2 to AI-7 and the code.

### Current priority from the owner

Build an autonomous Viblivion playtester that starts at **New Game**, plays through the whole game using ordinary controls and [turns discoveries into sweep scenarios](AI_PLAY_DESIGN.md#what-ai-play-tests). The opening cinematic may be skipped with an ordinary player input. Record that input in the session. Preserve character creation, the tutorial, conversations, travel and item acquisition. No prepared saves, console commands, cheats, scripted shortcuts or skipped steps in this run. Defer deliberate sequence breaks. The earlier prepared quests, [wine comparison](#proposed-first-qa-check) and proposed quest benchmark below are separate experiments.

1. **First checkpoint.** [AI-8](issues/AI-8/README.md) tracks the fresh launch. Observe the model choose New Game, confirm it, create a character and take control in the prison. Verify inputs and the resulting menus and world state in the trace. Report manual input probes separately. Reaching the prison leaves the tutorial and escape unverified.
2. **Continue from play.** Follow instructions, find real targets, navigate, fight, gather and use items, and leave the sewers. Record where progress stops. Improve the missing general sense or action and retest there. Preserve save ancestry and distinguish uninterrupted model progress from assistance.
3. **Expand sweeps.** Compare recorded function hits against earlier sweeps on a matching build. Link newly observed functions to a session and turn, isolate the triggering action with a control and save a repeatable scenario with an expected result. Check that a subsequent full sweep exercises it. Until runtime recording exists, label promising interactions as candidates. Static coverage estimates cannot establish a new hit.

Report progress, newly exercised functions, scenarios retained in sweeps and confirmed port defects separately. Compare suspect outcomes with Retail and rule out harness errors and normal variation. A successful quest alone cannot establish parity or complete coverage.

**First checkpoint investigation.** [The autonomous investigation workflow](AI_PLAY_INVESTIGATION.md) recovered the Sanctum door interaction from two independent plays, reproduced it with omission controls against Retail and retained it in the confirmed sweep registry. The door check passed on builds 135 and 151. The separate [Baurus positioning difference](issues/G-122/README.md) remains under investigation. This establishes behavioral coverage only.

**Expanded checkpoint investigation.** [Tutorial findings](reports/tutorial_interactions/README.md) cover key consumption, Take All, spoken dialogue and attacks. Each promoted test has a measured effect and an omission control. Under the [functional parity policy](AI_PLAY_INVESTIGATION.md#functional-parity), the two rat encounters in [G-123](issues/G-123/README.md) are low-priority observations. They demonstrate replay divergence without establishing incorrect damage, a broken interaction or a progression block.

**First New Game result.** On build 135, Sonnet 5.5 chose New, created Hero, entered the prison, walked toward Valen Dreth and acknowledged the movement tutorial. [NG_model_01, trace and screenshots](issues/AI-8/README.md#first-autonomous-opening) reached the ten-turn cap at the locked gate for $0.076. The shim requested the permitted movie skip. No human decisions or quest markers guided play. Later branches passed the prison scene, Natural Caverns, Imperial Subterrane and the audience in The Sanctum. Keep the opening pilot separate from that lineage.

### Main quest continuation

Use [Deliver the Amulet](../src/vibqa/play/goals/deliver_amulet.json) to continue a character beyond the tutorial. On build 135, `NG_models_terra_01_t02415` starts inside the Sewers and `MQ02_terra_01_t00131` starts outdoors on City Isle. Both have verified New Game ancestry. The [searchable guide](../src/vibqa/play/walkthroughs/deliver_amulet.txt) draws on the [GameBanshee walkthrough](https://www.gamebanshee.com/oblivion/walkthrough/delivertheamulet.php). A different goal starts with its own guide and task note. Using a checkpoint does not imply a continuous pass from the title.

```powershell
$env:VIBQA_SHIM_DLL = 'E:\ViblivionQA\shims\play_new_game\vib_sdl2_shim.dll'
.\.venv\Scripts\python.exe -m vibqa.cli play start --build-id 135 --goal deliver_amulet --from-node MQ02_terra_01_t00131 --driver codex-cli --model gpt-6.1-terra --reasoning-effort low --no-driver-images --max-turns 64 --recoveries 0
```

The driver can [fast travel by name](issues/AI-37/README.md) and confirm the trip through the normal menu. It must still enter Weynon House, locate living Jauffre, give him the Amulet and learn about the heir. Allow different routes and schedules. Verify MQ02 stages 50 and 100, a decrease to zero Amulets, MQ03 stage 10 and [return to live gameplay](issues/AI-38/README.md). These checks use private game state. The driver receives neither the checks nor compass targets.

**Verified continuation.** [MQ02_terra_04](issues/AI-38/README.md#full-trip-from-city-isle) completed the above trip in 25 decisions with no recovery. The next main story checkpoint is `MQ02_terra_04_t00193` in Weynon House. Find the Heir is at stage 10.

### Main quest after Weynon House

Check the character before leaving for combat. For example, the [Weynon House walkthrough](https://www.tesguides.com/tes4/walkthru/jauffre.htm) suggests asking Jauffre about Assistance and allowing him to unlock the chest. Keep the offer in the guide. The reusable code checks current [lock prompts and equipment](issues/AI-43/README.md), [menu visibility](issues/AI-44/README.md) and the change in worn items. The goal judge accepts any legitimate source of supplies and also allows an unarmored attempt. Record supplies and training separately when comparing branches.

Start [Find the Heir](../src/vibqa/play/goals/find_heir.json) from `MQ02_terra_04_t00193`. Verify that the gate closed (Breaking the Siege of Kvatch stage 50), Martin agreed to travel (Find the Heir stage 50), and the player is alive and back in control. A higher stage number alone proves none of these. An intermediate stage can already be present on a retry. Loading a completed objective earns no new pass. The [searchable guide](../src/vibqa/play/walkthroughs/find_heir.txt) uses the local quest journal and GameBanshee's [siege](https://www.gamebanshee.com/oblivion/walkthrough/breakingthesiegeofkvatch.php) and [heir](https://www.gamebanshee.com/oblivion/walkthrough/findtheheir.php) walkthroughs. Continue the same lineage with [Weynon Priory](../src/vibqa/play/goals/weynon_priory.json) for the attack, escort and arrival at Cloud Ruler Temple.

The driver gets a compact level summary from the most recent checkpoint. Use `consult` with `topic=skills` to search or page through the saved ranks. The [reader](../src/vibqa/play/advancement.py) keeps player skill ranks separate from fractional usage and uses the save's explicit readiness flag. The usual [leveling rule](https://gamefaqs.gamespot.com/pc/924363-the-elder-scrolls-iv-oblivion/faqs/42572) is ten major skill advances followed by sleep. The driver seeks a legal bed when safe, checks the live furniture pick, rests and chooses attributes using ordinary menus. Verify the resulting level in the next save. A successful [sleep control](issues/AI-40/README.md) alone cannot verify leveling.

Use `play nodes --goal find_heir` to compare checkpoint levels, skill advances and readiness. When a full hour can pass safely, `wait_hour` checks the [one-hour Wait](issues/AI-63/README.md) and measures the magicka gained. For time-sensitive play, `recover_magicka` allows up to 24 one-second checks of natural recovery. A new threat, damage or lost evidence interrupts it. During [possible pursuit](issues/AI-64/README.md), a gameplay pause checks for followers every quarter second. Track spell cost, selection and the actual result of a cast separately. See [first-click verification](issues/AI-42/README.md).

The driver can [ask Ilend for help](reports/main_quest/ilend.png) during the siege. At half health or below, the character's injury summary can show an available instant healing potion. Using it in combat is the driver's decision. Safe recovery favors known, verified healing spells above half health when the spellbook and observations are complete. See the [downhill encounter and controls](issues/AI-46/README.md).

Portal crossings now schedule a checkpoint and choose [independent exterior pathgrids](issues/AI-39/README.md). Interior routes can use [a supported floor under a tall local gate](issues/AI-45/README.md). Use `survey hazards` for loaded scripted traps, relevant trigger volumes and plants. Keep [observed damage](issues/AI-32/README.md) separate from [possible sources](issues/AI-41/README.md). Use [the main quest report](reports/main_quest/README.md) for outcomes and branch IDs.

When multiple gates lead outside, [compare walks on both sides of the wall](issues/AI-72/README.md). The driver's `route_step` identifies the first door for the top destination. A different door under the crosshair gets an explicit mismatch. Crossing to the suggested worldspace refreshes the query. The driver can switch plans or backtrack. An unconfirmed segment can still be blocked.

After a contested interior crossing, defer a new checkpoint briefly while a [pursuer](issues/AI-47/README.md) may still load. Check for [restorative objects](issues/AI-48/README.md) near the character, including those activated with the same mechanism as traps. Script data describes a possible effect. Verify the result against the observed player stats, inventory and world state.

The [Kvatch walkthrough](https://www.supercheats.com/guides/the-elder-scrolls-iv-oblivion/breaking-the-siege-of-kvatch) recommends checking health and magic supplies before entering the gate. The driver can consult the inventory, use [resource reminders](issues/AI-46/README.md) when injured, and check [measured changes to carried items](issues/AI-50/README.md) after a transfer. In a multi-level interior, [search for a path by destination](issues/AI-49/README.md) and check the approach elevation before using a door. Multiple doors with the same destination can lead to different floors or separate parts of an exterior.

### Preparing through side content

During a level, `ranks_to_next_bonus` shows how many more related ranks would improve each chosen bonus by one. Three gains in a group project +2. Two more would earn +3, while five more would earn +4. These thresholds are independent. A major gain in one group spends part of the shared budget for the level. Omit the next step for capped attributes, an earned level or ambiguous counters.

Use the [last journal entry the driver actually read](issues/AI-74/README.md) for context. When a quest changes, check for new instructions. [Completion history](issues/AI-75/README.md) follows physical observations on the selected save branch. `recently_completed` holds up to three titles and `consult completed` accepts a partial title or page. A missed notice leaves a gap. Check the journal when uncertain. The guide covers the [first contracts](https://tesguides.com/tes4/factions/fighters/1stcontracts.htm) and [Journeyman promotion](https://www.gamebanshee.com/oblivion/walkthrough/unfinishedbusiness.php). Use a specific heading for each topic and test that the query reaches that passage.

[Merchant and trainer searches](issues/AI-73/README.md) show estimated walking distances and door counts for placements. A living contact may have no barter menu or may carry no useful stock. Recent visits count actual conversations and openings of barter in that session. Verify the item and balance after any purchase.

The [field training goal](../src/vibqa/play/goals/field_training.json) prepares the character for Kvatch through useful work. The session judge stops when a new earned quicksave reaches level 5. [Campaign qualification](reports/main_quest/level_5_goal.md) additionally requires three useful base attributes to increase by at least four on **each** level-up. Reaching the destination level alone earns no campaign pass.

When just one related skill gain is missing, the [tenth major](issues/AI-218/README.md) can supply it. A different major may [close the level early](issues/AI-221/README.md). The observation distinguishes skills that could complete the focus from close competitors, including the effect of travel on Athletics. For one queued level at exactly ten majors, later minor gains accumulate toward the following level. A pending +3 cannot be raised to +4 by earning a new skill rank before sleep. Compare the actual menu and the next saved base attributes.

Use `vibqa play qualify START_NODE END_NODE` for the mechanical check. It follows one verified New Game branch back from the final save, checks unassisted input and reopens the physical saves from the locked level 1 baseline. Each adjacent transition through level 5 needs a unique recorded level-up menu closure and the required base attribute deltas. Incomplete evidence cannot pass. Independently review useful work, sustainable reserves and the frozen trial conditions. Count all five independent trials. Require four complete campaigns and publish prior attempts even when starting a new set.

The driver can set or replace a plan with `consult`, topic `attributes`, query `focus Endurance,Agility,Willpower`. This example is one possible choice. The plan survives a checkpoint on the same goal and expires when the saved level changes. With one unambiguous counter row, `ranks_to_plus_4` shows the gaps and `minor_ranks_needed_at_least` shares the remaining major advances across the plan. An impossible focus can expose up to three other combinations under the recorded rank and attribute limits. These are arithmetic possibilities. The driver decides whether they fit the character and available work. Skill queries show changes in raw usage only when the rank stayed the same across both saves. Raw units do not establish a percentage or a specific cause.

Use `consult opportunities` for the driver's selected focus or pass one attribute name as the query. Each skill has its saved rank, major or minor status, and a practical use. Examples of equipment and spells come from the current inventory. A possible local trainer requires a live non-hostile actor matching both the placement and base record. Check price and eligibility in dialogue. A missing match says nothing about unloaded locations. During a conversation, [answered topics](issues/AI-80/README.md) retain evidence of repeated replies across queries.

`consult opportunities` with query `compare` shares the remaining major gains across the plan. The [work estimate](issues/AI-145/README.md) counts how many gains would still need another source even if every identified activity paid off. A separate pressure warning shows what would happen if competing skills near a new rank all advanced once. The saved rank counters still determine feasibility. A quiet [scouting opportunity](issues/AI-143/README.md) can reveal a chance to put a needed minor skill to use before contact. The driver decides whether to change stance. [Lock costs](issues/AI-142/README.md) and [persuasion choices](issues/AI-148/README.md) distinguish a click, a measured outcome and the later skill check.

Guide readings can include [older saved excerpts](issues/AI-146/README.md) from the same quest. Repeated closed greetings can expose [another accepted job](issues/AI-144/README.md) that fits an outstanding skill need. `consult jobs` can also return up to two [examples from previous runs](issues/AI-147/README.md) per job at the same revision, class and level. A completion flag means a matching completion notice occurred during the interval. A net balance includes all spending and earnings between those saves.

Refresh the examples offline with `.\.venv\Scripts\python.exe -m vibqa.play.work_history --root <sessions> --master <QA-copy-of-Oblivion.esm> --out <new-file> <finished-session-ids>`. The command audits each continuation, validates save receipts and groups journal changes. Review the new file before replacing `src/vibqa/play/walkthroughs/work_history.json` between batches. Archive its digest with the evaluation settings. Never refresh it from qualification runs in progress.

For a [verified level example](issues/AI-152/README.md), run `.\.venv\Scripts\python.exe -m vibqa.play.level_history --root <sessions> --master <QA-copy-of-Oblivion.esm> --out <new-file> <level-1-start-node> <end-node>`. Review the three save hashes for each window before refreshing `walkthroughs/level_history.json`. The command excludes failed and assisted campaigns. On `consult opportunities` with query `compare`, show at most one matched example at or below this level. No selection is made for the pilot. The new-game manifest records `opportunity_references` for the job catalogue and both history files. Freeze them along with the model, code, rules and checkpoints for independent trials.

The same comparison and general or area job listings can include [a funding alternative](issues/AI-150/README.md) when an earlier healing quote exceeds the available gold. The recorded first payment must be large enough and the assignment absent from the saved journal. [Delayed payments](issues/AI-153/README.md) are measured through the end of speech. A live [ownership warning](issues/AI-151/README.md) follows an inspected container into its menu and clears on exit.

[Bounded following](issues/AI-154/README.md) keeps a moving actor in reach. [Height-aware gate selection](issues/AI-160/README.md) handles overlapping destinations. When an exterior approach has no anchored path, the [crossing search](issues/AI-165/README.md) can check a nearby reciprocal pair of doors and onward pathgrid connectivity. A selected route still needs movement evidence. [Retreat with healing](issues/AI-163/README.md) reports the observed outcome of the cast.

The pilot can compare [training costs](issues/AI-156/README.md) and [activities](issues/AI-157/README.md) including [unfinished jobs](issues/AI-158/README.md). Check the [journal](issues/AI-155/README.md) before crediting an assignment. Keep [empty merchant stock](issues/AI-162/README.md) distinct from uninspected goods. The investigation framework measures [journal changes](issues/AI-161/README.md) and [paid training](issues/AI-164/README.md) across engines. [Driver validation](issues/AI-159/README.md) still requires a single accepted response.

[AI Sessions](issues/AI-166/README.md) shows each run's level and location with a separate saved character and records view. The two disclosures stay open during updates. A cached sheet is bound to a verified checkpoint. Live location can advance between saves. Approximate locations are labelled “Near”. No game menu, screenshot interpretation or extra pilot action is needed.

[Lock surveys](issues/AI-167/README.md) distinguish a mapped chest, a live lock, a consumed pick and an observed opening. Compare available tools without counting them as future gains. [Training checks](issues/AI-168/README.md) also compare the saved general records in both engines. A [place search](issues/AI-169/README.md) needs the full name in the reference. Free topic queries remain available.

[Crossings](issues/AI-170/README.md) can survive a lookup during the same visit when the next junction still matches. [Close aim](issues/AI-171/README.md) probes the near face of a loose item. [Interaction sampling](issues/AI-172/README.md) can wait for a stationary target during a fade. Keep evidence of the neutral waits. [Reading checks](issues/AI-173/README.md) compare the governing attribute and general records alongside the skill. [Training](issues/AI-174/README.md) shows minimum minor gains per attribute and separates an unaffordable lesson from an absent teacher.

[Spell shopping](issues/AI-175/README.md) verifies the visible row and price after scrolling. [Work reviews](issues/AI-176/README.md) keep measured spans separate from later completion receipts. [Curiosity](issues/AI-177/README.md) fills gaps in the work reference. `consult curiosity` lists unasked local people and unvisited venue leads. Use a person or place query for past visits or `towns` on the open world map to compare accessible service hubs. All three views are paged. A local jobs search with no listing previews one of each kind in safety. Conversation history and prior entry are advisory for all directed interactions.

A named quest can bring the pilot [back to a previous contact](issues/AI-178/README.md). Compare [repeated replies](issues/AI-179/README.md) across meetings and look for a changed condition before asking again. A free persuasion cap may still allow a paid option. [Carried scrolls](issues/AI-180/README.md) can be found by effect, including when the journal and inventory use different words. The pilot decides whether to spend, use an item, investigate elsewhere or ask again.

For campaigns with `self_directed` set, [goals](issues/AI-181/README.md) are ranked separately from the judge. A `plan` action replaces the ordered list in one zero-frame decision. Up to six entries carry a short or long horizon, title, difficulty, reason and one optional personal target. A `consult` for `goals` lists them alongside pages of saved journal evidence. The first entry in each horizon appears during safe play. Only requested walkthroughs are delivered in this mode. The AI Sessions page keeps the full plan visible through menu and combat turns with the source session and turn. [Earlier directions](issues/AI-182/README.md) remain auditable under their recorded digest when the success criteria match.

A [distant contact warning](issues/AI-186/README.md) can accompany the plan. If an updated entry is still [waiting for a checkpoint](issues/AI-187/README.md), the live quest tabs are available. The [trade query](issues/AI-185/README.md) gives base values of unequipped goods and possible buyers. The pilot chooses whether to trade. [A protective cast](issues/AI-183/README.md) is a separate voluntary action with a live price check, a reserve of half current magicka and independent effect verification. A later inventory search can recall a [spent scroll](issues/AI-184/README.md) on the same branch without assuming it hit.

The [campaign goal](../src/vibqa/play/goals/field_training.json) belongs to the judge. Terra's ranked goals belong to the playthrough. Replaying the prefix through a chosen save restores the priorities visible at that point. Two children may change them independently. [Recheck the model's estimates](issues/AI-199/README.md) when saved progress changes. A [live access warning](issues/AI-200/README.md) outweighs unresolved map ownership. [Practical experience](issues/AI-201/README.md) links observed activity to subsequent earned skill gains. Keep the original plan reasons in the record, even when the short driver summary omits old estimates.

[Quest reference text](issues/AI-202/README.md) can supply tentative openings in a region without listed jobs, and possible entries for a quest without a guide chapter. These readings come from the game data. A future branch may never occur. Only actual dialogue, observations and saved journal changes establish progress.

[Equipment condition](issues/AI-203/README.md) comes from a verified save matched to current equipped items. Personal repairs request a new checkpoint even when hammer count and ranks are unchanged. [Supply surveys](issues/AI-204/README.md) rank loaded containers by possible contents, while [merchant recall](issues/AI-205/README.md) can show the local price of one tool. Confirm access, contents, prices and gains live. A [disposition change](issues/AI-206/README.md) can make a previously refused topic worth checking again. It cannot establish that a quest advanced.

[Estimated skill progress](issues/AI-81/README.md) combines saved usage, rank, class and master-file settings. Check `consult skills` or `consult opportunities` for percentages. The observation highlights up to three majors at 90% or above. With three or fewer major gains remaining the threshold drops to 50%. A [narrow plan](issues/AI-86/README.md) can reserve all remaining major gains for one or more selected attributes. A competing major then makes the plan impossible. Check `minor_skills_for_focus` for other ways to develop the character and verify actual gains on the next save. A paid lesson can raise a rank without changing usage.

Use `survey spell merchant novice Detect Life` to search by effect and mastery, or substitute a school or spell name. `armor merchant` and `repair service` use the same [service index](issues/AI-83/README.md). Verify stock, terms and eligibility in person. A [requested guide passage](issues/AI-82/README.md) stays available for up to six decisions in the same cell. A quest notice, a threat or another guide request ends that reminder.

When a focus still needs minor ranks, `local_training` can show one [opportunity](issues/AI-84/README.md) in a quiet moment. Lesson estimates use the saved rank and master-file multiplier. The current balance can rule out a passive reminder. Check availability and price in dialogue. The driver can also look up a restorative with `consult alchemy` by effect. Passive recipe suggestions account for instant healing and magicka supplies. A loaded plant is a lead. [Recent attempts](issues/AI-85/README.md) follow the selected save branch. The search prefers untried plants. Check ownership and inventory, then verify the preview before brewing.

In a menu, [pending checkpoint](issues/AI-95/README.md) means a quiet save is still needed to refresh skill queries. [Inventory](issues/AI-91/README.md) and [barter](issues/AI-93/README.md) expose scroll actions separately from selecting a row. Selecting a sampled offer below the visible list checks [item identity, side and price](issues/AI-89/README.md) after scrolling. A personal repair screen can show condition and hammer count. [Brewing](issues/AI-92/README.md) separates dimmed ingredients from choices and learns new potion effects from a save. Cancelling Wait can preserve [the displayed time](issues/AI-90/README.md) without advancing the clock.

`next_milestone` asks for one useful minor rank toward the chosen focus while there is a shortfall. The driver decides how to earn it and whether to change focus. Only a later save can verify the rank. [Lookups at the frozen gate](issues/AI-88/README.md) have their own limit. The driver sees `consecutive_lookups` from four onward. Repeating the same question or reaching sixteen consecutive lookups can trigger recovery. Searches between failed walks preserve the movement history.

When a plan is still feasible, [`closer_attribute`](issues/AI-100/README.md) can show an alternative that saves at least two ranks without increasing the minimum major or minor requirement. It never changes the driver's chosen attributes. An [opened skill book](issues/AI-96/README.md) is evidence of a visit. Confirm learning from the next quiet save. `survey skill book` accepts a subject such as `Conjuration`. [Mapped copies](issues/AI-102/README.md) use door routes, including locations beyond the current room. The [approach](issues/AI-97/README.md) seeks a reachable floor near a high shelf. Confirm the live reference before opening it. [Owned books](issues/AI-220/README.md) can be read in place. Choose Exit to leave them where they are. Taking requires a matching live book pick and a clear ownership check. [The skill-book regression](issues/AI-101/README.md) checks saves against Retail.

After a conversation, `recent_quest_dialogue` can preserve the topic and actual reply heard with a quest update. The active journal may belong to another quest. Use `consult briefings` to [search remembered replies](issues/AI-99/README.md) by speaker, quest or subject. A newer notice can retire a reply. A matching reference heading can take the reader to the specific subject within the requested quest. The map, dialogue and saved journal remain independent evidence. [Scrollable topics](issues/AI-98/README.md) require the same speaker, index and label after scrolling.

Where a skill book or service can be associated with a single nearby named exterior through reciprocal doors, the [survey](issues/AI-103/README.md) can include a region. A warning on an entrance can suppress the passive book recommendation until a clear live check. A warning on the book itself allows reading in place. An explicit search keeps the warning visible. A door into a room need not be its only entrance.

`consult opportunities` can include [earlier practice](issues/AI-104/README.md) for each skill. Look separately at intervals with usage or rank progress and at ranks actually gained. The history comes from the selected save branch. Confidence can rise or fall after another verified interval. No rank is inferred from an action or statement alone. [Recent encounters](issues/AI-105/README.md) report last sightings of missing opponents, with life state at the time of observation. Recheck current threats before acting.

Recent visits to people and containers come from visible interactions on the selected branch, up to the chosen save. A [barter offer](issues/AI-77/README.md) survives only while its quantity menu is open. A verified exchange, expenditure, skill notice or newly equipped item requests a quiet field training checkpoint. Payment or a HUD notice alone does not prove a lesson raised a skill.

Use `consult journal` for [saved entries](issues/AI-109/README.md) across quests. A base-game title, stage and journal entry must agree with the player's own saved log. `guide_check` relates a matching guide heading to that evidence. `consult jobs` searches [paid work](issues/AI-113/README.md) by town, title or contact. It gives a starter, risk, payment conditions and the saved journal where available. Without a query it lists local leads first. A guide lookup can also retrieve the job by title or unique phrase. Always verify acceptance, changes and actual payment. A reference is independent of the live quest state.

`consult supplies` can show [prior unit prices](issues/AI-111/README.md) from named sellers. Live stock and terms take precedence. A conversation can revise [service availability](issues/AI-108/README.md). A personal repair may consume a hammer. [Scrolling](issues/AI-112/README.md) must reveal a clipped row before selecting it. A [paid repair](issues/AI-115/README.md) uses gold and cannot establish personal practice. Previous practice measurements can include model decision counts and net gold over whole intervals between verified saves. Travel and other transactions can contribute to those totals.

[Book recommendations](issues/AI-114/README.md) consider access to the room and the budget for remaining major skills. An available major that develops an unfinished attribute can help close the gap. Check access at doors and containers even when a faction matches. A [locked door](issues/AI-107/README.md) with its own destination need not block a separate route. During a fight, a [bystander](issues/AI-106/README.md) near the target can rule out an automatic cast. At a [level-up](issues/AI-110/README.md), wait for the offer to settle, let the driver choose, then verify base attribute differences at the next safe save.

During field training, `healing_shortage` reports available gold and whether the character has only gradual healing potions or none. It can appear at full health so the driver can plan before taking a risk. It requires a complete inventory and identifiable effects. The driver can seek a [trainer](issues/AI-66/README.md) by skill, compare prices with the cost of healing supplies, use ordinary melee to conserve magicka or choose `attack` with `style=guarded` to try blocking between attacks. [Check the actual provider schema](issues/AI-94/README.md) before attributing a choice to the model. A block attempt is an input. Credit a rank only when recorded in a save.

Guarded attacks report [measured health changes](issues/AI-118/README.md) and can yield after a foe's recovery. A [combined skill and rest notice](issues/AI-117/README.md) requests a safe sample. With ten major gains and a single verified rollover pattern the driver can consult [estimated offers](issues/AI-120/README.md). Preserve a [legal bed arrival](issues/AI-122/README.md) for recovery and independent comparison. Let the driver decide when to sleep and which attributes to choose.

For timed work, consult the guide by job title. Keep details of [Unfriendly Competition](https://www.neoseeker.com/elder-scrolls-iv-oblivion/faqs/131750-oblivion-quest.html) and [Paranoia](https://elderscrolls.fandom.com/wiki/Paranoia) in the reference. Use [game_clock](issues/AI-123/README.md) when available and check actual actors and the [saved journal](issues/AI-116/README.md). The movement layer prefers [connected interior paths](issues/AI-119/README.md) and separates an [arrival position](issues/AI-121/README.md) from the usable side of the door.

Use `consult attributes` for base values, skill groups by class, saved gains and projected increases. [Major and minor ranks both contribute](https://assets.ctfassets.net/rporu91m20dc/35hpuLKJ2wsgsaWgKmsqaW/1ba5c2c99d147348094c06d0c8649b79/manual_oblivion-goty_pc_en-us.pdf). With the [classic bonus thresholds](https://www.neoseeker.com/elder-scrolls-iv-oblivion/faqs/2606334-oblivion-l.html) each +4 requires eight related ranks. Three require at least 24 gains, of which at least 14 must be minor. The saved counters are the source of the projection. Keep multiple pending rows separate and verify choices on the level-up menu. `last_checkpoint` shows the remaining major gains and projected increases during field training. The [guide](../src/vibqa/play/walkthroughs/field_training.txt) offers jobs, including the [Anvil contracts](https://tesguides.com/tes4/factions/fighters/1stcontracts.htm). It does not pick the job for the driver.

Keep the amulet handoff as a fork. Preserve the direct Kvatch attempt and compare it with a branch that earns its supplies and experience. The [siege walkthrough](https://www.supercheats.com/guides/the-elder-scrolls-iv-oblivion/breaking-the-siege-of-kvatch) recommends stocking up before entering the gate. Let the driver judge readiness from equipment, health, magicka, healing resources and recent encounters. Track deaths, advancement, money and actual supplies separately. A more experienced character can still die to a trap.

* [The Desolate Mine](../src/vibqa/play/goals/desolate_mine.json) tests paid work. Check membership, contract, the three deliveries, clearing the mine, a rewarded outcome and return to gameplay. Count the increase in gold on the payment turn, even if the player spent money or found other gold earlier. Record a reduced payment after casualties separately. The [walkthrough](https://www.gamebanshee.com/oblivion/walkthrough/thedesolatemine.php) informs a searchable guide. The game journal and inventory verify progress.
* [Mages Guild](../src/vibqa/play/goals/mages_guild.json) checks membership and possession of a novice mortar. Recommendations are separate quests. Inspect how the tool was acquired before claiming it was free and legal.
* [Field alchemy](../src/vibqa/play/goals/field_alchemy.json) checks for a new, retained player-made bottle and consumption of at least two distinct ingredients in the alchemy menu. This first check covers multi-ingredient brewing. Verify the intended benefit and potency separately from the effect preview or the resulting potion. The [game manual](https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/22330/manuals/obliv_goty_pc_man-v2.pdf#page=20) covers the apparatus and ingredient interaction. `consult alchemy` searches names, harvest sources and [effects available by rank](https://cs.uesp.net/wiki/Alchemy). An incomplete inventory cannot establish absence.

The saved player record identifies a standard class. Read the seven major skills from that class in the master. Unsupported classes stay unknown. `consult skills` with `major` or `minor` returns ranks and examples from equipment and spells. A single skill query can show the game's description. Inventory, equipment and spell searches can filter by skill or major status. Powers, passive abilities and unresolved mixed schools receive no training credit. The [manual's stats menu](https://assets.ctfassets.net/rporu91m20dc/35hpuLKJ2wsgsaWgKmsqaW/1ba5c2c99d147348094c06d0c8649b79/manual_oblivion-goty_pc_en-us.pdf#page=6) explains the difference between increasing a rank and advancing a level. Changes reported between checkpoints do not identify the precise turn of a gain.

Use [map access and route estimates](issues/AI-52/README.md) for long journeys. `consult destinations` takes an exact place name for routing and still supports substring search. Automatically chosen routes remain suggestions. The model chooses a named stop, confirms travel, checks arrival and completes the walk with the normal navigation tools.

Use the live [sneak stance](issues/AI-55/README.md) and crosshair for interactions. `body.sneaking` reports whether the character is crouched, independently of detection. A living person may offer pickpocketing when crouched and conversation when standing. `target.crime_warning` reads the game's warning for the current interaction, including taking loose items and opening containers. Check it again after changing stance, moving to another target or joining a faction. It says nothing about other objects or every item inside a container. Missing information stays unknown. The driver chooses its stance and interactions.

If a living person is absent, check other places and their likely schedule. `press wait_menu` opens the clock. In the Wait or Rest menu `set_hours` adjusts the slider and reads the duration back. The driver confirms or cancels separately. [Waiting](issues/AI-58/README.md) is distinct from sleeping to level up.

The [guild preparation branch](reports/main_quest/README.md#guild-preparation-branch) earned 200 gold, joined the Mages Guild and brewed a Restore Health potion. Created potion IDs belong to a save branch. Their effects come from [the player's saved records](issues/AI-61/README.md) when resuming. For a new craft, inspect the preview and verify changes to the ingredients and finished stack.

`consult supplies` combines the saved class and major skills with live gold and known single-effect potion counts. The player can distinguish an immediate heal from recovery over time. Missing class data leaves Alchemy's status unknown. Incomplete samples only show confirmed stock. Use `consult inventory` for individual effects and mixed bottles. For this Crusader, favor Restoration, purchases and legitimate loot. Reserve ingredient trips for a character who specializes in Alchemy or a deliberate crafting test. The driver decides whether to shop, loot or use what it has. A purchase needs evidence of both the item transfer and the price paid.

### Guided developer QA

The first end-to-end check is to create a character at New Game and leave the sewers alive. The model may know the solution. Each quest supplies knowledge and checks as data. Reuse the same observation format, navigation, menus, care, save tree and recovery across areas. Keep model choice configurable. New Game uses no quest marker observations or marker travel. Label prepared starts and any assisted experiments separately.

* **Reference.** The [tutorial](../src/vibqa/play/walkthroughs/tutorial.json) summarizes [TESGuides](https://tesguides.com/tes4/walkthru/tutorial.htm) and the [SuperCheats description of the hidden passage](https://www.supercheats.com/guides/the-elder-scrolls-iv-oblivion/tutorial). A blank line separates passages. A local text or Markdown guide works too. Offer a passage at startup, on first entering play, on later arrivals or after getting stuck. A distinctive four-word phrase in speech or a notification can retrieve a unique passage. A locked door can retrieve a passage naming the current area and door. These matches provide context only. Search by place or let the driver ask for any topic or page. Include the next paragraph when both fit in 600 characters. A page lookup returns exactly that page. There is no required order. The [viewer](issues/AI-9/README.md#searchable-reference) records the actual prompt excerpt, source, turn and reason. Historical ordered guides can still be replayed.
* **Perception and action.** Query the world index and live observations by name, category or live reference. Return up to eight hits and a short path preview. Distinguish static placements, including spawn points, from live targets. Require a life state for every visible actor. Active combat indicates a threat. Lack of combat leaves disposition uncertain. Label return routes and allow backtracking. Use the game's pathgrids, paired door landings and local evidence of obstructions. Search for “exit” to list area transitions, with return routes labeled. Test uncertain links with ordinary movement and preserve the failed route if blocked. A directed inspection can look up or down and request the resulting screenshot. See [AI-15](issues/AI-15/README.md), [AI-16](issues/AI-16/README.md) and [AI-17](issues/AI-17/README.md).
* **Player state.** Keep the walking [camera level](issues/AI-12/README.md). Inspect inventory, equipment, spells, effects and resources on demand. Compare displaced armor before taking loot and verify actual worn flags after equipping. Check health and threats before advancing. Prefer a healing potion, then repeat suitable self-healing magic when safe. Verify each gain and stop on interruption. See [AI-10](issues/AI-10/README.md), [AI-13](issues/AI-13/README.md) and [AI-14](issues/AI-14/README.md).
* **Recovery.** Preserve verified F5 saves and parent links. A [deferred conversation checkpoint](issues/AI-11/README.md) reduces the risk of recording an unfinished scene. The New Game Claude CLI driver allows one automatic recovery by default on death, a [Load menu interruption](issues/AI-28/README.md) or a detected stall. The game can display Load with fractional positive health. End the attempt before accepting further input there. Use `--recoveries 0` to disable it. Only resume after cleanup, preserve each branch, carry recent failure evidence and share the original turn and wall budgets. A person choosing a saved branch for a retest must be reported separately.
* **Exit check.** [The judge](../src/vibqa/play/judge.py) needs a delivered Activate on the sewer exit from the specified interior, permitted confirmation inputs, and ten consecutive valid gameplay samples alive in the expected exterior. It rejects forced stops and external inputs. The [goal file](../src/vibqa/play/goals/new_game.json) holds the private identifiers. Neither a quest popup nor a passage or model claim establishes escape.

**First continuous pass.** [NG_full_03](issues/AI-19/README.md#first-verified-continuous-exit) completed New Game through the sewer exit alive on build 135. Sonnet 5.5 made 213 decisions in 17 minutes for $3.01. No human input, checkpoint reload or marker action occurred. The final gate activation led to ten valid exterior samples at 80 HP. Removing the activation or the last sample invalidated the pass. The trace includes [a mistaken birthsign](issues/AI-24/README.md) and a missed loot opportunity. Keep the outcome separate from the quality of individual decisions.

**Opening repeatability.** Four fresh Sonnet 5.5 starts on build 135 crossed the secret passage at 80 HP on model decisions 17, 18, 20 and 19. The first three shared the same settings. The fourth also verified equipment and lock guidance. The sessions were deliberately capped and did not test the final exit. See [opening checks and controls](issues/AI-21/README.md), [inventory and lock evidence](issues/AI-22/README.md) and [exit search and route cycles](issues/AI-23/README.md).

**Local passage and stairs.** [AI-27](issues/AI-27/README.md) records two failed routes and three successful autonomous checkpoint tests. A route keeps its chosen exit during brief interruptions. If a live local door blocks the walk, the walker can try it once and continue. The next observation distinguishes input delivery, fresh refusal and forward progress. The driver still chooses and activates transitions between areas. Interior routing considers floor height both when joining the grid and when advancing through waypoints. The runtime rules use no quest identifiers.

**Repeat with audited advice.** [NG_nav_full_02](issues/AI-27/README.md#fresh-title-starts) passed from a clean title to City Isle in 267 decisions with Sonnet 5.5 on build 135, with no reload. All nine suggestions offered by the [recomputed snapshot](issues/AI-28/NG_full_03_v2_audited.json) had verified effects. The [next snapshot](issues/AI-27/NG_nav_full_02_v3.json) includes the independent vote from that pass. In [three fresh starts with this snapshot](issues/AI-29/README.md#repeatability-results), two passed continuously and the third passed with a single automatic recovery. The new Sanctum hint expired early in all three visits. The earlier diagnostic `NG_nav_full_01` reloaded in place and was excluded.

### Breadcrumb experiment

[Cross-run breadcrumbs](AI_PLAY_DESIGN.md#breadcrumbs) are opt-in. [AI-25](issues/AI-25/README.md) records the first build 135 batch. The [corrected review](issues/AI-28/README.md) excludes an in-game reload. Use `--review-dir <new-directory>` to keep revised scores separate from the original reviews. A successful run can supply suggestions for the next batch. No session can change a sibling's advice. Walkthrough lookup, checkpoint recovery and the final judge operate independently.

`play breadcrumbs learn NG_full_03 --out <new-file>` audits a clean, autonomous title start and repeats the New Game judge. It extracts ten candidates from this session. The five supported effects are dialogue after making room, reaching an escort, approaching a speaker, obtaining a key from a body and crossing a door. The matcher uses live targets and local context, with one short offer per decision. It never selects an action. Only an explicit `play start --breadcrumbs <file>` sends advice. The session manifest carries the snapshot, and the model receives just the suggestion, expected change and confidence.

`play breadcrumbs learn <fresh-session-ids> --base <file> --out <new-file>` verifies the prompts, inputs and outcomes against that snapshot, then scores once per independent run. Each session gets a review with its evidence and the score change across the batch. A stalled attempt can teach a local failure. Only a verified finish supplies new trace candidates. A measured contrast between successful and blocked attempts can propose a revision with no inherited votes. A recovery branch can use the same snapshot but cannot vote. The English New Game auditor supports [Claude CLI, Codex CLI and compatible Chat Completions providers](AI_PLAY_MODELS.md). Providers must supply enough evidence to reconcile each response. A playable session may still be ineligible for learning. Other goals and build changes need their own evidence checks.

For an expired dialogue hint, review can [learn a timing condition](issues/AI-29/README.md#learning-when-to-offer-a-conversation) from repeated changes in a previous speaker's life state. The snapshot stores the evidence separately from advice and votes. At play time the harness checks the condition before using the one offer for that encounter. The driver gets the same short suggestion and can still solve the encounter without it.

The first batch includes the guard interaction in [AI-21](issues/AI-21/README.md). A second is the [missed equipment opportunity](issues/AI-22/README.md#a-second-equipment-case). In one run the character took an item and equipped it. In another the driver left it behind. A useful suggestion would apply only while the item is still available, appropriate for the character and an improvement over current gear. Verify transfer and equipment changes separately. Neither session received a learned breadcrumb, so neither should be counted as a vote for or against the suggestion.

The [birthsign replay](issues/AI-24/README.md) supplies a negative control. A future breadcrumb must check that the requested choice appears in the confirmation dialog. The same numeric option selected different controls after the list moved.

* **Start offline.** Derive candidate advice from verified changes in completed traces. Hold later runs aside and record when each candidate would have appeared, which live facts matched and whether its prediction held. Check wrong-room, wrong-actor, already-complete and failed-action controls. A historical match shows that a suggestion could apply. It cannot establish that showing the suggestion helped.
* **Try it on fresh runs.** Freeze the candidate set. Compare walkthrough alone with walkthrough plus breadcrumbs at the same build, driver, goal, starting conditions and budgets. Keep prepared checkpoint trials separate. Measure independently verified completions, turns to milestones, stalls, recoveries, cost and misleading suggestions. Check that the driver can recover when a cue is missing or advice is deliberately wrong.
* **Learn after scoring.** Record exposure, actual use, game evidence and confidence changes per version. A driver that found another solution contributes a new candidate. Untouched hints receive no outcome credit. Retire advice that repeatedly fails and retain proven advice across sessions. Preserve suspected build regressions even if an alternate path succeeds. Keep the goal judge independent of the advice store.

### Evidence from the prepared quests

**Proven on build 135.**
- **The stack works end to end:** the turn gate, senses v3, authored skills, data-driven judge and save tree.
- **Go Fish.** Sonnet 5.5 passed 6/6 with wider sight (AI-7, PR #15). Only S9 included `dead` on the crosshair target. The runs took 115–156 turns for the five untrapped runs and 256 for the one that was trapped, $1.3–1.9 each for the five.
- **A Venerable Vintage.** 6/6 across two routing versions (3/3 each), in 8–10 turns at about $0.10 each.
- **Gate R1:** 20/20.
- **Resuming from the 12-scale node:** 9–12 turns.
- **Repeatability.** The two X3 bots made the same 105 decisions and both passed. State first differed at physical sequence 810, inputs at 811, and the runs finished 195 game frames apart ([AI-5](issues/AI-5/README.md#repeatability-check-on-the-archived-go-fish-bot-runs)).

**Not proven.**
- **The model's value.** The scripted bot finishes Go Fish 3/3 in 105–106 turns. Completion alone cannot show what the model adds. Even from the same prepared save, the model may try a different interaction that exposes a port defect the script misses.
  - The bot (`MockDriver("go_fish")`, `MockDriver("venerable_vintage")`) is a control, not part of the model's runs. It is hand-written rules with the quest's steps built in, using the same observation and skills as the model.
  - A bot pass establishes one workable route. Investigate a failed model run at the first point where progress stopped before assigning a cause.
  - Sonnet chooses its actions from the goal, prompt and observations. Authored skills translate those decisions into physical inputs.
- **QA value.** Play has not yet produced anything QA can use: no Retail check, no second build, no replay and no game finding. Design gates 5 and 6 (the Retail action check and the distilled comparison) were skipped.
- **Coverage before the save.** The Go Fish seed sets Health 3000, Blade 50 and a sword (F1). The wine seed supplies six bottles. Label these starts `injected` and report which later interactions they exercised. They leave ordinary combat survivability and wine acquisition unverified, respectively.
- **Honest senses.** `inventory` only echoes the judge's watch list (`v3.py` `inventory_of`). It names the reward ("Jewel of the Rumare") before it is earned, and the model can't see anything else it picks up.
- **Not run:** control 1 of section 14.6 (senses withheld) for Go Fish.
- **Driver model.** The recent runs used Sonnet 5.5, a departure from decision 2 for session 1. Generalization across models remains unverified.

**Design rule (owner).** The model works from the real target (a person, creature or item), and every actor it sees carries alive or dead (done for `nearby` and the crosshair target, AI-7). Quest markers are a hint at most.
- The turn order in the prompt is already target first, then marker.
- The conflict is structural: `go_to {marker}` is the only long-range travel skill, because `go_to {ref}` needs a ref in `nearby`.
- Prompt lines on markers, looting and breath are Go Fish lessons in general wording, which is a risk of overfitting.

**Fable’s proposed next task (pending review).** Generate goals by quest ID and measure a held-out baseline.

`vibqa play start --quest <id>` builds the goal from `Oblivion.esm`:
- all stages watched, success on the stage flagged complete;
- the data-driven judge and one "told" sentence;
- no per-quest file and no `inventory_items`.

Prompt v4 is target first, with the compass labelled as a hint and a `--no-compass` switch.

Done when:
1. Generated SQ09 and SQ08 goals give the same verdicts as the hand-written ones: 1 bot run and 3 Sonnet runs each.
2. Go Fish is measured with no compass: 5 runs, pass rate reported whatever it is.
3. Six unprepared quests, chosen by a rule from the ESM and frozen in advance, are each run 3 times with a 150-turn cap and no console seed. The report gives the pass rate and labels every failure by the capability it lacked.

Size: 2–3 days, no shim change, about $40–60 of model time.

Why first: inventory, memory and the skill ladder are guesses at what blocks arbitrary quests. The baseline ranks the real blockers, and freezing the set before more prompt edits guards against overfitting.

**Then, in order.**
1. **QA pipe.**
   - What: a zero-token replay driver that reissues recorded actions, a second build, and one node save checked on Retail (`cross_save.py`, ESS diff).
   - Exit: replay reproduces the verdict at least 4/5 on build 135, a second build reports its first divergence, and a failing control is flagged.
2. **Honest character.**
   - What: the full inventory shown as changes (needs a shim change), magicka and fatigue, retreat, rest and potion skills, and reloading from a node on death.
   - Exit: Go Fish at least 3/5 with no console-set stats, or a documented level limit.
3. **Capability ladder, ordered by the baseline's failures.**
   - Likely first: travel to a named place with no marker, then wait or sleep, books and notes, and trading.
   - Exit: at least 70% on a tuning set and 50% on a frozen set of 10 or more quests (3 runs each), zero per-quest files, median $2 or less per quest.
4. **Scale.**
   - What: quest-edge tickets from nodes, a trial of a cheaper model, and a continuous New Game (gate 8).
   - Exit: the design's stop rule 3, yield per GPU-hour against scripted sweeps.

**Evidence for "arbitrary quests":** the pass rate on the frozen set, with every failure triaged as an AI stall, a harness problem or a game defect, and zero preparation per quest.

**Owner feedback after the review**

- Evaluation should default to compass off. Label optional hints separately. The New Game path hides markers and rejects marker travel. The original v3 quest runs still expose markers and accept `go_to {marker}`. Across `S8_full_r1..r5` and `S9_full_r1`, Sonnet used that action 12, 15, 14, 16, 19 and 17 times respectively. These passes leave marker independence unverified.
- Aim for success with any reasonably capable model and minimize spend. No specific new driver or daily dollar limit was selected.

**Questions and recommendations from the original review**
1. Compass off by default in evaluation, with on as a labelled assist. Recommended: yes.
2. Seed policy: are console seeds allowed only as labelled `injected` branches?
3. The rule for choosing held-out quests, and the pass target.
4. Who writes each goal's one "told" sentence: by hand, or from a walkthrough?
5. Record Sonnet as the driver and amend decision 2. Trial a cheaper model only after the baseline.
6. A daily spend cap. A failed 300-turn run costs about $4, so turn caps stay on.

Original suggestions from Claude Opus 5.5, subject to the owner feedback above.
1. Compass off by default.
2. Console seeds only as labelled exceptions.
3. Short side quests near the start, chosen by a fixed rule written down before any run.
4. The told sentence taken from the quest's first journal entry.
5. Sonnet as the driver.
6. The spend cap is the owner's number.

### Proposed first QA check

**Deferred.** This would test an exchange in isolation. Verify that both engines load the prepared save with six bottles and the same quest state. Perform the exchange on each. Loading a post-payment save on Retail would only test save compatibility.

Start with the archived `V2_sonnet_r1` wine hand-in on build 135. This injected save tests the exchange only. The current executable, play shim, seed and goal file match the archived SHA-256 hashes. The eight decisions used no marker travel. Of 46 log records, 41 have compiled inputs, starting with the camera toggle at sequence 0. The Wine click is sequence 36 and payment occurs during dialogue at sequence 40. Replay the compiled inputs once each in sequence, including the dialogue steps. Reissuing decisions through `fixed_list` would allow the skills to change the inputs. Report input delivery, the first state difference and the quest outcome separately.

- **Offline evidence.** The original traces for `V2_sonnet_r1` and `S9_full_r1` passed their respective judges. In memory, setting the watched reward count to zero throughout each trace left stage 100 intact. A stage-only gate passed both altered traces. The existing judges rejected both. Keep independent reward checks when generating goals.
- **Live check proposed.** Repeat on build 135 five times. Require at least four completions with stage 100, wine falling from six to zero and gold rising by 1,000. In a separate control, replace the Wine selection and following dialogue clicks with waits of equal duration. Require no payment and a failed verdict. Check a second pinned build only after qualifying the first. To claim Retail parity, perform the exchange on Retail from the same pre-action state.
- **Quest generation limit.** `TurnParseWatch` tracks at most eight stages per quest. The cached v5 name index has 90 of 343 named quests with more than eight distinct journal stages. Detect unsupported coverage before claiming to watch every stage.

**Open harness items carried forward:**
- Attack timeouts on moving targets: about 10% of turns.
- H-189 (scripted runs lack `hp`/`mp`) and AI-1 (the first frame is darker).
- Pathing items from AI-5: gates as edge attributes, `navmem`, slope costs and step size.
- Save tree: reload digest, cell-entry and interval triggers, and edges as replayable turn logs.
- Admission age priorities.
