# AI-363 · How c84 got below the upper walk

**AI Play / combat and travel.** In `sig_c84`, a forward power attack started the outward movement. The character killed the Caitiff and slid down the outside while healing without movement input. She came to rest at full health. The fatal fall began on the following trip toward Sigillum Sanguis. The new travel check blocks that line. Getting down to the lower walk remains **unverified**.

This is a read-only reconstruction from group 24, `consistent_24` (`ca65b6f37246`), cell `0001D0C8`. The session's `turns.jsonl` distinguishes log turn, physical input sequence and screenshot number. In particular, **9452 is a log turn**. Its physical sequence is 9304. The duel trace uses physical sequences. Radius below means distance from the shaft axis in the horizontal plane.

## Where control was lost

| Log turn | Physical sequence | Input and observed motion | Frame |
|---|---|---|---|
| 9385–86 | 9239–40 | Model turn 170 against Caitiff `FF002093`. Starting at [7,671,5281], radius 671, heading 64°, opponent at 132. `duel_power` held forward from frame 0 to 23 of 24. End [47,691,5290], radius 693. | [Before the blow](c84_t9175.png) |
| 9387–9402 | 9241–56 | No movement keys in 16 `swing_follow` steps. Radius reached 726, briefly returned to 718, then increased to 775 at [148,761,5256]. The Caitiff also moved outward. The trace cannot separate animation, collision and slope. | [First backstep](c84_t9193.png) |
| 9403–06 | 9257–60 | Four short back inputs failed to reverse the slide. Radius 775 → 779. The next power attack at 9409 had **no** forward input. | [Fight at the wall](c84_t9193.png) |
| 9417–45 | 9271–99 | The last blow left the character at [147,770,5240], radius 784. No directional input during the subsequent heal. Height fell through 5113 and 5026, then settled at [142,742,4935]. HP rose from 136.1 to 176. | [Kill](c84_t9207.png) · [Healing below the lip](c84_t9212.png) |
| 9447–52 | 9300–04 | Waiting an hour left her in place. The first step of model turn 172 rotated to 228° without walking. Survey option 0 was door `0001DAA4` at [−914,−188,5347]. | [Looking across the shaft](c84_t9237.png) |
| 9453–60 | 9305–12 | Running forward raised z briefly to 4962. Radius crossed 620 between turns 9456 and 9457. By the end of this travel action she was at [−133,497,4598], radius 514 and still falling. A second travel attempt at model turn 174 came after the drop began. Turn 9477 ended at z 334 with 0 HP. | [Over the opening](c84_t9245.png) |

## Why the guards let it happen

The frozen trial enabled both guards. `duel._rim_keys` only runs at z 4150–4400. The last duel was a full storey higher. **Extending the height band alone would still miss this blow.** At sequence 9240 the 160-unit forward probe projects to radius 756.6, below the 820 cutoff. Replaying the observation also gives no ledge veto and only back/right shaft vetoes. By sequence 9256 the trace labels forward unsafe, but no forward key had been sent since 9240. A guard that only removes the next key cannot arrest an existing slide.

The new `skills.travel` check tests the segment toward the next aim. The segment to the door above comes within 463 units of the axis, inside the 620 exclusion radius. This explains why refusing the route helps even though the current footing and the destination are both outside the opening. It gives no route back up.

## Could the character survive a drop to node 104?

**There is real ground at the proposed landing.** Earlier in the same run, log turns 9053–59 traversed the lower walk from [32,660,4322] to [328,634,4272] at full HP. [Turn 9056](c84_t8850.png) puts her at [180,651,4273], within 8 units of node 104. Nothing in the trace proves an open vertical path from above.

| Target from the ledge | Horizontal distance | Heading | Drop | Minimum radius along the segment |
|---|---:|---:|---:|---:|
| Node 104 [178,644,4274] | 104 | 160° | 661 | 668 |
| Node 75 [323,654,4276] | 201 | 116° | 659 | 730 |

Node 104 has only 48 units of radial margin over the shaft veto. Running through the target could use up that margin in a single recorded walk step. Node 75 offers more margin but requires nearly twice the lateral travel. Neither is connected to the ledge by a mapped edge.

**The estimated fall damage is survivable if she actually lands.** From turns 9454–60, vertical displacement changes by 17.31 units every 11 world frames at 60 Hz, about 515 units/s². From rest, 661 units would take about 1.60 s. In the checked engine source (`049b183`), `bhkCharacterController::UpdateDamage` counts time above a downward speed threshold. `Actor.cpp` around line 10663 applies the time and Acrobatics factors. With the 600 units/s default threshold, the master's `fJumpFallTimeMult` of 80 and the default zero-skill factor of 1.25, that simple trajectory gives about 44 damage. This is an estimate from source and observed motion. The controller's actual contact, initial vertical velocity and damage clock for an alternate descent are unknown.

Keep the refusal for the direct line. A future controlled test could try a short approach toward the previously walked point, release movement before overshooting and check the actual landing, health and ability to walk away. Until then, do not treat the lower nodes as reachable from the ledge or add an automatic drop. No game was launched for this analysis.
