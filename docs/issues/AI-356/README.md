# AI-356 — A combat trial can make a later trial refuse its opponent

**AI Play / experiment isolation.** Build 323, checkpoint `sig_p25_t01326`.
The shared fight memory keyed losses by driver and model. All external
lab runs used the same key, `external/external`.

In `duel_chase_cc2_on` the player lost health near the tower while the
Clannfear Runt on the upper platform remained at 75 HP. The shared entry
for `0003E9CC` eventually recorded 16 HP lost and 0% dealt. At turn 6 of
both `duel_chase_cc3_off` and `duel_chase_cc3_on`, the player had 176 HP,
yet the controller refused to attack `FF002057` based on that previous
loss. Both trials were invalid. Neither measured the chase change.

Lab runs now skip reading, overwriting and deleting cross-session fight
memory. They still track encounters within the current life. Ordinary
sessions retain the previous driver and model rules. The regression test
is `test_lab_does_not_read_overwrite_or_erase_shared_fight_memory` in
`tests/test_duel_chase.py`.

**Fixed in QA.** With the earlier warning still present, both
`duel_chase_cc4_off` and `duel_chase_cc4_on` entered combat for 205 steps
and ended at 160 HP. The [subsequent paired trial](../AI-355/README.md)
also entered the duel in both arms. The earlier `duel_chase_cc2_on` lab
entry was subsequently removed from the shared memory.
