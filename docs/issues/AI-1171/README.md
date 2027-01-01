# A gate that opens by itself is called "no switch known", and a path leads through the bars of a wide gate

**Class:** AI play (harness), path and gate knowledge. Seen in `batch1_neutral_216` (Veyra), Tournament of Ten Bloods (Boethia's quest), 2027-01-01 02:32-02:43 MST.

## What happened
After the first fight the next opponent waits behind War Gate `0009C45F`, which opens for whoever walks up to it. The search said of that opponent: "shut off by the War Gate, and no switch for it is known". Veyra ran to the last gate of the ring (`0009AC38`) instead, and attacked an opponent behind its bars again and again. That cost about 4.5 minutes after fight 1 and began again after fight 2.

## Causes
1. The trigger box of such a gate is known by its middle. Here that is 180 units above the floor, more than `levers` allows between a spot and the floor, so the box had "no place to stand". The same held for 45 of the 203 known trigger spots of the game (11 of them have a box that reaches down to the floor).
2. The War Gates are 1,190 units wide, but the path grid closes only the four points in the middle. Links beside those ran straight through the bars, so the opponent behind the last gate looked reachable.

## Fix
1. `levers._Floor.tread`: one stands on the floor that the box reaches down to.
2. `Gate.span` (from the gate's own mesh) and `_Floor._past`: links that run through the leaf are closed together with the gate. Of 320 marked gates this changes eight War Gates and one sewer gate.
3. The text at a gate says how it opens: by walking up to it, or from the far side of which other gate.

With the real map, from every spot tried in the ring the way to the next opponents leads through the right gate.

## Open
Each zone works only once the fight before it is won (`DABoethia.warriorVAR`). The harness does not know that. The order of the ring leads to the right fight all the same.
