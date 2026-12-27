# AI-779: Drowned at arm's length from the surface

**Type:** AI Play / Swimming. **Status:** fixed in code and tests, and on the recorded drowning. Found on 2026-12-26 in `batch1_knight_015`.

**Seen:** Urzara looked for plants near the wreck Emma May and got stuck under water, about 40 units below the point where her head would have been in the air. With 10.6 seconds of air left she stood still and waited for a plan. When the air was gone, the rescue made for a door 720 units away. She cast a slow breathing spell twice, and it cost her about 150 health. `surface` came with her last health and brought her up at once, too late.

**Cause, three faults:**

- Waiting for a plan or an answer did not look at her air.
- "Stand by" was offered under water. Coming up for air was on no list.
- The rescue tried every door in reach before the surface, however near that was.

**Fix, for every character:**

- Any wait ends as soon as her air runs short (`breath.due`, `RtPilot._live_on`).
- Under water, `rt-play` offers "Swim up to the air" and never "stand by" (`RtPilot._idle`). Not for those who can breathe there, nor where a ceiling was in the way twice.
- The rescue goes to the door or to the surface, whichever is nearer (`breath.rescue`). After it has met a ceiling, the door comes first.

**Checked:** with the recorded steps of `batch1_knight_015` and the real map, the rescue goes up from 9.7 seconds of air on, less than a second below the surface.

**Tests:** `tests/test_play_breath.py`, `tests/test_rt_play_life.py`.
