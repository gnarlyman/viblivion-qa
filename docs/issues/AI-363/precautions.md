# AI-363 · Carry capacity and the upper portal

AI Play, Kvatch gate, build 323. These are two independent, default-off experiments after the group 20 freeze. The observations below come from replaying existing sessions. Neither intervention has a measured win rate yet.

## Keep room for a Strength drain

I checked physical steps in `sig_c50` through `sig_c69` using `turns.jsonl` after each step. I counted overload only when HP was positive and a measured weight exceeded the measured capacity. Model summaries overlap those steps and are excluded.

| Run | Live samples below 275 capacity | Live samples over capacity | What the player carried |
|---|---:|---:|---|
| c61 | 547 | 450 | 184.75 of 175, then 171.75 of 175 after dropping 13 arrows |
| c66 | 368 | 0 | 181.65 of 250 |
| c69 | 488 | 488 | 184.75 of 175 |
| Remaining 17 runs | 0 | 0 | No live sample below 275 |

Twelve of the 15 deaths showed reduced capacity only at zero HP, with the carry weight missing. This leaves two demonstrated overloads. c61's overloaded samples span world frames 29966–32688, including inventory interactions. c69's span 98621–101618. The observations demonstrate the weight constraint. Their spacing and the menu pauses prevent a direct estimate of time spent trying to move.

[Before confirming the drop in c61](c61_t3272.png) · [After confirming it](c61_t3273.png) · [c69 in combat](c69_t10100_overencumbered.png)

`VIBQA_DUEL_ARROW_RESERVE=1` adds `arrow_reserve` to the model observation. It suggests dropping the unequipped Dremora Field Arrow stack through the Weapons menu when its weight would restore a full 100 units of spare capacity. It requires a complete inventory, known weapons, no bow, no live hostiles in the sample, no danger and no pending pursuit. The driver decides whether to drop anything. The warning appears once per unchanged count. AI-343 retains priority for an existing overload.

| Session | First eligible observation after model turn | Field arrows | Projected weight after drop |
|---|---:|---:|---:|
| c61 | 23 | 13 | 171.75 |
| c62 | 29 | 13 | 171.75 |
| c67 | 33 | 7 | 171.75 |
| c68 | 31 | 9 | 171.75 |
| c69 | 28 | 15 | 171.75 |

Replay used the local weapon catalog, recent physical steps and door pursuit history. In a live trial, check the next inventory sample for the actual drop, the other ammo stacks and the remaining capacity. A prompt alone cannot establish that the driver complied.

## Stop near the upper portal

The same-cell door `000C529F` leads to `000C6C2F` in the Blood Feast (`0001D0C8`). A rule requiring two alerted enemies on arrival misses all six occupied landings below. The same-floor actor in c68 was Scamp `FF00208E` (base `0002D802`). The other was `FF00208F` on the ramp above it.

| Session | Arrival model turn | Replayed advice |
|---|---:|---|
| c58 | 122 | Draw alerted 2095 from the portal |
| c62 | 150 | Draw alerted 2093 from the portal |
| c66 | 138 | Watch idle 208C |
| c67 | 126 | Watch idle 2092 |
| c68 | 144 | Watch idle 208E |
| c69 | 134 | Watch idle 2098 |

[c68 landing](c68_t6832.png) · [c68 after travelling 840 units](c68_t6859.png)

`VIBQA_DUEL_RING_ENTRY=1` with `VIBQA_DUEL_ENGAGEMENT=1` adds `ring_entry` at the landing frame. For an idle Scamp on the player's level with a second actor above, it suggests one stationary 500 ms wait. A survey consumes no world frames, so the advice survives that survey. Advancing the clock clears it. A guard already alert on the player's level gets an immediate draw recommendation. Neither case forces a fight or a crossing.

For ten seconds after arrival, watched travel also stops on a new same-floor hostile within 1500 even without sight. In c67 that catches 2092 at log 7834, world frame 75415, 44 frames before the recorded stop. In c68 the Scamp first alerted with sight at the usual travel stop. Only a change before travel could have helped there. The existing crossing veto still applies. A live test should record where the first alert occurs after the wait, how many enemies actually pursue and whether combat stays clear of the shaft.

Controls and fixtures are in [test_gate_precautions.py](../../../tests/test_gate_precautions.py).

## Trial checks

The group 20 replay with [kvatch_audit.py](../../../tools/kvatch_audit.py) passed all eight from-save checks for c73, including one autonomous attempt, gate closure and 22 of 22 required attackers confirmed dead. The lowest sampled HP was 34.575. The harness still labels the run `unverified` because the starting save was assisted. All 679 recorded prompts across c70–c73 matched the frozen goal. c72 timed out and contributes no scored verdict.

For group 21 (`afec200ab6de`), all 126 files matched the frozen hashes. The trial includes both flags above alongside the duel changes. The launch arguments, manifests and first driver prompt of each of c74–c76 matched the trial roster and goal. This verifies setup only. Check the inventory and encounter observations separately to determine which changes actually fired.

## Group 21 live observations

All three drivers received the arrow warning once. c74 chose travel at model turn 35 with eight field arrows. c75 and c76 chose `wait_hour` at turn 34 with seven and eight respectively. None issued a drop action. The three stack counts stayed at 8, 7 and 8 from turn 35 through each run's final recorded model action.

All 343 recorded prompts matched the trial goal. All 16,535 sampled combat ticks had capacity 275. This group cannot measure the benefit of an arrow drop during a drain.

| Session | Combat samples | Peak weight | Required attackers confirmed dead | Outcome |
|---|---:|---:|---:|---|
| c74 | 6,980 | 179.75 | 22/22 | Gate closed, minimum HP 64.323 |
| c75 | 6,855 | 207.75 | 18/20 | Died with 2093 and 20C2 alive |
| c76 | 2,700 | 179.75 | 7/9 | Died with 2092 and 2094 alive |

c74 passed the from-save audit. The harness still labels the assisted start unverified.

An offline check against c61 turns 36–40 reproduced all five recorded inventory actions by matching menu labels and quantities. The observed weight fell from 184.75 to 171.75, preserving the other three arrow stacks. Changing the item name, equipped flag, uniqueness, stack count, weight or quantity prompt caused the check to abstain. This tests the recorded menu path only. No automatic inventory action has been enabled.

Both players who reached the ring followed the entry advice. Their starting conditions differed.

- **c74** waited 500 ms at turn 113. [After 31 world frames](c74_t7307.png) no enemy had alerted. The first travel timed out. The [next travel stopped](c74_t7357.png) at turn 115, 581 world frames after arrival and 1,224 units from the portal. Scamp `2094` was 717 away with LOS 0. By turn 116 both `2094` and `2095` were alert. The first attack ended `held_door` 172 units from the landing. Turn 117 killed `2094`. The short wait alone failed to draw anyone to the portal.
- **c75** had Scamp `2092` already alert with LOS 1 at distance 1,151 on [arrival](c75_t7821.png). The driver attacked immediately at turn 125 and held the door at full HP. An evade and a second attack followed. The Scamp died at turn 127 with the player 103 units from the landing at 143.7 HP.

The alert distances and positions come from the physical observations. The screenshots show the player's view. The two encounters do not isolate an effect on survival.
