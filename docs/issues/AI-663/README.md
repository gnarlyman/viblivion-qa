# AI-663: Never asked again after somebody's answer had changed

**AI Play / Quests** · fixed, seen in `rt_shara_43` · found on 2026-12-26 in `rt_shara_41` and `rt_shara_42`

Countess Umbranox sends soldiers to Bruma once the Oblivion Gate before Anvil is closed. Shara had asked her before that and been refused. She closed the gate, went back three times, and each time heard "nothing new", because "Aid for Bruma" counted as told.

The harness knew that an answer can change only when it hangs on a quest stage. This one hangs on a variable of a script.

**Fix:** the game data says which topics have an answer that can move a quest: 851 topics of 322 people, 492 of them not known before, with all eight rulers. When such a quest is open and something has moved on since she last spoke to that person, `ask` asks again.

**Seen in the game:** `rt_shara_43` asked her again at once, and Anvil sent its soldiers.

Tests: `tests/test_play_talk.py`, `tests/test_play_dialogue_gates.py`.
