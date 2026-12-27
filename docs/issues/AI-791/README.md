# AI-791: Thrown out nine times by a man who wanted to be liked first

**Type:** AI Play / Talking. **Status:** fixed by [#74](https://github.com/gnarlyman/viblivion-qa/pull/74), being played. Found on 2026-12-27 in the career `batch1_knight` (Urzara, frozen batch code), quest Canvas the Castle.

**Seen:** the last of five witnesses, Orgnolf (`0002BA8E`), was missing for hours. She asked him in nine talks (`009` 281, `015` 90, `016` 508, `017` 50, `018` 5, 79, 160, `019` 14, and `016` 529 / `018` 189 as loops). Four of her sessions stalled in the castle.

**Cause:**
- His account ("Gather Clues") takes a disposition of 60. Below that his refusal carries the Goodbye flag: the game ends the talk.
- `ask` told her "they would tell more if they liked you better" only when the talk was still open at the end. So she never heard why, and never got to Persuasion.
- When she had just been refused, `ask` left the topic out and went to "Accuse" instead, which ends in a question of his. That was the loop of AI-778.
- Gold was offered up to 5 percent of her purse only. She had 1,137.

**In the game data:** 178 topics open at a disposition. With 5 people the refusal ends the talk: Orgnolf, Garrus Darelliun, Kurdan gro-Dragol, Chuna, Bhisha.

**Rule now, for every character:**
1. A topic whose refusal would end the talk is not asked before they like her enough. She stays in the talk and wins them over first.
2. Free rounds of persuasion come first, as long as they help.
3. Then a Charm, if she has a spell, a power or a scroll for it: goodbye, cast, speak again. One try per person in two hours.
4. Gold closes the rest: up to half of her purse for an answer that an open quest needs, 5 percent for any other.
5. Whoever has no Charm buys the strongest one that their Illusion allows, when they talk to a mage who teaches it and it costs no more than a fifth of their gold. "Alluring Gaze" and "Beguiling Touch" take no skill.
6. If all of that is used up, `ask` says what is missing and who sells a Charm.

**Code:** `src/vibqa/play/liking.py` (new), `talk.py`, `onward.py`, `dialogue_gates.py`, `market.py`, `care.py`, `magic.py`, `rt_play/pilot.py`.

**Tests:** `tests/test_play_liking.py`, `tests/test_play_dialogue_gates.py`.

**Played:** `canvas_1` from `batch1_knight_018_t05228`: 33, 47, 51, then over 60 in three free rounds, and Orgnolf's account after about a minute. `canvas_2` from `batch1_knight_019_t00515` went to another quest and says nothing about this. What came next in the castle: [AI-793](../AI-793/README.md), [AI-794](../AI-794/README.md).
