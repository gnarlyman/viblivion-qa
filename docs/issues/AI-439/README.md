# AI-439: "Not now" to an accusation, and the topic was never offered again

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`onward_try_037`, decisions 102 to 128. `ask` came to "Accuse", which ends in a yes or no. She said no, because she wanted to win Chanel over
first. After that `ask` left "Accuse" out as already asked. When she came back from the persuasion, the harness said goodbye for her.

## Fix

- A topic that ended in a choice of hers is not noted as asked. It comes last, because it ends the asking.
- No automatic goodbye right after a persuasion she chose herself.

`curiosity.Memory.choices`, `talk.topics`, `onward._goodbye`. Tests: `tests/test_play_talk.py`, `tests/test_play_onward.py`.
