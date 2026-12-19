# AI-34 — A model could finish while a notification interrupted arrival

_Formerly H-223._

**Harness / QA Runner and Scripts. Fixed locally on build 135 (`5a9f1a0`).** The first Terra comparison exposed a gap in how the harness returned control after [AI-19](../AI-19/README.md). The original result stays **unverified**.

## What happened

In [NG_models_terra_01](../AI-33/NG_models_terra_01.json) decision 247, the model activated the exit at physical turn 2540. The game changed from interior `000272F2` to exterior `00005E3D` at 100 HP. The activation and eight passive waits produced nine valid outdoor samples. The next wait opened Repairing the Orrery. That interrupted the streak before the tenth sample. The model saw the new cell and notification with `last: null` and returned `done` on decision 248.

[Last valid outdoor frame](city-isle.png) · [Notification on the next frame](notice.png)

The original terminal record carries no game input. It ends the judge's continuous physical evidence, so the final reason says there was no verified activation. Replaying the prefix before the notification gives nine samples. Replaying through the notification gives a pending arrival and zero consecutive samples. Neither result qualifies. The [journal checker](../AI-33/check_models.py) reports those prefixes separately from the full verdict.

## Fix and controls

For any goal using the existing transition check, the [session](../../../src/vibqa/play/session.py) now keeps the previous action and adds `last.resume_play` only when a notification interrupted arrival. It gives no target, menu index or private judge threshold. If the model still returns `done`, the [validator](../../../src/vibqa/play/protocol.py) requests a correction at that same frozen observation. The driver must choose how to proceed. The judge still requires a delivered model click followed by ten fresh valid gameplay samples for New Game. No game commands are injected.

- The [session test](../../../tests/test_play_new_game.py) stopped early before the change. It now rejects the claim, accepts the menu choice on retry, and allows `done` again when the interruption is gone.
- The [evidence audit](../../../tests/test_play_breadcrumb_audit.py) reproduced the same repair across Claude, Codex and Chat Completions. The three controls failed before the fix. Old observations without the field retain their original interpretation.
- The [physical transition controls](../../../tests/test_play_exit_transition.py) reject a missing or unlinked click, an unrelated menu and nine samples. The full suite passed 877 tests. Ruff passed.
- [One isolated model replay](replay.json) used the recorded Terra decision 248 prompt. The original rules, schema and user prompt matched before changing only `last`. Terra selected option 0, Continue, on the first request. This checked one decision without sending the action to a game.
- [NG_models_terra_notice_01](../AI-33/NG_models_terra_notice_01.json) loaded the verified checkpoint `NG_models_terra_01_t02415` in the Sewers. Terra crossed the local gate on decision 6, activated the exterior door on decision 10, and [passed with ten samples](checkpoint-exit.png). The run took 11 decisions and 79.1 seconds. The outdoor notice did **not** appear in that window. A live dismissal after the change remains unverified.

The original trial and the checkpoint check used the same low reasoning effort, driver, build, shim, prompt, guide and timed v4 snapshot. The checkpoint check allowed 38 decisions, 600 wall seconds and no retries from another save. It counts separately from a fresh start and contributes no breadcrumb votes.
