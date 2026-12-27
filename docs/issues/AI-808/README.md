**Type:** AI Play Issue (`AI-*`), harness code. Not a game issue and not caused by build 393.
**Status:** open, cause confirmed in code and offline. Found on 2026-12-27 in the career `batch1_neutral` (Veyra), session `batch1_neutral_041`, build 393 (`qa-live-rc1`), quest Order of the Virtuous Blood.

## Seen

Phintias (`0001D158`, First Edition) tells about "Seridur" from a disposition of 60. He was at 57, his free rounds were used up, and a bribe of 117 gold would have brought 65.

| Turn | Action | Result |
| --- | --- | --- |
| 1 | `ask` | "I'm not really at liberty to discuss my customers with stangers." `held_back`: Seridur, needs 60 |
| 2, 3 | Persuasion, Done | "a Charm next: Captivate, 57 now, 60 for Seridur" |
| 4 | `ask` | `charm: Captivate`, **`asked: []`**, `told_before`: Gray Fox, Rumors, **Seridur**. "Nothing new." She says goodbye. |
| 15 to 18 | the same again | the same result: `asked: []` |
| 49 | `charm` (planner) | `unavailable` |

The question that the Charm was cast for was never put again. The plan kept sending her back: she entered First Edition five times between turns 5 and 49 (about 140 s of game time), then left the quest. Other plan steps (gather, brew) played a part in those trips too.

## Cause

1. `liking.cast` forgets the score on purpose, "the next look at it tells".
2. `talk.opened` then reads a missing score as 0: `(now["score"] or 0) >= needs` is false. The topic stays in "already heard", so `topics` leaves it out.
3. `talk._held_back` looks only at topics that were just asked. None was, so nothing is held back, Persuasion is not opened, and the talk ends.
4. The Charm gets one try in two hours, so it is spent.

Topics whose refusal ends the talk are not affected: `put_off` finds them without a score. That is the only case that `test_a_charm_is_cast_between_two_talks` ([AI-791](../AI-791/README.md)) covers.

## Checked offline

With the fixtures of `tests/test_play_liking.py`, a refusal without the Goodbye flag, and the topic already heard:

- score unknown after the Charm: `asked []`, `told_before ['Gather Clues', ...]`, "Nothing new", as in the session
- control, score known (70) and the topic marked as put off: `asked ['Gather Clues']`

Not measured: what Phintias thought of her after Captivate. Whether the answer would have come is therefore open.

## Suggested fix

After a cast, ask the topic she was charmed for once more, whatever the score says, or look at the score in Persuasion first. Add a test for a refusal that does not end the talk.

**Code:** `src/vibqa/play/liking.py` (`cast`), `src/vibqa/play/talk.py` (`opened`, `_held_back`, `ask`).
**Related:** [AI-432](../AI-432/README.md), [AI-791](../AI-791/README.md).
