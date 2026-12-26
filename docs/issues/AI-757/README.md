# AI-757: A new character in rt-play got the wrong planner

**Type:** AI Play / Career. **Status:** fixed in code and tests. Found on 2026-12-26 before the first new characters for `rt-play` were started.

**Seen:** `vibqa play career --decision-mode rt-play --driver codex-cli --model ...` gave the model to the new game only. From the second part on, `rt-play` would have planned with its default, the Claude CLI.

**Fix:** In `rt-play`, the driver, model and effort that were asked for are those of the planner.

**Also new:** the character `own_choice`. The AI picks the name, race, sex, birthsign and class itself, and gets no advice on how to play.

**Tests:** `tests/test_play_career.py`.
