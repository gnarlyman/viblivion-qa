# AI-21 Getting from character creation to the secret passage

_Formerly H-210._

**Harness / QA Runner and WebUI. Fixed locally on build 135, game revision 5a9f1a0.** The opening is a repeatable checkpoint for developer QA. Its result is independent of the sewer exit verdict.

## Why it took so long

[AI-20](../AI-20/README.md) fixed name entry. In the next fresh start, `NG_full_02`, the character entered play on decision 4, but the guide missed that first arrival. The driver repeatedly waited or moved around the corners while Renault repeated her order. Standing inches from the wall left the window outside the frame. The window is part of the architecture and has no independently searchable live target. The party finally entered on decision 49.

![The order repeated while the camera faced the wall in NG_full_02](wall.png)

A separate human-controlled camera check, `NG_inspect_probe01`, loaded `NG_guide_01_t00021`. Looking back across the room from the gate and up 32 degrees exposed the barred window. This is an assisted probe. It cannot count toward autonomous starts.

![The same wall from across the cell, looking up](window.png)

## Change

The first playable cell after character creation receives the same arrival lookup as later areas. A four-word sequence unique to one paragraph can retrieve that paragraph from recent speech or notifications. The walkthrough describes the wall relative to the gate. The driver chooses its action. A missing match leaves all pages and actions available. There are no private coordinates in the advice. A directed `inspect` can turn and request a screenshot in one decision. A plain inspection still takes zero simulation frames.

On turn 13 of `NG_open_03` the guard's order retrieved page 3. Sonnet chose to back away from the gate. The wall stopped the retreat after roughly 328 units, which explains the movement result **blocked**. The next decision was to listen. The Emperor began the conversation. The four opening trials used the gate as a landmark without requesting screenshots.

![Chromium view of turn 13, the matched line, passage, source and resulting decision](guide.png)

![Audience in NG_open_03](audience.png)

![Following Baurus through the secret passage](passage.png)

## Evidence

Fresh title screen, empty save directory, Sonnet 5.5, no prepared save, external input, fallback decision, compass or marker action. All passed the read-only [opening check](check_opening.py) at 80 HP. These are zero-based model decision numbers. The checkpoint column identifies a later verified save with an unassisted lineage.

| Session | Name | Playable | Guards inside | Emperor dialogue closed | Beyond passage | Checkpoint |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| NG_full_02 before changes | 2 | 4 | 49 | 56 | 59 | NG_full_02_t00223 |
| NG_open_01 | 2 | 4 | 11 | 15 | 17 | NG_open_01_t00146 |
| NG_open_02 | 2 | 4 | 11 | 16 | 18 | NG_open_02_t00147 |
| NG_open_03 | 2 | 4 | 14 | 18 | 20 | NG_open_03_t00140 |
| NG_open_04 with [inventory and lock context](../AI-22/README.md) | 2 | 4 | 12 | 16 | 19 | NG_open_04_t00156 |

The first three trials shared prompt hash prefix `ca607e34a27b`, 45 decisions and zero recoveries. They cost $1.776493 together. The fourth used a revised prompt, 60 decisions, zero recoveries and cost $0.771441. All four ended at the configured limit. Their whole-tutorial verdict remains **unverified**. These runs measure the opening on one build and model. They do not isolate the contribution of each change.

The check reads the actual name tile, live guard positions inside the gate, a completed dialogue interaction and a later living player below the initial room in the prison passage. Only the offline check knows the build-specific guard references and bounds. Run it from the repo root with completed session directories.

```powershell
$root = 'E:\ViblivionQA\ai_sessions'
.\.venv\Scripts\python.exe docs\issues\AI-21\check_opening.py "$root\NG_open_01" "$root\NG_open_02" "$root\NG_open_03" "$root\NG_open_04"
```

The same command with `NG_full_01` fails at name entry. `NG_inspect_probe01` fails the fresh model start check. Automated controls cover ambiguous or short matches, a mention of the current room, invalid camera angles and menu-only observations. Playwright Chromium on a separate no-worker server at port 18793 verified the expanded turn and source with no browser errors.
