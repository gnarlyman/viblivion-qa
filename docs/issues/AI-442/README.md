# AI-442: Seven visits to somebody who would have talked for 90 gold

**Status: FIXED on 2026-12-24, seen live.**

## Seen

`shara_after_048`, decisions 158 to 195. Olav tells of Raynil Dralas from a disposition of 70 on. The free rounds ended at 63, and one bribe
of 45 gold gave 4 more. The advice was "Paying reaches only 67. Raise disposition another way first." There was no other way. She opened and
left the conversation five times, with 2,783 gold in her pocket.

She always tries to win such a person over, and always needed three decisions for it.

## Fix

- The advice gives the number of payments and the whole price: "about 2 payments, 90 gold of your 2783". The bonus of each bribe is a fixed
  share of what is missing to 100, as measured with Chanel (11, 9 and 7).
- When `ask` hears a refusal that a better disposition would change, the conversation stays open and the harness plays the free rounds.
- If that is not enough for something she asked about, it pays, as long as the whole price is at most 5 percent of her gold.
- Then it asks the topic again and says goodbye.

Live: `shara_after_049`, decisions 2 to 26. One decision of hers. Four free rounds brought Olav from 32 to 67, two bribes of 45 gold to
70, and he gave her the key to Raynil's room.

`dialogue_gates.bribes`, `dialogue_gates.annotate`, `talk._held_back`, `onward._win_over`, `onward._persuade`. Tests:
`tests/test_play_dialogue_gates.py`, `tests/test_play_talk.py`, `tests/test_play_onward.py`.
