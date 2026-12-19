# AI-84 · Useful local training options were easy to miss

_Formerly H-277._

**Harness / QA Runner. Fixed locally.** The build 135 pilot chose Intelligence, Agility and Endurance. It had a novice mortar and pestle, Alchemy 7 and a large shortfall in minor ranks. In `L5_terra_10` Terra consulted attributes seven times and the guide ten times. It never queried opportunities, skills or alchemy. The complete recipe catalog alone gave no indication of when a useful pair came within reach.

[Local options](../../../src/vibqa/play/opportunities.py) can surface one lead if the selected plan still needs minor ranks and the player has a quiet moment. The nearest eligible contact must be a loaded, living, non-hostile trainer for an unfinished minor skill, within 1,500 horizontal units. The driver still checks availability, price and remaining lessons. Suppress the lead on injury, pursuit, nearby hostility or a menu. No player input, credit or plan change occurs.

For Alchemy, the [catalog](../../../src/vibqa/play/magic.py) identifies mortar apparatus from APPA records and links FLOR bases to ingredients through PFIG. A [possible restorative](../../../src/vibqa/play/belongings.py) requires a mortar, two different ingredients in inventory or within 4,096 units, and a shared recovery effect at the last saved rank. Pairs with a known harmful overlap are omitted. The detailed query sorts carried ingredients first and shows the nearest observed plant for each ingredient, using three-dimensional distance. Current permission, remaining yield, success and any hidden effects still require in-game checks.

### Archived control

Replayed the lead calculation offline with the verified `L5_terra_10_t00677` plan and clean observations. At turn 677 the pair was too far away. By [turn 795, frame 718](field.png) it surfaced Restore Fatigue. The actual ingredient counts were zero. The closest Blackberry Bush (`0016984F`) was 1,153 units away. A Grape Vine (`0006E374`) was 2,034 away. Only Flax was a possible local Restore Magicka source and there was no local Restore Health pair. The screenshot shows the surroundings. The evidence for the plants comes from the recorded objects, not the image.

[Catalog tests](../../../tests/test_play_magic.py) cover similarly named plants with different yields, two copies of one ingredient, harmful overlap, a carried ingredient, missing apparatus and vertical separation. [Trainer tests](../../../tests/test_play_opportunities.py) cover identity, threat, injury, completed targets and capped skills. Autonomous uptake and actual harvesting remain unverified.

### One-decision experiments

Reopened `L5_terra_10_t00052` and the [Anvil guild observation](guild.png) before decision 23, physical record 111. The eligible Block contact was Huurwen (`0000BC8D`, living, non-hostile, distance 644). Six independent text-only Terra calls used the same updated driver rules, observation, recent actions, note, goal and major rank estimates. Only `local_training` varied. The final form includes saved rank 10, minor skill for Endurance, five ranks still needed for +4, and 183 gold from the complete inventory. A partial inventory omits the balance.

| Information supplied | Decisions returned | Extra input tokens per decision |
| --- | --- | ---: |
| No lead | Two surveys for Vilena | 0 |
| Skill and trainer | Two surveys for Azzan | 41 |
| Plus rank, attribute, gap and gold | Approach Huurwen once, survey for Azzan once | 74 |

The first four calls alternated the two conditions in the order control, lead, lead, control. The expanded lead was exploratory. Checked the recorded input against the final output of the helper. These six calls took 26.0 seconds of model time, with cost unavailable. They produced no gameplay, lessons or earned progress. The sample cannot establish reliability. Raw results are in `E:\ViblivionQA\scratch_probes\field_training` under `turn_23_10b421927c`, `turn_23_14a13fdeed` and `turn_23_8e7e4f1f5f`.

### Lesson budget

Terra searched for Armorer training in `L5_terra_14` while carrying 202 gold. A separate reminder of gold at a living trainer did not help compare lesson prices before travel. `consult opportunities` and nearby trainers now use the last saved rank and [fTrainingCostMult](https://cs.uesp.net/wiki/FTrainingCostMult) from the master for a one-lesson estimate. Gold requires a complete inventory. [Missing settings, bad ranks](../../../tests/test_play_advancement.py) and [incomplete balances](../../../tests/test_play_opportunities.py) have negative controls.

For this build the multiplier is 10. The estimates match earlier offers for [rank 5 and rank 35](../AI-66/README.md), and the [rank 6 lesson](../AI-77/lesson.png) for 60 gold. A quote can change, a trainer may be unavailable and the player may be out of lessons. The live menu decides. The first four branch-specific checks of the new calculator returned 50, 60, 110 and 350 for ranks 5, 6, 11 and 35.

In `L5_terra_19` decision 2 on build 135, the driver saw a possible Block trainer, saved rank 10, an estimate of 100 gold and a balance of 145. It approached Huurwen at the Anvil Fighters Guild and checked [the offer](offer.png). Turn 34 showed [a skill notice](trained.png) and gold fell to 45. Reopened `L5_terra_19_t00038` (`c9e5199d22c4`) and its parent `L5_terra_17_t00127`. Block went from 10 to 11 and Endurance gains from two to three, with five major gains before and after. This was an autonomous purchase. The same run still got a suggestion to train again after leaving dialogue. The following filter suppresses passive reminders when the estimated price exceeds a verified balance. The full list remains available on request.

### Supplying a need

The first `L5_terra_18` observation proposed more Restore Magicka work. In fact the character had three instant potions worth 175 total against 80 maximum magicka and two more gradual bottles. It subsequently made a third gradual potion. For passive suggestions the harness now skips a restorative when identified instant potions alone cover one full bar. This is a reminder threshold, not a spending or brewing rule. The driver can still seek a recipe. Offline replay suppressed that suggestion and retained the Restore Health opportunity at the start of `L5_terra_14`, where two instant bottles supplied 70 against 100 maximum health. [Controls](../../../tests/test_play_magic.py) exclude gradual and harmful mixtures from that threshold.
