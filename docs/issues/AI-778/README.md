# AI-778: The same question, answered again and again

**Type:** AI Play / Conversation. **Status:** fixed and seen in a run (`talk_lab_1`). Merged with [#73](https://github.com/gnarlyman/viblivion-qa/pull/73). Found on 2026-12-26 in the first batch of characters that play without help.

**Seen:** 15 of the 16 stalls of the batch ended in a conversation. Chanel asks "Are you accusing me of taking the painting?", the character says no, asks her about everything again, and is asked the same question. After some rounds the session ends as stalled, and the career starts again from an earlier save. It happened to all three characters:

| Who asked | Topic | Sessions |
|---|---|---|
| Chanel, Orgnolf Hairy-Legs | Accuse | `batch1_good_003`, `006`, `007`, `013`, `batch1_knight_006`, `009`, `batch1_neutral_018` to `021` |
| Kud-Ei | Recommendation | `batch1_good_011`, `012` |
| Volanaro | J'skar | `batch1_knight_012`, `013` |
| Llevana Nedaren | Fines | `batch1_neutral_013` |

In 313 recorded sessions, 284 talks ended in a question. 71 of them raised a question again that had been answered less than a quarter of a game hour before, with nothing new in the journal.

**Cause:** a topic that ends in a question is never counted as heard, because the character may decide otherwise later. So `ask` raised it again at once, even in the same talk. [AI-770](../AI-770/README.md) put such a topic last. That is not enough once it is the only one left.

**Fix, for every character and driver:**

- A question that has been answered is not raised again for a game hour, or for a quarter of one when the plan names it (`talk.topics`). It comes back at once when a quest has moved on, or when the character now carries what they want to see.
- `rt-play` offers "Ask about everything new here" and the plan's own `ask` only while there is something left to ask (`pilot._moves`). Each topic can still be chosen by hand.
- With nothing left to ask, the talk ends with "Goodbye", as before.

**Checked:** `talk_lab_1`, build 385, 7 minutes from the save where Veyra had stalled in front of Chanel after 218 seconds (`batch1_neutral_018_t07807`). In three separate talks Chanel asked her question once, was told no, and Veyra asked the rest and said goodbye. No stall, and the quest moved on by a step.

**Tests:** `tests/test_play_talk.py`, `tests/test_rt_play_life.py`.

**Open:** the batch plays on frozen code and does not have this fix, nor that of AI-770.
