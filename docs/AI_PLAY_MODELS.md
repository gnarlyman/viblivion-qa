# Selecting and evaluating a play model

The provider decides how to call a model. The model ID is passed through without a catalog or a quest-specific allowlist. Choose any ID supported by the selected provider. When switching providers, supply a model explicitly. Existing Claude configurations still work.

| `--driver` | Requires | Protocol |
| --- | --- | --- |
| `codex-cli` | Installed and signed-in `codex` on PATH | One ephemeral `codex exec` thread per decision, closed JSON Schema, optional `--reasoning-effort` |
| `claude-cli` | Installed and signed-in `claude` on PATH | One stateless Claude call per decision with structured output |
| `openai-compatible` | A local or hosted Chat Completions endpoint and its model ID | Non-streaming system and user messages, one JSON action as assistant text. The system message includes the response schema. |
| `deepseek` | `DEEPSEEK_API_KEY` for the official endpoint (or a configured `api_key_env`) and a model ID | DeepSeek Chat Completions at `https://api.deepseek.com`, with optional `--reasoning-effort` |

`external` is an operator input channel. `mock` is for controls. Neither is eligible as autonomous learning evidence.

## Start a run in the WebUI

Open **AI Sessions → Start run**. Choose a ready Viblivion build and a goal. New Game can start at the title. Campaign goals need a checkpoint on the selected build. Search by session or checkpoint ID to find older saves. **Run → Continue from last save** on a campaign session pins the displayed checkpoint and preselects its build, goal and model when available. A new branch preserves the parent. The form uses the server’s default turn limit, so review limits before starting.

Enter the model ID for the selected provider. For a text model, turn off screenshot requests. The OpenAI-compatible option uses the server’s `[play.roles.driver]` endpoint and key environment variable. DeepSeek uses the server’s configured DeepSeek endpoint and key, or the official endpoint with `DEEPSEEK_API_KEY` when the server’s provider is something else. Set the endpoint and environment variable before starting the server. The form never accepts an endpoint. When a provider needs an API key, the **API key** control in the Driver card can save a replacement key on the server for WebUI launches. Saved keys are stored under `<artifacts_root>/secrets/play_keys/` with owner-only permissions where supported, never returned by the API, and injected only into the spawned play process environment (the game process strips model credentials). A saved key overrides the server environment value for WebUI launches; **Clear saved key** falls back to the environment. Saved keys do not affect a separately started CLI command. Anyone with access to the dashboard can start runs against the host’s accounts, set or clear saved keys, and request stops. Restrict access to trusted operators.

The optional `[play] web_shim` setting selects a dedicated play DLL for WebUI launches. A relative path starts at the config file’s directory. Without it the ordinary shim setting applies. **Start run** launches the play CLI once and waits for the session’s first status. Check `<artifacts_root>/logs/play-<session_id>.log` for startup failures. **Stop run** requests normal teardown and keeps committed checkpoints. Recoveries share the original limits and get their own session IDs. The form uses the bundled guide. For a frozen breadcrumb file, custom walkthrough or an explicit cross-build experiment, use the CLI.

### Run limits

Choose **Limit type** before starting. Only the visible limits apply. A recovery uses the remaining budget and never turns a disabled limit back on.

| WebUI choice | CLI example for `play start` | When the run stops |
| --- | --- | --- |
| First limit reached (default) | `--limit-mode combined` | The first of model turns, active play or elapsed time. Defaults are 80 turns, 15 active minutes and 240 elapsed minutes unless configured otherwise. |
| Elapsed time | `--limit-mode wall --wall-limit-s 5400` | 90 real minutes including startup, slot waits, pauses and model responses. Shutdown and cleanup can take longer. |
| Active play time | `--limit-mode active --max-active-ms 1800000` | 30 minutes of simulated play measured at turn boundaries. The final action can run past the threshold. Model thinking time is excluded. |
| Model turns | `--limit-mode turns --max-turns 300` | 300 model decisions, with no time budget. |
| Unlimited | `--limit-mode unlimited` | No turn or time budget. Use **Stop run** to end play manually. |

All modes retain normal goal completion, recovery counts, stall detection, per-call timeouts and game safety checks. Unlimited can keep consuming model usage and disk space. It does not automatically restart a finished session. A time limit can interrupt a turn, so resume from the latest committed checkpoint.

## Play without pauses: `rt-play`

`situation-v1` stops the game for each decision and asks one large model. `rt-play` never stops it. It has the same journal, goals,
places and actions, and two models share the work:

- A **decision model** (Gemini Decision 2) picks the next action from a ready list. It answers in 0.15 to 0.6 seconds, and the game runs
  on meanwhile. With an enemy close, her shield is up while she thinks. It is asked only when there is something to decide: the next step
  of a new plan is taken without a question when no enemy, no injury and nothing new at hand speaks against it.
- A **planner** (Astra 6.3 through `codex-cli`, low effort, since 2026-12-25) writes the larger plan in the background: a strategy, up to eight steps and what
  to look up. Its steps join the list, the next one first.

A new plan is asked for when the journal moves on, a step fails, the steps run out, the plan gets old, or the decision model is unsure or
says that the plan no longer fits. In doubt she does only what can be done on the spot, for 12 seconds at most, until the plan is there.

One session from a save:

```powershell
uv run vibqa play start --build-id <build> --goal own_life --from-node <save> --decision-mode rt-play --real-time `
  --planner-provider codex-cli --planner-model <model> --planner-effort low --limit-mode wall --wall-limit-s 900
```

One character from the new game on. The same command continues it later:

```powershell
uv run vibqa play career <name> --build-id <build> --character own_choice --alignment chaotic_good `
  --decision-mode rt-play --driver codex-cli --model <planner model> --reasoning-effort low
```

A career plays the tutorial, the first steps of the main quest and then a life of the character's own. After a death or a dead end it
goes on from an earlier save ([AI-379](issues/AI-379/README.md)). With `--character knight` the character is given, with `own_choice` the
planner decides who it is. A career plays on a copy of the code, so edits do not reach a running game.

In the WebUI choose the mode **rt-play**. With the goal **New Game** it creates the character and plays the tutorial; for that it needs a
planner. The other goals start from a save. The Gemini key comes from the saved keys or from `GEMINI_API_KEY`. The goal `soak_explore` is a different thing: a test drive through the world without
quests, for finding crashes and broken pictures.

`--alignment` ("Moral compass" on the page) gives a character one of the nine alignments, or a `random` one. It is chosen once and stays with all
her saves. It decides which quests she takes and when she may steal ([AI-553](issues/AI-553/README.md)). Older saves are Lawful Good.

The **AI Sessions** page counts the calls to the decision model, their tokens and their price: for all sessions, for today and for each
session. It also shows what the characters were doing, with the time they played. Each call is one line in `ai_sessions/_usage/decision_calls.jsonl`, tests included.

A session keeps its record under `situation/`: `choices.jsonl` has each choice with its certainty, `plans.jsonl` each plan with the
reason it was asked for, and `overtaken.jsonl` the answers that the game had overtaken.

To see where a session lost its time and what looks wrong in it ([AI-578](issues/AI-578/README.md)):

```powershell
.\.venv\Scripts\python.exe -m vibqa.cli rt-play review <session>
```

## Reproduce the matched tutorial setup

Run one command at a time after checking host capacity. Use a new session ID for every start. The default for New Game is one automatic recovery from an eligible checkpoint, sharing the original limits.

```powershell
$env:VIBQA_SHIM_DLL = 'E:\ViblivionQA\shims\play_new_game\vib_sdl2_shim.dll'
$common = @('play','start','--build-id','135','--goal','new_game','--max-turns','400',
            '--max-active-ms','2700000','--wall-limit-s','3600','--recoveries','1',
            '--breadcrumbs','docs\issues\AI-29\NG_v3_review_v4_timed.json')
.\.venv\Scripts\python.exe -m vibqa.cli @common --driver codex-cli --model gpt-6.1-terra --reasoning-effort low
.\.venv\Scripts\python.exe -m vibqa.cli @common --driver codex-cli --model gpt-6.2-sol --reasoning-effort low
.\.venv\Scripts\python.exe -m vibqa.cli @common --driver claude-cli --model claude-sonnet-5-5
```

The illustrated snapshot requires its original build, executable, shim, goal and senses. Omit `--breadcrumbs` or select a compatible snapshot on another build. All New Game drivers use clean senses with no compass targets. The game pauses during a decision. Models receive the goal, driver rules, recent decisions, saved note, current observation, and any relevant walkthrough or breadcrumb. An inspection or a navigation problem can also supply a screenshot. Use `--no-driver-images` for a text-only model. This setting applies to automatic recoveries too.

## Bring another model

For a local text model serving Chat Completions, replace the endpoint and ID with those from the local service. The example reuses the setup above.

```powershell
.\.venv\Scripts\python.exe -m vibqa.cli @common --driver openai-compatible --model local-model-id --driver-base-url http://127.0.0.1:1234/v1 --no-driver-images
```

Use an explicit HTTPS base URL for a hosted service. Set `--driver-api-key-env VIBQA_MODEL_KEY` to name the environment variable that already holds its bearer token. The service receives the gameplay prompt and any requested image. Never put the token in the URL, command line or configuration file. Supplying a URL on the command line does not reuse a configured credential. `OPENAI_API_KEY` and `DEEPSEEK_API_KEY` are reserved for their official API hosts. Anonymous and plain HTTP access is limited to loopback. The driver appends `/chat/completions` unless already present. Native protocols other than those in the table need an adapter or a compatible gateway.

The same choices can be configured in [config.toml](../config.example.toml) under `[play.roles.driver]` using `provider`, `model`, `images`, `reasoning_effort` for Codex or DeepSeek, and `base_url` and `api_key_env` for Chat Completions or DeepSeek.

## Use DeepSeek

Select **DeepSeek API** in the WebUI, or use `--driver deepseek --model ...` on the CLI. The driver calls DeepSeek's OpenAI-compatible Chat Completions endpoint. `DEEPSEEK_API_KEY` is the default credential for the official `https://api.deepseek.com` endpoint; to use another host, set `--driver-base-url` and an explicit `--driver-api-key-env` (or `base_url` and `api_key_env` in `[play.roles.driver]`). A custom remote endpoint does not inherit the official key automatically. Loopback endpoints may be anonymous.

```powershell
# Official endpoint. Set DEEPSEEK_API_KEY first. WebUI launches can use a key saved in the form instead.
.\.venv\Scripts\python.exe -m vibqa.cli @common --driver deepseek --model deepseek-flash --reasoning-effort high

# Text-only model: do not request screenshots.
.\.venv\Scripts\python.exe -m vibqa.cli @common --driver deepseek --model deepseek-v4-pro --no-driver-images
```

```toml
[play.roles.driver]
provider = "deepseek"
model = "deepseek-flash"
reasoning_effort = "high"  # optional; DeepSeek also accepts none, low, max and OpenAI aliases
images = true  # DeepSeek Flash accepts PNG screenshots; deepseek-v4-pro is text-only
# base_url = "https://api.deepseek.com"  # optional override for a compatible gateway
# api_key_env = "VIBQA_MODEL_KEY"  # required for a non-official remote endpoint
```

The model ID is passed through unchanged. At the time of writing DeepSeek's current models are `deepseek-flash` and `deepseek-v4-pro`; the retired `deepseek-chat` and `deepseek-reasoner` names are not offered as suggestions. On the WebUI, the DeepSeek effort choice **None (non-thinking)** or CLI `--reasoning-effort none` disables thinking. DeepSeek's thinking output (`reasoning_content`) is not part of the action; only the final message content is validated. With thinking enabled, output token counts include reasoning tokens. Cost is reported as unknown unless the server returns a dollar amount.

## Evidence and limitations

Watch the WebUI's AI Sessions page (`#ai`) or use `play status <id>`. Use `play stop <id>` on the currently active branch. Review `manifest.json`, `driver_io.jsonl`, `turns.jsonl` and `result.json` in the session directory. Check the raw game observations for the effect of a chosen action. A provider response or model explanation cannot establish success.

- Every provider uses the normal action validator, repair limit, skills, checkpoint rules and private goal judge. Operator input, mock traces, repairs with missing evidence and recovery branches cannot supply independent breadcrumb votes.
- When a notification interrupts arrival, [`last.resume_play`](issues/AI-34/README.md) asks the model to return to play. A premature `done` receives the usual correction attempt. The model handles the menu and the judge still needs fresh gameplay samples.
- Codex uses a separate working directory, overrides model instructions with the game rules, ignores user configuration, disables shell, apps, web search and delegation, and accepts only a single tool-free answer from a fresh thread. Its event stream reports a thread ID and token counts. The recorded model is the explicit CLI selection. There is no independent server-side model attestation.
- Chat Completions accepts servers with limited metadata for play. Learning also requires a unique completion ID, a consistent reported model, an ordinary stop, positive output usage and a fully reproducible prompt and action record. A service may resolve a model alias. The audit checks that the reported identity stays stable.
- Use the cost fields only when the provider reports a dollar amount. Codex CLI, DeepSeek and compatible endpoints currently show unknown cost. Input tokens exclude separately reported cache hits. Missing usage cannot prove zero consumption.
- For comparisons, hold the game, snapshot, goal, time limits, image policy and recovery budget fixed. Count fresh completions, completions with recovery, failed attempts and interruptions separately. Provider latency, invalid responses and retries help explain differences. One run per model is exploratory.

See [the first Sol and Terra comparison](issues/AI-33/README.md).
