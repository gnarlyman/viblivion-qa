# AI-231 · Remember the same reply after a disposition gain

_Formerly H-425._

**Harness / QA Runner, build 135.** In `L5_terra_131` Terra tried Gather Clues with Orok at decision 48, completed a free persuasion round (36 → 50), then got the same answer at 56. After consulting the guide and [reopening Persuasion](offer.png), it said disposition had improved again. It chose Done at 59 and asked at 60. [The answer was identical](refusal.png). The score had stayed at 50. The short dialogue history cleared on opening the wheel and the longer history required two identical replies after the gain before showing a repeat.

Keep the first identical answer after a verified improvement, with the previous and new scores. Match by contact, exact topic, text and closure. Show this in the topic list and on a subsequent offer at the matching score. Clear it on changed replies, quest notices or another verified change. This records what happened without interpreting the words as a refusal or inferring a quest threshold.

The previous implementation failed the repeat and projected balance controls. Tests cover free rounds, bribes, a different speaker, a changed answer, a changed score and missing inventory. Replaying the recorded branch now shows the 36 → 50 repeat on the offer at decision 59 and on Gather Clues at 60. At 72 it shows the separate 41 → 51 repeat for Orgnolf. His next gain clears it at 81. Complete live inventories held 23 gold and the enabled bribe cost 17. The model now sees that payment would leave 6. It makes all choices. No evidence of a game defect.
