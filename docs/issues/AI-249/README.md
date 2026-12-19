# AI-249 · Make the prison window order actionable for weaker drivers

_Formerly H-444._

**Harness / QA Runner & Scripts / Walkthrough guidance.** In the first DeepSeek Flash New Game run (`20261216_190839_ba87`, `deepseek-flash`, effort `low`), the driver heard the guards order the prisoner over by the window and spent turns looking for a targetable "window". It stopped at turn 24 with a blocked `retreat` from the gate that moved only about 80 units. It then surveyed for a window, wandered away from the gate, and hit the 80-call limit without starting the Emperor's dialogue.

## Cause

- The guide described a successful retreat but did not tell the driver that the window is only scenery with no targetable reference, or that a clear retreat travels roughly 320 units. A retreat that stopped short had no concrete recovery instruction.
- The speech-triggered passage was shown only on the turn the guard introduced the line. By the next turn the driver had to compare the retreat result with guidance it could no longer see. Arrival guidance had the same one-shot lifetime.
- The opening paragraph did not say to go to the gate rather than wait at the spawn point. This driver waited at the spawn until the guards arrived, then approached late and arrived at a point where retreat was immediately obstructed.

## Change

`src/vibqa/play/walkthroughs/tutorial.json` now says:

- go straight to the cell gate, not the spawn point;
- the window is scenery on the wall opposite the gate, not a targetable object; do not survey or inspect for one;
- a clear retreat is roughly 320 units and ends at the far wall;
- a retreat that stops after roughly 80 units hit furniture or a corner: sidestep left or right and retreat from the Gate again.

`Walkthrough.recent_request` now keeps automatically offered arrival and speech passages visible for the same bounded reminder window as a requested page. It does not extend on reminders, and still clears on a cell change or other invalidation. Locked hints keep their previous one-shot behavior.

## Verification

- `tests/test_play_walkthrough.py` checks all three guard order lines from the stuck run still retrieve page 3 uniquely, and that its text carries the scenery, clearance and short-retreat guidance.
- The reminder test now verifies a speech passage stays visible for six turns and expires on the seventh; existing arrival/lock behavior and lock rearm tests pass.
- Offline targeted tests: walkthrough, jobs, new-game and breadcrumbs — 119 passed. Full suite and Ruff were run after the change.
- No new paid model run was used to verify the wording. The recorded stuck run is the failing control; the same session's three guard lines are used as the speech-matching regression inputs.
