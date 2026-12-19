# AI-248 · Allow timed and unlimited AI sessions

_Formerly H-443._

**Harness / QA Runner & Scripts / WebUI.** The launch form required all three caps. A run intended to last 90 minutes could end at 80 decisions or 15 minutes of simulated play.

[Elapsed time](wall.png) and [Unlimited](unlimited.png) are selectable alongside active play, turns and the original combined default. The CLI receives an explicit [limit mode](../../AI_PLAY_MODELS.md#run-limits). The manifest records disabled caps as null. Automatic recovery deducts only enabled budgets, and its audit rejects a change of budget type or an invalid usage count. Wall time bounds driver calls and a late reply cannot issue another game action. Active time is checked at a turn boundary. Safe campaign saves can record an active-time cutoff.

**Evidence.** The initial offline checks failed on the old CLI, WebUI, session loop and recovery audit. A separate New Game control exposed the independent 86,400-second sandbox cutoff. Fresh starts with no active cap or a cap of a day or more keep the gate active with a positive timeout beyond the simulated frame clock. The user’s game configuration is unchanged.

The fake game confirmed an unlimited goal completion and manual stop, termination at exactly 500 simulated milliseconds, and no game input from a late driver. The API and browser tests verified emitted choices, hidden fields and unchanged defaults. Chromium and `tools/ui_check.py` on a temporary no-worker server showed all five valid form states with no browser errors. The complete suite passed 2,430 tests and Ruff passed. AI play was paused. No live game or paid model run was used to verify this change.
