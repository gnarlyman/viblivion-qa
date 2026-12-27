# AI-770: Stalled in front of someone who waits for an answer

**Type:** AI Play / Conversation. **Status:** fixed and seen in a run (`talk_lab_1`). PR [#70](https://github.com/gnarlyman/viblivion-qa/pull/70). Found on 2026-12-26 in `batch1_good_003`.

**Seen:** Elara looked into the stolen painting in Castle Chorrol. Chanel was asked four times whether she took it, and each time Elara answered "No, I'm not accusing you." Then she stood at that question, pressed Tab and asked again in turn, until the session ended as stalled.

**Causes:**
- What ends in a choice is to be asked last. But what the plan names came before that, and the plan named "Accuse". So it was asked first each time, and the other topics never had their turn.
- At a question without "Goodbye", neither Tab nor `ask` does anything. In the recorded `rt-play` runs that was so 48 times out of 48. Both were offered all the same.

**Fix, for every character:**
- What ended in a choice comes last, also when the plan names it (`talk.topics`).
- While somebody waits for an answer, only the answers are offered (`moves.question`).

**Not enough by itself:** a question that is the only topic left was still raised again, see [AI-778](../AI-778/README.md).

**Tests:** `tests/test_play_talk.py`, `tests/test_rt_play_life.py`.
