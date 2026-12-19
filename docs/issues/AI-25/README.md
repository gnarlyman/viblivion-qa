# AI-25 Learning from verified autonomous play

_Formerly H-214._

**Harness / QA Runner and Scripts and WebUI. Implemented locally on build 135, revision `5a9f1a04a55175054060f31393f57e5cf2d162c3`.** The driver used to lose useful decisions between independent starts. The harness can now extract, show and review optional advice. This experiment measures repeatability of Viblivion QA. A tutorial completion alone cannot establish Retail parity.

**Audit correction.** [AI-28](../AI-28/README.md) identified an in-game load in `NG_crumb_01`. Its vote, new candidates and the resulting 12-entry snapshot are historical. Use the [recomputed snapshot](../AI-28/NG_full_03_v2_audited.json) for future tests.

## What reached Sonnet

The first snapshot was mined from `NG_full_03`. It contains ten candidates. Each session's manifest includes exactly the same snapshot under `options.breadcrumbs`, or null for the control. The SHA-256 of the canonical snapshot payload is `7caf089c0d5a22af56cfd6ac2b5854f81f5dc95978d664159176039463b2a661`. The schema, goal hash, senses, build ID, game revision, executable and shim hashes pin compatibility. Relearn after incompatible changes.

* A four-word phrase repeated across orders, a nearby landmark and no prior audience can suggest making room. Verify the actual speaker in the dialogue menu.
* After an audience, a nearby living friendly actor can suggest who to follow. Check actual displacement, distance and final target. Approaching a speaker is verified separately by the new conversation.
* A dead actor can suggest a key only if the inventory view is complete and the key is missing. Opening a body alone earns no credit. A container-side click and a real inventory increase are required.
* A door can suggest its onward route only while that reference exists in the current area, subject to the observed conversation and key prerequisites. Check an activation and live entry into the expected cell.

The driver receives one brief `breadcrumb` with advice, expected effect and confidence at the relevant decision. It may choose a different action. A target must be live in the loaded world, including the appropriate life state for an actor. A close threat or critically low health suppresses offers. There are no saved inputs, old menu indices, quest markers, quest-specific branches, camera poses or waypoints to replay. This version omits equipment and birthsign choices. In particular [the wrong birthsign](../AI-24/README.md) in the source creates no candidate.

![Turn 102 of NG_crumb_01 in Chromium showing the walkthrough and learned suggestion separately](advice.png)

![Turn 101 verifies a crossing offered on turn 65, with its original source turn](verified.png)

## Evidence and scoring

`breadcrumb_audit.py` checks a fresh title with zero saves, launch and exit records, provenance, model requests and responses, turn ordering and physical shim observations and inputs. It reruns the independent New Game judge, including the sustained outdoor observation check. Only retained, clean Claude CLI sessions with a single accepted action per decision are eligible. The first auditor rejected any invalid reply. This batch exposed autonomous corrections in which the game remained frozen. Review now accepts one retry only when the validator reproduces the exact rejection, both replies came from the model, the new prompt is identical except for the validator feedback and the accepted action matches the journal. The two calls still count as one decision. A checkpoint branch, operator intervention, fallback or missing record disqualifies the attempt from voting. Local files are unsigned. This checks their consistency.

`breadcrumbs.py` mines verified effects and matches by area and reference. It uses the compact live view to name targets, the full shim observation to check their state and physical delivery to attribute actions. It remembers one exposure per area, kind and reference per attempt. Each suggestion has a bounded window after exposure. Making room gets six decisions, following an escort ten, meeting a speaker twelve, getting a key 26 and taking a door 48. A same-target attempt can fail if a door leads elsewhere or the route repeatedly stalls. Death, expiry and choosing a different target do not by themselves penalize a suggestion.

`breadcrumb_store.py` replays each exposure and evidence event against the exact snapshot. It rejects mismatches, repeated sessions, duplicate traces and attempts started on a different batch. One audited attempt contributes at most one vote per entry. The score is `(1 + verified) / (2 + verified + failed)`. Three wins and at least 80% promote an entry to permanent retention. Contradictions can demote it. At 25% or lower it is excluded from retrieval. Retired entries remain in history for QA. Future snapshots can add candidates from new successful traces. This is local memory across attempts, without any change to model weights.

The live outcome and the later review are separate. During this batch, [two stalls](../AI-26/README.md) exposed an ambiguity. The original tracker recorded an inconclusive wait for dialogue. An additional retrospective check treats a delivered, blocked retreat with under 50 units of movement and a repeated matching order after input in the same window as a failed suggestion. It requires both pieces of evidence. This refinement was developed using this batch. The original logs and the scores under the original rule are retained. If all verified retreats ended over 100 horizontal units farther from the landmark than all such failures, review proposes a revised suggestion with a rounded reference distance and a suggestion to sidestep an obstruction. It starts untested at 50%.

## Checkpoint context

The first recovery of `NG_crumb_02` received an unnecessary reminder to approach the Emperor. The original attempt had already spoken to him before checkpoint `NG_crumb_02_t01944`. New checkpoints in sessions with breadcrumbs store the current cell and observed speakers so a reload can skip a completed introduction. Leaving the area clears this memory. Pending actions and votes stay with the original attempt. Older saves lack this context. This change was tested offline after the games launched.

## Reproduction

Use fresh output names. Snapshots and session reviews are immutable. A corrected analysis uses a separate review directory. Start the model from the title once per session ID, following the host admission checks. Remove `--breadcrumbs $v1` for the walkthrough-only control. The same model, prompt, goal, walkthrough and limits apply to both groups. One automatic recovery is available after a stall or death within the original budget.

```powershell
$root = 'E:\ViblivionQA\ai_sessions'
$v1 = "$root\_breadcrumbs\NG_full_03_v1.json"
$v2 = "$root\_breadcrumbs\NG_full_03_v2_audited.json"
$env:VIBQA_SHIM_DLL = 'E:\ViblivionQA\shims\play_new_game\vib_sdl2_shim.dll'
.\.venv\Scripts\python.exe -m vibqa.cli play breadcrumbs learn NG_full_03 --out $v1
.\.venv\Scripts\python.exe -m vibqa.cli play start --build-id 135 --goal new_game --driver claude-cli --model claude-sonnet-5-5 --max-turns 400 --wall-limit-s 3600 --max-active-ms 2700000 --recoveries 1 --session-id NG_crumb_01 --breadcrumbs $v1
```

Historical replay of `NG_open_01` through `NG_open_04` matched the opening order on turns 10, 10, 13 and 11 respectively. None received the suggestions. They contribute no votes. `NG_reference_05`, `NG_full_02`, `NG_title_02` and `NG_title_09` are rejected as checkpoint, operator-controlled, mock and external attempts respectively.

## Build 135 results

The four concurrent title starts used Claude Sonnet 5.5 with the Claude CLI. The goal, prompt (SHA-256 prefix `c9868a91dda6`), walkthrough, senses, build, shim and budgets matched. The walkthrough-only control received no breadcrumb in either attempt. The [input snapshot](NG_full_03_v1.json) stayed frozen. None of the runs used the revised stall detector, saved conversation context or [reviewed snapshot](NG_full_03_v2.json).

| Start | First attempt | Automatic recovery | Total decisions | USD |
| --- | --- | --- | ---: | ---: |
| `NG_crumb_01` | Reached 10 valid outdoor samples after an [in-game load](../AI-28/README.md) | Load menu bypassed branch tracking | 295 | 4.701071 |
| `NG_crumb_02` | Died on decision 269 in Imperial Subterrane | `20261215_093635_436e` stalled in the sewers after 105 decisions | 374 | 5.955713 |
| `NG_crumb_03` | Turn limit in the sewers | None | 400 | 5.984715 |
| `NG_crumb_control01` | Stalled after 46 decisions | `20261215_092043_c570` passed after 206 decisions, 10 valid outdoor samples | 252 | 3.672299 |

**Zero of three starts with breadcrumbs completed the tutorial without reloading.** One reached the exterior after an in-game load. The single control completed it only with recovery. The starts cost $20.313798 together. All three with breadcrumbs reached the sewers, including one recovery. The result supports learning individual actions. It cannot establish a completion-rate improvement. The two incomplete runs both reached [the same local sewer gate](../AI-27/README.md).

![First breadcrumb run outside after a reload](exit-01.png)

![Last frame of the second run before checkpoint recovery](death.png)

![Walkthrough-only control outdoors after an automatic reload](control-exit.png)

The independent [opening check](../AI-21/check_opening.py) verified name entry, a guard inside, completed dialogue, passage and a subsequent clean checkpoint for all four. Turn numbers below are zero-based and refer to first attempts only.

| Start | Passage | Substructure | Caverns | Subterrane | Sanctum | Sewers | Outdoors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 01 | 18 | 64 | 101 | 136 | 232 | 275 | 294 |
| 02 | 99 | 147 | 180 | 198 | — | — | — |
| 03 | 155 | 204 | 237 | 258 | 329 | 366 | — |
| Control | 19 | — | — | — | — | — | — |

## What the next run inherits

The corrected review excludes the first attempt that loaded a save, the recovery sessions and the control. The original source supplies the initial candidates. Two eligible attempts contributed evidence. The blocked retreat retired at 25%. Nine other entries remain available. None reached permanent retention.

```powershell
.\.venv\Scripts\python.exe -m vibqa.cli play breadcrumbs learn NG_crumb_02 NG_crumb_03 --base $v1 --out $v2 --review-dir "$root\_breadcrumbs\v2_audited_reviews"
```

## Superseded scores from the original batch

These figures include the ineligible run. They explain what was displayed during the first review. The three starts received 28 suggestions. The model made a matching attempt in 26 cases. Twenty expected changes were verified. The original live rule left six followed suggestions without a verified effect, including one pending at the turn limit. Review classified two of these as blocked retreats with repeated orders. Four remained inconclusive. Two suggestions were ignored. The verified outcomes are associations. A matched action could also have been chosen using the walkthrough.

| Suggestion | Verified | Failed | Ignored or inconclusive | Reviewed score |
| --- | ---: | ---: | ---: | ---: |
| Make room at the gate | 1 | 2 | 0 | 40% |
| Follow Baurus | 3 | 0 | 0 | 80% |
| Locate the Iron Key | 3 | 0 | 0 | 80% |
| Enter Imperial Substructure | 3 | 0 | 0 | 80% |
| Enter Natural Caverns | 3 | 0 | 0 | 80% |
| Enter Imperial Subterrane | 3 | 0 | 0 | 80% |
| Approach the Emperor | 1 | 0 | 2 | 66.67% |
| Enter the Sanctum | 0 | 0 | 3 | 50% |
| Enter the sewers | 2 | 0 | 0 | 75% |
| Cross to City Isle | 1 | 0 | 1 | 66.67% |

Five entries reached permanent retention. The original review added two candidates. Approaching Baurus after the Emperor's conversation comes from turn 156 of `NG_crumb_01`. The revised retreat compares 424 horizontal units of clearance in the quick success with 242 in both blocked attempts and suggests changing angle if movement stops early. It takes precedence over the weaker original. The eventual audience in the two slow starts happened well outside the original observation window.

![Reviewed confidence and per-attempt evidence for NG_crumb_02 in Chromium](review.png)

The two new candidates were shown during the diagnostic `NG_nav_full_01` run. Both were removed during the corrected audit. Chromium on a separate no-worker server at port 18797 showed the live batch, source, shown and verified turns and the later review without browser errors. All six game processes exited cleanly and the runner removed their sandboxes.
