# AI-80 · Topic selection lost the previous reply

_Formerly H-273._

**Harness / QA Runner. Fixed locally.** On build 135, `L5_terra_10` received a quest update and [Maglir's answer](journal.png) on turn 534. The driver consulted its guide, selected the same journal topic on turn 548, consulted attributes and selected it a third time on turn 563. All three recorded the same two spoken lines. The surrounding quest notifications differed. The driver left at turn 576.

[Conversation memory](../../../src/vibqa/play/progress.py) matches the selected label within one speaker's menu, independently of the option number. A click alone cannot mark an answer. A driver can see how many times a visible topic received a reply among the last eight answers, and the last line for the latest topic. The repeat flag compares the full returned speech. It does not suppress a choice. A change of speaker or exit clears the record. Neither a quest update nor a model note supplies speech.

Offline replay returned counts 1, 2 and 3 at turns 534, 548 and 563, retaining the evidence across turn 561. The flag appeared only on the second and third selections. Turn 576 cleared it. [Controls](../../../tests/test_play_progress.py) cover duplicate labels, reordering, missed clicks, different first lines ending in the same phrase and leaving dialogue. Fewer repeated questions in live play remains unverified.
