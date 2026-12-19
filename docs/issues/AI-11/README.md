# AI-11 A valid load may still land in a stalled scene

_Formerly H-200._

**Harness / QA Runner, checkpoint timing fixed locally. Build 135, game revision 5a9f1a0.** The cause of the scene behavior is unverified. No Retail comparison has been made.

`NG_guide_02_t00074` is a complete quicksave made just after the audience. Without reloading, the party left through the passage. `NG_guide_03` loaded the same cell and position, validated its ancestry and restored the expected objective. The party remained around the player over 102.9 seconds of game time. The player stayed at (777, -20, -111) and the wall still appeared closed. Stopped after 16 decisions ($0.218389). This is a poor recovery point even though it passed the file and position checks.

![Reloaded scene at frame 30](waiting.png)

Delay a conversation checkpoint until the player has moved 500 units from the conversation or reached another milestone. Record any deferral. Keep failed attempts and the previous save. `NG_guide_04` used the earlier `NG_guide_01_t00021` node, made it through the scene and wrote `NG_guide_04_t00130` beyond the passage. Test actual continuation separately from creation. Never count a retry as continuous progress.

Automated controls exercise stationary loops with alternating actions, progressing speech, area changes, aggregate budgets, failed cleanup, manual stops and refusal of untrusted starts. See `tests/test_play_progress.py`, `tests/test_play_recovery.py` and `tests/test_play_clean_nodes.py`.

**Continuation check.** In `NG_reference_02` the save waited while the player remained at the conversation. It completed after movement at `NG_reference_02_t00458`. The independent Sonnet continuation [NG_reference_03](../AI-16/README.md) loaded it, opened the next door and reached a new checkpoint. This verifies the timing change for this sample. It leaves the reason for the original scene stall open.
