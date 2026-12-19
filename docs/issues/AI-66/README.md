# AI-66 · Dialogue service icons were missing from the driver's choices

_Formerly H-256._

**Harness / QA Runner. Fixed locally on build 135.**

At turn 84 of `L5_terra_01` the raw dialogue with Azzan included clickable Training and Persuasion tiles without text. The public menu offered the conversation topics and Goodbye only. Neither searching dialogue topics nor knowing the answer could choose the missing icon.

In clean sessions the [menu reader](../../../src/vibqa/play/v3.py) labels visible interactive service icons for training, persuasion, barter, repairs, recharge and buying spells. It recognizes the training menu, preserves the cost and skill text, and only exposes enabled action buttons. [Clicking](../../../src/vibqa/play/skills.py) a lesson does not retry an unchanged menu. [Controls](../../../tests/test_play_v3.py) exercise visible, hidden, transparent and disabled buttons, including the original legacy menu behavior.

In `L5_lessons_01` from `L5_terra_01_t00073`, fixed inputs reached Azzan, opened dialogue and selected Training. [The resulting offer](offer.png) shows a Blunt lesson for 350 gold, 202 gold available and zero of five lessons used. Replaying this raw menu shows only Exit as selectable. This validates opening the service and recognizing a disabled purchase. Neither a lesson nor a barter transaction occurred. This probe ended at the decision limit without campaign credit.

The [atlas](../../../src/vibqa/play/world.py) reads potential trainers, their skills and potion vendors from the master file's NPC service data. See the [NPC record layout](https://github.com/wrye-bash/wrye-bash/blob/dev/Mopy/bash/game/oblivion/records.py#L91-L124). [Service searches](../../../src/vibqa/play/vision.py) distinguish possible placements from observed nonhostile living contacts. A service flag alone cannot establish availability or stock. Tests include dead actors, missing live status, unavailable providers and an unknown skill.

In `L5_lessons_02` the search for a living Marksman trainer found Pinarus. In `L5_lessons_05`, from `L5_terra_01_t00817`, one click on the [50 gold lesson](quote.png) lowered gold from 202 to 152. At turn 60 the [skill notification](trained.png) appeared. The resulting save `L5_lessons_05_t00100` (`256b65404d`) confirms Marksman 5 to 6 and the Agility counter 3 to 4. Major gains remained at 5 out of 10. This was a fixed-input control on a separate copy of the save. It spent no campaign gold.
