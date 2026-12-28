# In a fight with three she stands at the way out and does not use it

**AI Play** · `batch1_good_066`, The Flesh Spire, turns 88 to 109, build 398, 2026-12-28. She died in turn 109.

**Seen**
- Turn 88: with a Valkynaz, a Xivilai and a Storm Atronach around her she ran to door `00051E6E`. It ended as `arrived`, with the door under the crosshair, at 276 health.
- The automatic follow-through did not use the door. It asks anew when no more run past the enemies is possible, also when there is nothing left to run. That this was the reason here is likely, not proven.
- Turn 89: the choice "Pull & isolate via Door to The Flesh Spire (98u)" was a walk to the same door. A blow ended it.
- Turn 90: she fought on beside the door, and had 143 health left.

**Fix**
- `onward`: at the door, with it under the crosshair, she uses it.
- `situation_v1/options.py`: the two choices that leave by a door use it when she stands before it. An open or locked one is walked to, as before.

In the recorded careers a walk to the door already under the crosshair was chosen 22 times with an enemy near. 20 of them ended as `arrived`, so each cost a decision, and this one much more.
