# AI-287: travel walked off a cliff and lost 131 of 144 HP

**AI Play Issue / navigation.** Open.

## Problem

Haiku v17bj (`20261219_023806_d6b0`) used `travel` from Skingrad toward the Derelict Mine on the Gold Road hills. Its skill turns were 2500-2666 and its model turn was 2667.

- Turns 2645-2650: the height dropped about 440 units in a speeding-up fall (per-step drop -36, -53, -71, -88, -105). No damage.
- The walk went on. Turns 2653-2666: it fell again, about 1,600 units in total, with the per-step drop growing from -16 to -223.
- It landed at 12.5 of 144 HP. The travel ended with `hp_drop`. No hostiles were near.

Earlier (turn 2417), Haiku had turned down a survey route option because it "drops 558 units off a cliff", so route data can flag such drops. The walker does not check a step for a drop, and it does not stop after a first fall.

Haiku then rested to full health. It died later to three Sharp Tooth goblins with no potions (turns 2850-2967), which was a separate fight it lost.

## Next steps

- The walker should stop and report `fell` after a speeding-up drop, instead of walking on.
- Check whether these segments followed pathgrid edges or a straight line toward a waypoint across the terrain.
- Mark the cliff on the route so the next travel avoids it.
