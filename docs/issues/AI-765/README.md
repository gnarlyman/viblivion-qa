# AI-765: The web page did not say that a session plays in rt-play, and could not start a new character in it

**Type:** AI Play / WebUI. **Status:** fixed, checked in a browser. Found on 2026-12-26: "why is it using the old method still, should be rt-play".

**Seen:** `start_03_001` played in `rt-play`, and its page looked like the page of any other mode. "Playing" was all it said. The labels "60 Hz Live" and "60 Hz" were kept for the old crash soak.

**Fix:**
- The watch page and the tiles say "Playing in rt-play". The list of sessions has an `rt-play` tag.
- **Start page:** "New Game" can be chosen in `rt-play`. The planner decides who the character is, so one has to be chosen.
- Picking "New Game" sets the starting point to "New game". It used to stay at "Checkpoint".
- `vibqa rt-play start --goal new_game` works too.

**Checked:** Playwright with Chromium, no browser errors. **Tests:** `tests/test_rt_play.py`, `tests/test_rt_play_life.py`.
