# AI-360 · Single-out decisions on recorded Kvatch fights

**AI Play / combat tactics.** The strongest opportunity in these traces is to turn back on
first alert. Waiting for the second enemy to reach melee range loses much of the available
time. These are recommendations on recorded observations. Only a live comparison can
establish whether a return path works or improves survival.

## Checks against the recorded fights

| Session and lead | First decision | Evidence as the fight unfolded |
| --- | --- | --- |
| `sig_c36` · `FF0020C1` | PULL at seq 4107 | Idle `20C2` was 1,322 from the player and only 568 from the lead. The walk back to the landing was 2,109 units. Entry `0001D127`, return `0001D11A`. [Corridor](../AI-352/c36_pull_corridor.png) |
| `sig_c38` · `FF0020A9` | SOLO at 4993 | At the first recorded kite, 5005, `20B8` was visible in the roster and the advice became PULL. Walk 3,416 to the most recent visit to the landing. Entry `0001D126`, return `0001D118`. First pursuit by `20B8` at 5013. [Door](../AI-352/c38_pull_door.png) |
| `sig_c47` · `FF00209B` | PULL at 9026 and 9028 | A same-cell portal put the player on the upper ring. Return `000C6C2F` is at the landing, walk 0. `209C` alerted at 9122 and first met the pursuit test at 9128. [Portal](c47_portal.png) · [Later fight](c47_ring.png) |

The two clocks in `c47` matter. **Turn 9142 is seq 9025**. The player activated
`000C529F` and rose 1,268 units in cell `0001D0C8`. At **turn 9145, seq 9028**,
the player was still on that landing. At **seq 9145, turn 9262**, the advice was
still PULL, but walking the recorded trail back to the portal would trigger
`crosses_shaft`. The nearest candidate was a possible narrow passage 201 units back.
The portal was again within 100 units at seq 9193. A blocked route in this replay
means the conservative shaft check rejected a segment. It does not prove the passage
is impassable.

The first two enemies on the ring were about 1,570 units apart, outside the 1,200
group radius. At arrival both shared pathgrid component 75 with the player. The idle
Caitiff was 1,383 away. A separate watch radius of 1,500 around the player catches this
risk without grouping every enemy on the spiral.

### Frozen group 13 crossing check

The group 13 snapshot (`8471f06d`) ran with engagement and same-cell entry enabled
and chased crossing disabled. A replay on the `c47` seq 9034 observation with only
`skills.go_to` stubbed to return `arrived` reproduced `escape_aborted / second_alert`
for both the observed target `00085FCC` and the reciprocal `000C6C2F`. No second
foe was alert. The frozen `engagement.safe_to_cross` required a match from
`_fallback`, which excluded same-cell doors. Selecting an entry in `_kite_route`
therefore did not establish that the player could use it. A live return and a
follower on the correct floor both remain to be checked.

## Door control · sig_c49

At seq 8987 the Caitiff was the only nearby threat. The replay suggested SOLO.
The recorded controller was already retreating and had a useful head start.
The Clannfear appeared during the Caitiff's cast at 8998, alerted at 8999 and
met the pursuit test at 9013. Advice then switched to PULL toward `0001D4F0`.
Preserve an existing retreat in this situation. Replacing it with SOLO at the
first snapshot could lose that head start.

At [the return door](c49_return.png) at seq 9023, both foes were still over
1,300 away, the player had 176 HP and the frozen planner verified the return
to `00085FA4`. The second alert vetoed the crossing. At 9024 the new snapshot
still recommends PULL because the lead was beyond the 500-unit crossing threshold.
Waiting until 500 is an untested choice. A controlled comparison could try an
earlier crossing when the return is clear and both enemies are approaching.

At seq 9061 both enemies were within 152. The [target label](c49_clannfear.png)
identifies the creature as the Dremora Caitiff's Clannfear. Its base was
`000C8BCD`, with 180 HP. The frozen wait policy recognized a summoned Scamp
only and also required both enemies to be out of sight. The alternative summoner
pull was disabled and required an attack already recorded from the caster.
That evidence first appeared at 9028. The player died with 21 of 23 attackers
confirmed dead. This group 13 control is outside the historical totals.

The sequence 9020–9050 physical samples narrow the opportunity to two
observations with the return door targeted. At 9023 and 9024 the Caitiff
was 1,315 and 1,305 away with sight. Its Clannfear was 1,350 and 1,335 away
without sight. Even the later 45-second Clannfear clock cannot start a
covered wait here because the caster can see the player. No door activation
was attempted. After 9024 the Clannfear closed to 951 at 9029, 462 at 9037
and 105 at 9048. At 9050 it was 195 away and the caster was 594 away.
The player moved toward combat over this interval. These observations
cannot predict how quickly the summon would reach a stationary player.

## Exterior control · sig_c51

**Hold position and focus on the Scamp.** In this group 13 fight the Clannfear
Runt was approaching from the direction of the gate. Reversing course would have
put the player between two nearby enemies. The Scamp had 42.6 HP at seq 297.
Taking the next safe opening was the better candidate, with no guarantee of
finishing it before the Runt arrived. [View at seq 297](c51_approach.png)

| Seq | Scamp 2036 gap | Runt 2039 gap | Observation |
| ---: | ---: | ---: | --- |
| 185 | 1,001 | 2,054 | Runt alert, closing, in sight. The gate was 7,429 away. |
| 280 | 115 | 1,525 | Swing already in progress. |
| 297 | 208 | 1,193 | The proposed DRAW endpoints would change the gaps to 588 / 812 and then 669 / 734 with foes held fixed. |
| 315 | 240 | 733 | A fresh retreat search returned no path. The old path was still queued. |
| 329 | 328 | 454 | After DRAW at 320–328, the queued endpoint was only 146 from the Runt. |
| 339 | 294 | 287 | First shared contact, 219 world frames after seq 297. |

The old clearance test could nominate a spot more than 1,500 from the Runt even
as the retreat brought it closer. The new exterior check rejects a segment that
takes the player over 50 units closer to a visible pursuer within 2,500. The
paired unit test reverses the trail direction and verifies that retreat remains
available away from the pursuer. Recheck stored routes before executing them.
The Runt later died and the Scamp survived. This separate control is outside
the historical totals below.

### When the queued route turned unsafe

The group 13 trace lacks player XY. The physical `before` samples in
`sig_c51/turns.jsonl` still contain both positions. I joined those samples to
the duel trace by sequence, reconstructed the walked trail from each preceding
physical `after` sample and replayed the group 13 retreat planner at 297.
It returned two points, starting at [−4422.21, 4291.99, 45.90]. The recorded
route length stayed at two and the cell draw count stayed at one through 329.
The reconstructed lead distances matched all 33 recorded rounded distances.

The comparison in [AI-363 Part N](../AI-363/README.md) uses horizontal
distance to the first point. The two frame columns count from 297.

| Seq | Recorded action | Sum of frames_run | World frames | Player to point | Runt to point | Reject by distance |
|---:|---|---:|---:|---:|---:|---|
| 297 | swing_follow | 0 | 0 | 390.2 | 809.5 | No |
| 320 | [draw](c51_t0321.png) | 92 | 124 | 308.0 | 370.7 | No |
| 324 | draw | 108 | 144 | 293.1 | 294.0 | No |
| 325 | [draw](c51_t0326.png) | 112 | 149 | 289.3 | 272.6 | Yes |
| 328 | draw | 124 | 164 | 278.2 | 221.3 | Yes |

**325 is the first rejection.** At 320 only 92 controller frames had elapsed,
below the 120-frame age limit. Walking the route then refreshed its timestamp.
The distance test alone would have permitted the first five draw decisions.
Later movement and survival under the changed rule remain unverified.

A separate synthetic check starts the player at Y −390, ten units from
the first point, with the next point at −800 and the second enemy at −900.
The controller must remove the arrived point before checking the next one.
In c51 the player was still 289 units from the first point at 325.

## Coverage and timing

The replay covers `c06` and `c13` through `c48`, including sessions affected by
[H-511](../H-511/README.md) and [AI-359](../AI-359/README.md) for controller
diagnostics only. Of 526 duel records, 11 had no tick to score. The last decisions
of the two interrupted traces `c44` and `c45` lacked matching steps and are marked
`missing_final_seq`. The replay never fills these gaps with later observations.

| Snapshot | Count | SOLO | PROBE | PULL | CROSS | FIGHT | HOLD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Start | 515 | 327 | 1 | 88 | 0 | 64 | 35 |
| First other actor pursuing or engaged | 202 | 62 | 0 | 88 | 0 | 10 | 42 |
| First observed kite | 114 | 42 | 0 | 47 | 1 | 2 | 22 |
| First observed wait at the door | 34 | 12 | 0 | 17 | 1 | 1 | 3 |

For the 21 fatal multi-foe duels in the [AI-352](../AI-352/README.md) comparison
(`c06`, `c13–c39`, `c42`), the first additional actor showing pursuit was the
eventual close opponent in only **9 of 21**. An actor moving on a different floor
can satisfy the movement test. Match by reference before interpreting warning time.

- At the start of those 21 duels, 11 recommendations were PULL.
- At the eventual close opponent's first pursuit, 15 were PULL and 6 HOLD.
  The destinations were 13 doors and 2 possible narrows. The exterior guard
  rejected nominally clear ground in `c37` and `c39` at the same seq 3871.
  The same opponent was approaching in both recordings, 1,650 units away.
- In 15 cases the signal preceded the opponent's first tick within 300. The median
  difference across all 21 was 30 decision ticks. Ticks vary in duration. This
  measures warning time, not whether there was enough time to walk to the door.

## Group 14 · First alert in the Blood Feast

In `consistent_14` (`ee7fde4c474b`, build 323), all three players entered at
`[0, -1479, -160]`, surveyed the Blood Feast and took travel option 7. Each
reached `[28, -1147, -236]`, about 342 units from the landing. Only in
`c53` was a Scamp already alert at that stop. In the other two runs, travel
timed out there with both Scamps idle. They continued farther before the
first alert. Each player selected the Scamp that had noticed them.

| First alert | Distance from landing | Alert Scamp and gap | Outcome |
| --- | ---: | --- | --- |
| [c52 turn 39](c52_first_alert.png) | 582 | 209B at 1,219 | Two aborted crossings at `1D0E3`. Retried at 80 HP and died. |
| [c53 turn 43](c53_first_alert.png) | 342 | 209C at 1,514 | Pulled 209C and then 209B outside separately. Killed both. |
| [c54 turn 45](c54_first_alert.png) | 1,127 | 209B at 603 | Died inside after 442 kite decisions. |

For each historical session in `c06`, `c13–c39` and `c42`, take the first
accepted attack after entering the Blood Feast from `21072`. In 26 sessions
the first target was a Scamp of base `02D802`. Measured at attack start,
11/12 actions within 350 units of the landing ended in a kill, and 8/12
ended outside. Farther in, 8/14 ended in a kill and 4/14 ended outside.
All 12 closer starts came from `c25` onward, so changes in the controller
could explain the difference. In `c33`, `c36` and `c38` the attack began at
the same spot as in `c53`. A short pause at the first exposed position
before advancing again is a candidate for a controlled test.

**Campaign outcome.** All three group 14 players died. After clearing the
entrance, `c53` died against two Caitiffs in Rending Halls. None reached the
stone or triggered the strong-summon wait. The first 2,414 combat records
were identical across the three runs after removing sequence numbers.
Treat the opening as a repeated trajectory when assessing consistency.

## Group 22 · Surviving the Caitiff's summon in sig_c77

Build 323, trial `9114340a7609`. The from-save audit confirmed 25 of 25
required attackers dead and a minimum of 53.951 player HP across the run.
The fight with Caitiff `FF002095` shows why a close pair involving a
summon needs separate treatment when assessing attempts to isolate enemies.

[The target label identifies the Caitiff's Scamp](c77_t4520.png).
Both attackers [followed down the ramp](c77_t4572.png). The trace records
140 draw decisions on one route in four stretches. The longest interval
between route uses was 108 controller frames, below the 120-frame limit.
The route shortened from three points to two and stayed active until the
second threat disappeared. There was no stale replan or rejected leg.

Scamp `FF0020A0` (base `000C8924`) appeared at sequence 4510, world frame
59988. Both enemies were strictly within 400 units on 198 of the 609 duel
ticks. At 4716, frame 61143, the Scamp was marked dead at 80 HP, 166 units
away. The Caitiff was still 172 away with 61.4 HP. This timing is consistent
with summon expiry. Neither foe had been left behind.

| Interval | HP lost | HP restored | Net loss |
|---|---:|---:|---:|
| Scamp active, 4510–4715 | 33.7 | 14 | 19.7 |
| Entire duel, 4332–4950 | 62.0 | 42 | 20.0 |

The player survived the summon and killed the caster. A comparison of
permanent pairs should count this case separately. The run alone cannot
establish a benefit from the new route checks.

## Reproduce

Run from the QA repository with the local game data and archived sessions available.

```powershell
$folders = @(6; 13..48) | ForEach-Object {
    $sid = 'sig_c{0:D2}' -f $_
    $dir = "E:\ViblivionQA\ai_sessions\$sid"
    if (Test-Path "$dir\duel_trace.jsonl") { $dir }
    else { "var\agent-chat\gate-volume\ai_sessions\$sid" }
}
.\.venv\Scripts\python.exe -m tools.kvatch_singleout --out scratchpad\singleout.json --watch sig_c47:9028 --watch sig_c47:9122 --watch sig_c47:9145 --watch sig_c47:9193 $folders
.\.venv\Scripts\python.exe -m tools.kvatch_singleout --out scratchpad\singleout_c51.json --watch sig_c51:280 --watch sig_c51:297 --watch sig_c51:300 --watch sig_c51:329 E:\ViblivionQA\ai_sessions\sig_c51
.\.venv\Scripts\python.exe -m tools.kvatch_singleout --out scratchpad\singleout_c49.json --watch sig_c49:9024 E:\ViblivionQA\ai_sessions\sig_c49
```

The [replay tool](../../../tools/kvatch_singleout.py) joins trace decisions to the
`before` observation by sequence. It restores deferred menu steps to sequence order
and ignores model wrappers. Each duel has a `start` when observed, a `partner` for
the earliest secondary pursuit, and `pursuits` keyed by each other actor's reference.
The lead stays fixed at the first opponent across switches.

[Awareness](../../../src/vibqa/play/singleout.py) checks motion against the
player's prior position over up to four samples. A hostile actor closing by at least
12 units or in attack or follow counts as pursuing. An attacker within its estimated
reach counts as engaged. A brief omission stays uncertain. Idle Daedra influence
positioning and do not add anyone to the required-kill ledger.

Walks stop at a discontinuity or 5,000 units and end within 100 of the most recent
landing visit. The teleport itself costs no walking distance. A degree-two grid
node is only a hint of a narrow passage. A candidate door still needs the executor
to check safety, locks, the actual target and followers at crossing time.
