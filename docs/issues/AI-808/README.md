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

## Seen again: it holds up a quest and makes a loop

Urzara, `batch1_knight_042`, build 393, quest Bravil Recommendation. Varon Vamori (`0002F082`) tells about "Ardaline" from a disposition of 65.

| Turns | Charm | The question after it |
| --- | --- | --- |
| 65 to 68 | cast between two talks | `asked: []`, `told_before`: Ardaline. Greeting "Hello, friend! What can I do for you?" |
| 97, 98 | `charm` chosen by the planner, then `ask` | `asked: []`, same greeting |
| 153 to 156 | at 58 of 65, cast between two talks | `asked: []` |
| 187, 188 | `charm` chosen by the planner, then `ask` | `asked: []`, same greeting |

Four Charms, and the question was not put once after any of them. So the `charm` action of the planner has the same fault as the cast between two talks.

From turn 65 to turn 213 (15 minutes of real time, with other work in between) she went back and forth between Varon, the Mages Guild and Silverhome on the Water. The plans say "Report Varon's confession", though he had confessed nothing: the answer "done" does not tell the planner that the question was left out.

Five more `charm` actions (69, 112, 128, 165, 209) came back as `unavailable` with no reason. The planner took that for a lost reference ("instead of relying on the unavailable reference") and searched for him again. Saying why (tried lately, or too far away) would have spared some of those trips.
