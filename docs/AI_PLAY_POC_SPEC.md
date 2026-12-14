# Implementation spec • AI play proof of concept (`vibqa play`, session 1)

**Approved by the repository owner on 13 December 2026 · Harness / QA · QA Shim, QA Runner & Scripts**

This is the agreed first implementation that follows the three review passes in [AI_PLAY_DESIGN.md](AI_PLAY_DESIGN.md). It is a build specification. Where it differs from the design document, this file wins for session 1. Nothing here has been built or run yet.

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

Turn mode requires `VIBQA_DRAIN=1`, a resolved `harness_tick` range, `im` and `pPlayer` RVAs, and effective `iRHIWorkerThreads=0`. If any is missing, log the reason, write `gate_error.json` to the mailbox and push `SDL_QUIT`.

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
3. **INI.** `sHarnessLoadSave=weye`, `fHarnessLoadDelay=1.5`, `bHarnessAlwaysActive=1`, `bHarnessGodMode=0`, `fHarnessGameHour=-1`, `Display:iRHIWorkerThreads=0`, `Display:iMaxFPS=0`, `Audio:bMusicEnabled=0`, 640×480. No `fHarnessQuitAfter`, `sHarnessConsole` or `sHarnessShots`.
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
