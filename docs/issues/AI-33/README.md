# AI-33 — Missing Codex event evidence after a retried decision

_Formerly H-222._

**Open. Harness / QA Runner and Scripts.** Build 135 (`5a9f1a0`), Codex CLI 0.177.4, 15 December 2026. The first Sol run continued after the response was rejected. Its original journal cannot establish what happened in that call and cannot supply independent breadcrumb votes. No game or Retail defect is claimed.

## Evidence

In `NG_models_sol_01/driver_io.jsonl`, decision 9, call 0 returned process exit code 0 after 15.569 s. The driver rejected an unexpected event stream. It did not expose an action. Call 1 at the same gate supplied a valid reply. The first call did not preserve the event types or usage. Repeating the isolated prompt later produced the ordinary four events. The original cause is unknown. A retry cannot fill the original evidence gap.

The [Codex driver](../../../src/vibqa/play/codex_driver.py) now records bounded event and item types on unexpected replies without retaining arbitrary tool payloads. It still requires one thread, one turn, one final model answer and a matching completion with valid token counts. [Controls](../../../tests/test_play_codex_driver.py) reject extra messages, commentary, tool calls, partial output and impossible counts. Keep this case open until an unexpected stream can be classified. Only handle a new benign event after verifying its semantics. The [audit](../../../src/vibqa/play/breadcrumb_audit.py) must continue rejecting unverifiable actions.

## Matched trial

**Sol passed after an automatic recovery. Terra reached City Isle continuously, with its exit unverified.** [Sol exit](sol-exit.png) · [Terra exit](../AI-34/city-isle.png) · [Terra notification](../AI-34/notice.png)

One fresh start for each model with [the same settings](../../AI_PLAY_MODELS.md#reproduce-the-matched-tutorial-setup). Both used low reasoning effort, 400 decisions, 45 minutes of game time, one hour of wall time and one automatic recovery within those limits. The build, New Game goal, model-facing rules, walkthrough, dedicated play shim and [timed v4 breadcrumbs](../AI-29/NG_v3_review_v4_timed.json) were held fixed. No human or external driver was used. Codex is identified by the explicit model argument. The event stream has no independent backend identity or dollar cost.

[Both completed trial records](both.png) · [Sol detail](sol.png) · [Terra detail](terra.png). A separate server with workers disabled passed the overview and both detail routes in Playwright Chromium. The overview uses just these two archived session records and shows the driver, model and unknown cost. The detail captures show their individual live previews.

### Milestones

Decision indices are zero-based. The opening is checked from position and the entered area from the live cell. Equipment is checked in the raw possessions list. Combat HP is the immediate post-action observation.

| Observation | Sol 6.2 | Terra 6.1 |
| --- | --- | --- |
| Session | `NG_models_sol_01` | `NG_models_terra_01` |
| Through the secret passage | 22, 80 HP | 22, 80 HP |
| First successful rat attack | 39, 78 HP, Renault's Akaviri Katana equipped | 49, 66 HP, Steel Shortsword equipped |
| Key acquired from the dead shaman | 49 | 59 |
| Entered Imperial Substructure | 55 | 64 |
| Entered Natural Caverns | 108 | 100 |
| Entered Imperial Subterrane | 153, 24.5 HP | 145, 80 HP |
| Entered The Sanctum on original start | Did not reach | 183 |
| Entered Sewers on original start | Did not reach | 228 |
| Reached City Isle on original start | Did not reach | 247, 100 HP |

Those are exploration and game-state measurements. [The Sonnet trial](../AI-29/README.md#v4-live-checks) is a historical reference. The three fresh Sonnet manifests match the goal and prompt hashes, build, shim, senses, walkthrough, snapshot and limits. None of those attempts reached the Sanctum. One recovery ended at the operator's request. The small sample, differences in provider behavior and variable combat do not establish a model ranking.

### Fresh attempts

| Measurement | [Sol](NG_models_sol_01.json) | [Terra](NG_models_terra_01.json) |
| --- | ---: | ---: |
| Decisions | 248 | 249 |
| Wall time | 27m 48s | 25m 15s |
| Median response time | 4.444 s | 3.783 s |
| Requests including rejected attempts | 249 | 249 |
| Requests with an image | 31 | 2 |
| Verified local effects / breadcrumb offers | 4 / 7 | 9 / 9 |
| Stop | Stalled | Reported done |
| Continuous verdict | Unverified | Unverified |

Sol's seven offers also included one ignored, one inconclusive and one unresolved at termination. The Natural Caverns transition came four decisions after the evidence window for the related offer. Raw effects are descriptive. No score was written. Terra's trace passes the audit for reviewing an existing snapshot. It is ineligible as the foundation of a new success trail. Sol's trace fails the independent call check explained above. Sol's total reported tokens are a lower bound.

Terra reached [Baurus's conversation](terra-baurus.png) on decision 204. The previous observation still showed the Emperor alive. On the first pre-action observation showing him dead there was a hostile nearby. The conversation opened during that action. The timed rule withheld the early hint, with no later safe opportunity to send it. Replaying the old rule against the same observations would have offered it on decision 184. No evidence of a successful timed offer comes from this encounter.

Terra passed the local sewer gate with one activation on decision 243 and crossed into [City Isle](../AI-34/city-isle.png) on decision 247. [An arrival notification](../AI-34/README.md) interrupted the streak after nine valid samples. Terra reported completion while the menu was open. [A separate checkpoint check](NG_models_terra_notice_01.json) passed in 11 decisions. It did not encounter the same notification. The model selected Continue when given the interrupted observation again with the new context in isolation.

### Sol recovery

Sol descended from the upper ledge, chose The Warrior and then [stalled at a wall](sol-stalled.png) in Imperial Subterrane at 100 HP. The harness automatically resumed from `NG_models_sol_01_t02130` with the recent failure evidence and 152 decisions remaining. On the branch, Sol used the path survey and manual turns and movement through the corridor. It reached Baurus on decision 38, entered [The Sanctum](sol-sanctum.png) on decision 41 and continued with the escort.

[Dialogue with Baurus](sol-baurus.png) opened on branch decision 58. The Emperor was alive before 57 and dead before 58. A hostile was 203 units away on 58. As in Terra's case the timing rule had no safe turn to offer the hint before the conversation opened.

**Sol passed with one automatic recovery.** [Branch `20261215_143633_6896`](20261215_143633_6896.json) loaded 0.706 units from the verified save position. Sol opened the door with Baurus's key and activated the grate to the Sewers on decision 80. On decision 93 the walker activated local gate `00066686` once at physical turn 945 and crossed it at 949. It reached the final gate on decision 95. The last activation on decision 98 changed to City Isle at physical turn 1053. All ten outdoor samples showed 100 HP. [The last frame shows the player outdoors.](sol-exit.png)

The branch used 99 decisions, 3 requests with images and 644.8 seconds. It had no rejected replies and verified all three local breadcrumb effects. Combined with the first attempt, Sol used 347 of 400 decisions in 38m 32s. The checkpoint branch does not vote. Sol and Terra both reached the outdoor world. Neither recorded a verified continuous pass. Terra's separate checkpoint test was launched manually after the observation fix and is excluded from the matched comparison.

### Verification

Run from the QA repository with the local journals available. [The checker](check_models.py) reads the original artifacts and repeats the exit judge, opening, passage and timing checks where applicable. It leaves the sessions and snapshot unchanged.

```powershell
.\.venv\Scripts\python.exe docs\issues\AI-33\check_models.py E:\ViblivionQA\ai_sessions NG_models_sol_01 20261215_143633_6896 NG_models_terra_01 NG_models_terra_notice_01
```

The four journals agree on the executable, shim, goal, rules, action schema, walkthrough and breadcrumb snapshot. The driver received no compass field and issued no marker actions. All four runs removed their sandboxes. At cleanup there were no game processes, active AI sessions, running runs or batches. The full suite passed 877 tests with one Starlette deprecation warning. Ruff passed. The Chat Completions integration used a local HTTP test server and a simulated game. No hosted third-party endpoint was exercised.
