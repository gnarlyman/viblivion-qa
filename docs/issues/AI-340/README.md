# AI-340: every run read "failed", so the result said nothing

- **Domain:** AI Play Issue (`AI-*`), run reporting (`play/outcome.py`, `session.py`, `cli.py`, `web/ai.py`, `views/ai.js`).
- **Reported by:** the user. Almost every session showed **failed** because the goal (`kvatch_gear`) is rarely met, even when the agent levelled skills, killed foes, earned gold, found places or got cured.

## Fix (harness)

- New `play/outcome.py` `run_outcome(...)` builds the run outcome from game data only (shim observations in `turns.jsonl` plus the stop reason). It never uses what the agent reported.
  - **Label:** `goal_met` (verdict passed), `died`, `error`, `stalled` (stalled / give_up / loop_guard), `progressed` or `no_progress`.
  - **What it did:**
    - quests completed and updated (HUD and quest pop-up);
    - skill increases and level-ups;
    - places found and areas visited;
    - foes the player killed (hostile actors it attacked or aimed at, within 1500 units, that went from alive to dead, so guards' kills don't count);
    - gold change and items gained (from the possessions diff);
    - afflictions caught and cured.
  - **Headline:** for example "Died in Cadlew Chapel · +6 skills · 5 foes killed · 8 places found".
- `result.json["outcome"]` is written when a session ends, and live status shows it as well.
- `vibqa play outcome [sid ...] [--recent N] [--write]` prints the outcome for past sessions and can backfill it. The 20 most recent sessions were backfilled.
- AI Sessions page: a finished card's badge shows the outcome, with the headline under it. The Recent table has **Outcome** and **What it did** columns, and the goal verdict moved to its own column. The detail view shows Outcome and Goal on separate lines.
- Tests: `tests/test_play_outcome.py`. The UI was checked with `tools/ui_check.py` (route `ai`, no console errors).

## Limits

- Repairs and getting out of a dungeon are not counted yet.
