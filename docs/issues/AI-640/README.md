# AI-640: New pictures stayed black on the live page until it was loaded again

**Harness / WebUI** · fixed, checked on a live session · reported by the user on 2026-12-26

In the list of turns some of the newest pictures of `rt_life_15` were black. After a reload they were there.

**Cause:** in `rt-play` the game does not stop, so a turn names its picture before it has been converted. For 211 of the first 258 turns the picture was finished only after the turn had been announced, up to a second later. The page asked once, got "not found", and did not ask again.

**Fix:**
- The server waits up to three seconds for a picture that a turn has already named (`web/ai.py`).
- A picture is written in one go, so nobody gets half of one (`play/viewer.py`).
- The page asks again, up to five times, if a picture does not come (`ai_shared.askAgain`).

**Checked:** old and new server side by side on the live session for two and a half minutes. Of 23 new pictures two failed at first on the old one, and none on the new one.

Tests: `tests/test_ai_web.py`, `tests/test_ai_viewer.py`.
