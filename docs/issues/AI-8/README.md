# AI-8 Starting AI play at New Game

_Formerly H-197._

**Harness / QA Shim and QA Runner & Scripts. Fresh launch verified locally on build 135 (`5a9f1a0`).** [Playtesting objective](../../AI_PLAY_DESIGN.md#what-ai-play-tests) and [current plan](../../AI_PLAY_POC_SPEC.md#current-priority-from-the-owner).

The earlier play launcher loaded a save and started the gate when a world cell was ready. That bypassed the player's first choices. A fresh launch needs a gate at the title before the player has a cell. The sandbox also normally suppresses the startup movies.

## Scope

`--goal new_game` selects senses 3, an empty save directory and the sandbox template's movie settings. It disables the console and god mode. The long quit timeout keeps the game's harness clock active without a load command. The clean driver gets visible choices and text, nearby targets with actor life state, and no quest marker travel, private quest watch or reward counts. It can type a name via key events only during character creation. Scripted raw inputs and a random starting walk are rejected. A separate continuation uses `--from-node` with a verified New Game lineage. Report that branch separately from a fresh start. See [AI-11](../AI-11/README.md) for the distinction between loading correctly and being able to continue.

## Input probes

All sessions below used build 135 and an isolated copy of the shim. Session artifacts live under `E:\ViblivionQA\ai_sessions\<id>\`. Check `shim.log`, `turns.jsonl`, `result.json` and `frames\`. External inputs here establish harness behavior only.

- `NG_title_07` timed out at 180 seconds before the title. Feeding the audio callback from OpenAL's silent device helped the voiced movies but left later frames waiting on the performance counter.
- `NG_title_08` also used real performance counters during startup. It got through the movies, then the gate rejected a background present before the first turn. Allow background movie playback outside captures during startup. Continue to reject off-thread captures and off-thread world presents.
- `NG_title_09` reached the title with the original startup sequence. The first click exposed the confirmation. The next selected Yes. The input log records both button releases. No model calls were made.

The unskipped opening in `NG_title_09` exposed two more harness problems. The turn gate armed the screenshot at frame 1443 and delivered the next observation at 4922. The screenshot still showed the transition. Refresh the capture after a gap in game ticks. Also, invisible face sliders filled the 160-tile buffer. The driver saw only Done. Sending the name keys without first focusing the name field triggered the game's validation message.

![Name entry control, NG_title_09](t0006.png)

![Fresh title screen before any input, NG_title_09](t0000.png)

![Confirmation after choosing New, NG_title_09](t0002.png)

- `NG_title_10` skipped the opening cinematic using one Activate input at frame 1457. The refreshed image at 1461 showed creation. Filtering hidden subtrees exposed the name field, but a click at x=270 missed. This text tile uses its center as its horizontal anchor.
- `NG_title_11` clicked at x=175 on the 640×480 frame, entered Ari and accepted Imperial. A look action turned the player toward the prison gate. The title had reported 20 seconds of breath, and the new character had 16. Combining these values falsely reported the prisoner underwater. Start the breath baseline in the world.

![Successful name entry in NG_title_11](name.png)

![After turning in the prison in NG_title_11](prison.png)

## First autonomous opening

`NG_model_01` on build 135 used Sonnet 5.5 through `claude-cli`. All 10 decisions were the model's. The remaining records were skill inputs. There were no human decisions, seed saves, pre-roll, marker actions, compass observations or private quest and inventory fields in model observations. As permitted by the owner, the shim requests a skip for the opening movie using one poll of Activate after title confirmation. The physical record at sequence 1 has `after.opening_skip_requested=true`. The startup logos still play.

- The model chose New and Yes, focused the name field, entered Hero, chose Done and confirmed Imperial. It selected the name field three times. The last two selections were redundant.
- [Frame 10](world.png) shows the player in prison cell `0001FBB9`. The first world observation correctly reports dry land and five living NPCs. The model chose to approach Valen Dreth (`0001FC43`). The player moved from (568, −54, −108) to (365, −84, −42). Frame 20 shows the movement tutorial. The model selected Continue. Frame 21 shows the locked gate.
- The run ended at the requested ten-turn cap after 79.6 seconds and $0.075749. The sandbox was removed. The session verdict is `unverified`. This verifies the opening and control of the player once. It leaves tutorial completion, repeatability, function coverage and Retail parity open.
- Follow-up observation fixes have unit tests. The name field now labels its empty cursor as ready for typing. The five movement key placeholders in the raw tutorial text now use the sandbox labels visible in frame 20. The pilot predates those two wording changes.

![Hero in character creation, NG_model_01](t0008.png)

![Movement tutorial, NG_model_01](t0020.png)

![Gate after Continue, NG_model_01](t0021.png)

## Repeating the check

Use the separate New Game shim built from this checkout. The earlier play DLL predates boot gating.

```powershell
$env:VIBQA_SHIM_DLL='E:\ViblivionQA\shims\play_new_game\vib_sdl2_shim.dll'
.\.venv\Scripts\python.exe -m vibqa.cli play start --build-id 135 --goal new_game --driver claude-cli --model claude-sonnet-5-5 --max-turns 10 --wall-limit-s 540
```

The fake mailbox tests cover title entry, refusing prepared starts and raw or marker actions, and the negative case where waiting at the title cannot advance the game. Check physical delivery, the matching menu transitions and a world action in the live trace before claiming progress. A model's `done` response supplies no independent proof.
