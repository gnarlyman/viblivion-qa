# AI-352 — Reactive melee duel controller for the Kvatch gate goal

- **Domain:** AI Play Issue / combat controller.
- **Goal:** take the Kvatch Sigil Stone in one session from `kvatch_pregate_steel_clean_t00060` without dying, and kill every enemy that attacks.

## ~~Single-life Kvatch gate objective~~

**Completed from the prepared save on 2026-12-21.** In `sig_c06` the player
returned outside Kvatch at **176/176 HP**. All **25 attackers** had a recorded
death before the AI took the stone. The lowest observed health was 13.004 at
t9055. [The audit](sig_c06-proof.json) covers 9,731 consecutive observations
from 9,923 records on build 323 (`971ad24775ba5aec0ea50b803b9e0c61d0278d68`).

| Turn | Evidence |
| --- | --- |
| 9418–9666 | The [last attacker](c06_final_attacker.png), FF002073, engaged on the way back up. Its death brought the count to 25/25. |
| 9905 | The AI activated [the Sigil Stone](c06_stone.png), ref 00032D44. |
| 9912 | [Subjacent Sigil Stone added](c06_added.png). Inventory gained one 00041FD6. |
| 9922 | Quest 000224D8 advanced from 40 to 50 during the move to exterior cell 0000DB46. The judge recorded `gate_closed`, zero watch faults and `goal_met`. The final frame is still fading in. |

**Scope.** The session had one attempt, zero human turns, no in-run console
commands and no reloads. The harness kept its `unverified` verdict for
`assisted run`. Earlier mock sessions used console commands to provision
steel equipment, restore attributes and remove other items before saving.
This is one completion from that save with the isolated c06 variant.
The later planner and combat changes require separate live evaluation.

**Counting attackers.** Each reference needed evidence of an attack followed
by a raw `dead=1`. The ordinary 21-foe summary includes FF0020A8, which
had no qualifying attack, and omits five attackers. Those were FF00203A
while Ilend Vonius was fighting alongside the player and four summoned
Scamps (FF0020B4, FF0020BC, FF0020C2 and FF0020C6). All five had death flags.
The observations cannot assign every finishing blow or distinguish a summon
expiring from one struck down. FF002051 and FF0020D0 were hostile but never
attacked. FF002052 cast without sight, facing 125 degrees away from the player.

Recheck the raw session with
`tools/duel_audit.py --session sig_c06 --out var/duel_sig_c06.json` using
the repository's virtual environment. The first attack and death for each
reference are in [the saved record](sig_c06-proof.json).

## Repeatability from the prepared save

The first scored group is `sig_c13`, `sig_c14`, `sig_c15`, in that order.
Require three consecutive fresh wins using the same code, starting equipment,
combat memory, model and settings. Count every death, stall and early stop.
Keep diagnostic and development runs separate. The earlier c06 win used
different code and does not count toward the three.

Build 323 starts at `kvatch_pregate_steel_clean_t00060`. The controller uses
`VIBQA_DUEL_ENGAGEMENT=1` and `VIBQA_DUEL_RECOVER=1`, no checkpoints and
zero recoveries. Each process reads its own copy of the initial combat memory.
The frozen play code, knowledge, launcher and memory have manifest digest
`ade28f60e8111f8851decddf7f20e26a63d4e0c3f60d1001d068d1a8b76dfc61`.

Run `python -m tools.kvatch_audit <session directories>` in the repository
environment to rescore completed sessions. It checks observation continuity,
positive HP, a single autonomous attempt, attacker deaths before the stone,
inventory gain, quest stage 50 and the judge's gate event. The assisted origin
and the original verdict stay visible. Controls include the c06 win, the p55
death at 7/8 attackers, and the c09 stall at 15/15 with the gate still open.

### Results

The [first group](consistent_1.json) finished **0/3**. The failures all
involved multiple attackers. None of the three fell off the exterior ramp.

| Session | Confirmed dead / attackers | End |
| --- | --- | --- |
| c13 | 7/9 | HP reached zero at t4251 in the Rending Halls against [FF002092 and FF002093](c13_two_guards.png). The attack ended at t4298. |
| c14 | 7/10 | HP reached zero at t3975 in the Rending Halls against [FF002084 and FF002085](c14_two_guards.png). FF002056 was last seen alive outside. |
| c15 | 5/8 | HP reached zero at t3358 in the Blood Feast. [Two Scamps](c15_scamps.png) and a Dremora closed after the planned pull was canceled. |

The original c14 count was 7/9. The second audit found that Scamp FF002056
turned to within 4 degrees of the player and spent 9.9 MP as it released a
spell at sequence 1222. Line of sight was zero. The audit now counts an
aimed release even behind cover. The c13 Scamp FF002058 was facing 113
degrees away at release. Rescoring c06 with the stricter rule still gives
25/25. The second group was frozen before this change to the live controller.
All groups use the stricter final audit.

The second group is c16, c17, c18. It uses the same starting memory and
settings. It waits briefly as it approaches two quiet enemies, so one has a
chance to notice the player first. When only one guard wakes and the way
back is clear, the AI tries to lead it back along the approach. At c13
t3364 and t3372 and c14 t3070 and t3072 the first replayed step turned
back down the ramp. The AI also stops waiting in ambush when its opponent
or a ranged enemy can see it.

The [second group](consistent_2.json) finished **0/3**. c16 finished with
7/9 attackers confirmed dead, c17 with 11/12 and c18 with 27/29.

| Session | Checks in the second group |
| --- | --- |
| c16 | [Scamp FF002101](c16_scamp.png) left the knight at 4.464 HP. The player killed it and waited to full HP. Later in the Blood Feast, FF002118 alerted at t3299 and the upstairs guard at t3303. The AI canceled the pull. [Both attacked at the door](c16_door.png). HP reached zero at t3976. |
| c17 | FF002124 alerted at t3722 during a pause. The upstairs guard kept walking away. The AI led the Scamp outside and killed it. In the Rending Halls it backed down the ramp, then [fought the first guard](c17_first_guard.png) at t4480 with the second still idle 1,504 away. At t4733 the first was dead and the second 85 away. A later Scamp fight in the Corridors ended at zero HP at t6884. |
| c18 | The AI [retreated around the corner](c18_lure.png) with FF00207F still idle 1,744 away at t3448. It then returned to its original position. The second guard joined at t3670. |

The third group is c19, c20, c21. The approach now allows up to ten seconds
for an overhead patrol to move away. The retreat sets a new position to
defend. The AI checks for an aimed release even behind cover and stops sending
combat inputs at zero HP. This group also enables `VIBQA_DUEL_REPAIR=1`.
After five kills the AI can check worn equipment during a safe recovery.
It uses the existing hammers for a weapon below 75% or armor below 60%.
The effect on survival is unproven.

The [third group](consistent_3.json) finished **0/3**. All three deaths
occurred in the Blood Feast. At the [first maintenance check](c19_maintenance.png)
the sword was still at 83% with 20 hammers available.

| Session | Confirmed dead / attackers | End |
| --- | --- | --- |
| c19 | 6/9 | The overhead caster stayed upstairs. After canceling the pull the knight advanced from the entrance and died to [two Scamps](c19_scamps.png) at t3528. |
| c20 | 6/9 | Dremora FF00207E reached the lower floor by t2807. [It and both Scamps](c20_trio.png) were within 205 at t3387. HP reached zero at t3391. |
| c21 | 8/11 | The knight healed to full in the Rending Halls and returned through the upper door at t3464. [Two Dremora](c21_caitiff.png) attacked at the landing. FF002098 died, then the player died at t4197. |

At c19 sequences 3171, 3217 and 3263, the second Scamp was 211, 228
and 114 units away. The old retreat check rejected every path starting
within 300. The revised check allows walking away from both foes if no
part of the segment closes the gap to either one. All three recorded
positions still fail that check because a foe stands across the way back.

### Blood Feast entrance and upper floors

The following checks are unscored. In separate build 323 tests from
`sig_p68_t02476`, [one Flare](bait2_flare.png) from the passage at
(0, −1143, −234) alerted just the target. In `bait2_1160_left` and
`bait2_1160_right` the selected Scamp went from 80 to 77 HP. The other
Scamp and the Caitiff remained idle for the remaining six seconds.
Both shots from y −1460 missed. These are two shots from one saved layout.

The optional `VIBQA_DUEL_FLARE_PULL=1` approach tries once from the tested
passage when walking in from a quiet entrance. It needs two idle Scamps
and a clear shot with no bystander on their floor. `sig_bait3b` had only
9 MP there after healing, so the AI now allows a short pause for magicka.
Both bait3 diagnostics stopped with a Python exception after the Scamp
followed outside. The duel had overwritten a shared attacker record with a
string. The duel now uses its own dictionary and reads the live records.

In c18 the knight reached the [Citadel door](c18_door.png). Later, Scamp
FF0020CB at t9822 and Caitiff FF00207A at t9860 both disappeared within
75 of [the same door](c18_disappearance.png), 0001D4F0. Neither disappearance
proves death. Replaying t9863 now points the model to the Corridors of
Dark Salvation through that door. The search from an upper floor led to
a [fall down the shaft](c18_shaft.png) at t11931 that cost 99.8 HP.
Replaying the starts of t11892 and t11909 now returns the downward portal
000C6C2F without taking any steps. The walk from t9863 remains available.

The AI did reach 0001D4F0 and crossed at t12024. FF00207A was back in
the Blood Feast when the AI returned and its death was confirmed by t13018.
The two outstanding attackers were FF0020CB and outdoor caster FF002059.
At t13517 the AI walked toward a door on a disconnected floor and got
stranded [above the shaft](c18_above_shaft.png). It then aimed directly
across the shaft, fell, tried to heal and [died at t13617](c18_death.png).
The new route check also stops the t13517 approach before the first step.

### Fourth group and entrance diagnostics

The fourth scored group is c22, c23, c24. Its snapshot is
`b050ce81ff68dd6d363073cab8d05eed4ea869db14be423d62d7e14c2be914be`.
It enables the opening Flare, including magicka recovery, with the same
settings and seed memory as group three. The AI can now finish a critically
wounded foe with a quick strike or a ranged spell. The following diagnostics
began outside the tower at `sig_p68_t02360`. They stop after one kill.

| Diagnostic | Result |
| --- | --- |
| bait4a, bait4b | Flare alerted only FF00208E at t166 both times. Both attempts to attack were rejected. Ten doors and two idle enemies had filled all 12 nearby slots. The AI advanced and died to the group in both tests. |
| bait5a | With priority for live threats the attack was accepted. The upstairs guard noticed the knight at t171 on the way out. The crossing was canceled. The second Scamp joined at t188. The knight killed one Scamp and had 59 HP left. |
| bait5b | [Flare hit FF00208F](bait5b_flare.png) at t165. The AI returned through 0001D0E3 at t174, [fought one Scamp outside](bait5b_outside.png) and finished the action at t474 with 166 HP. The lowest sampled HP was 110.076. |

Priority affects only a goal with a finishing target. It keeps the same
range, observed life state, list size and validation. Replaying both bait4
decisions gives 12 entries, now including FF00208E, and a verified exit
through 0001D0E3. The fourth scored snapshot predates this change.

The [fourth group](consistent_4.json) finished with **0/3 successes**.
All three knights died. Counts below require observed deaths.

| Run | Dead / attackers | Last fight |
| --- | --- | --- |
| c22 | 5/7 | [Two foes outside at t2987](c22_two_outside.png). The first Scamp followed through the exit and an upstairs Dremora joined it. |
| c23 | 7/10 | [Three attackers in the hall at t3357](c23_trio.png). As in c22, the first tactical attack after Flare was rejected because the Scamp was missing from the nearby list. |
| c24 | 7/9 | [The first target moved at t2539](c24_moving.png). The shot missed. The knight [died at the door at t3174](c24_door.png) after all three enemies joined. |

In c22 FF00208E alerted at t2436 and disappeared near 0001D109 at t2482.
At t2487 only FF00208D looked active. FF00208E showed up outside at t2533.
After the fifth snapshot, the planner now refuses a crossing for eight
seconds after an alerted foe disappears near a door. Replaying t2487
blocks the crossing. Advancing the clock 481 frames permits it again.

In the next three diagnostics the knight ran all the way to the door
as soon as the spell left its hand. In bait6a the shot missed a moving
Scamp. A later ordinary pull brought one through and the knight won at
a minimum of 65.77 HP. In bait6b and bait6c the shot hit and only the
target alerted, but neither followed within eight seconds. On returning,
bait6b died to three attackers and bait6c reached its turn limit.

The fifth scored group is c25, c26, c27, snapshot
`f1a41cebd6959d1b255391d5291e0c2e1742117f0be7ef93bd42d85733499367`.
It includes the slot priority fix. With `VIBQA_DUEL_FLARE_RETURN=1`
the knight checks which Scamp has stopped, casts, and backs partway
along the passage. A second attempt requires a clean miss, no alert
and at least 35 MP remaining. An aborted pull can now use nearby cover
without advancing into the room while another guard is idle.

In c27 the first shot missed. The [second shot](c27_spell.png) alerted
FF002084 alone at t2522. At the [exit to the cleared plane](c27_exit.png)
the Scamp was 1,820 units behind. The knight crossed at t2530. The same
Scamp followed 389 frames later at t2554. No other enemy joined the
[fight outside](c27_outside.png). The [kill at t2722](c27_kill.png)
left 133 HP before recovery to 176. c25 repeated this sequence with
the same simulation frames, so these two pulls cover one encounter pattern.

The [fifth group](consistent_5.json) finished with **0/3 successes**.

* c25 first saw [FF0020BF alone](c25_contact.png) at t6731. It was 1,133
  away. The other Caitiff, FF0020BE, was 3,152 away and 512 below.
  By t7676 [both were alert](c25_two_alert.png). At t8435 they were
  194 and 211 away with 2 HP left on the knight. The knight [died at
  t8437](c25_death.png), 29/32. FF002085 was last seen alive downstairs.
* c26 missed twice and fought three in the Blood Feast. With [one Scamp
  left](c26_third.png) the knight had 9.784 HP. It died at t3210, 8/9.
* c27 died in Rending Halls, 10/12. FF00208C alerted 804 away at the
  [first stop](c27_contact.png), t2900. Automatic navigation resumed twice
  before the duel. A short withdrawal and then a chase led to [two Caitiffs
  and a summon](c27_caitiffs.png). A replay of t2901 with the planner on
  now interrupts navigation and identifies FF00208C for a pull. The
  control with the planner off still returns `reflex_continue_go_to`.

### Pulling a guard along the approach

Checkpoint diagnostics from `sig_p68_t02360` use one kill as the stopping
condition. They do not count toward the three complete runs. With the
first trail implementation (`2c38a3f3`), bait7a reached [the exit](bait7a_exit.png)
at t175, then the search for cover [led back into the room](bait7a_return.png)
at t200. In bait7b a new route replaced the wait at the door. Both died
against three attackers. Bait7c lost sight of the Scamp, waited, then
advanced. It killed one of three and reached a minimum of 31.685 HP.

The next checkpoint tests used the whole approach to the entrance,
crossed with one pursuer up to 2,500 away, and waited up to 15 seconds
outside. In bait8c the [opening shot](bait8c_cast.png) alerted FF00208E
alone. The knight [reached the door](bait8c_exit.png) with the Scamp
1,795 away, crossed at t179 and saw [the same Scamp outside](bait8c_follower.png)
373 frames later at t202. Its [death at t435](bait8c_finish.png) left
95.335 HP. The other two attempts died inside. In bait8a the upstairs
guard was 1,088 away at the shot and alerted during the withdrawal. In
bait8b the other Scamp wandered from 1,794 to 1,810 while the knight
was regaining magicka. That canceled a shot at a stationary Scamp
1,504 away. The knight advanced and woke both Scamps.

The sixth scored group is c28, c29, c30. Snapshot
`26939ffb3d875418919edeb42cdbbec2c3224308d97a91c332553ee07af4f97e`
uses `KITE=1`, `LURE=0` and `FLARE_RETURN=0` under `VIBQA_DUEL_`.
One routine leads the pursuer along the approach. The knight allows
the overhead patrol up to 15 seconds to move away, needs only the target
in spell range, checks for 45 stationary frames and retries a clean miss
once from the same spot. The far side must be free of nearby attackers
and idle Daedra on that floor. Only after seeing the first Scamp dead
on the plane can the knight pull the other member of the original pair
separately. Replaying c25 t2819 selects FF002085. Removing the confirmed
death of FF002084 makes that check fail. In c25 the second Scamp later
cast at the knight from about 1,000 units below at t4310.

#### Two consecutive pulls from the same room

Both [checkpoint runs](solo_pulls.json) used the sixth group's play code,
memory and flags. The knight started at `sig_p68_t02360` with instructions
to stop after both ground-floor Scamps died. Each followed through door
0001D0E3 onto cleared ground alone. No other hostile joined before its
recorded death. These four fights test one room in a single saved layout.

| Run | Scamp | Crossed | Appeared outside | Death | HP at kill |
| --- | --- | --- | --- | --- | --- |
| bait9a | 208E | [185](bait9a_exit1.png) | 207, [fight](bait9a_fight1.png) | [454](bait9a_kill1.png) | 97.8 |
| bait9a | 208F | [692](bait9a_exit2.png) | 715, [fight](bait9a_fight2.png) | [948](bait9a_kill2.png) | 132.2 |
| bait9b | 208F | 209 | 224, [fight](bait9b_fight1.png) | 624 | 78.0 |
| bait9b | 208E | 804 | 826, [fight](bait9b_fight2.png) | [991](bait9b_kill2.png) | 116.4 |

In bait9a the first Scamp alerted at 80 HP, so the shot may have missed.
The [second Scamp](bait9a_spell2.png) took 3 damage before the crossing.
In bait9b both Scamps noticed the approaching knight without a spell.
Each run returned to full health between fights. The lowest observed HP
was 97.809 in bait9a and 72.682 in bait9b.

The full run c30 repeated the two pulls from the prepared knight save.
After Flare hit FF002093, the knight [turned to the exit](c30_exit1.png)
and crossed at t3167. The Scamp followed at t3191 and died
[outside](c30_solo1.png) at t3355 with 133.539 HP left on the knight.
FF002092 noticed the knight during the next approach. The knight
[withdrew again](c30_exit2.png) and crossed at t3480. FF002092 appeared
at t3499 and [died outside](c30_solo2.png) at t3625 with 125.073 HP
left on the knight. By t3689 health was back at 176.

In c28 and c29 the 15-second wait expired with the patrol still overhead.
Both fired, with the upper guard 1,096 away at t4181 and 1,087 at t2320
respectively. Both guards alerted during the retreat. The next version
waits up to 60 seconds and cancels the shot if the patrol remains.
Keep the veto on crossing with a second alert foe. In c10 t1598 and
c12 t2419 an out-of-sight enemy 922 and 647 above the knight respectively
followed outside at t1622 and t2486. Both were idle at the crossing.

#### Rending Halls and the seventh group

The [sixth group](consistent_6.json) finished **0/3**. All three died
in Rending Halls. In c28 the last Scamp followed through 0001D126.
The knight [died at t5200](c28_death.png), 10/11. In c29 two
[Caitiffs at t5499](c29_death.png) were 104 and 177 away. Both
survived. FF002087 was last seen alive in the Blood Feast, leaving 8/11.

In c30 the first Caitiff alerted at t3790. The knight led it back to
[the door to the Blood Feast](c30_rending_exit.png) by t3837. The
door check rejected the crossing because [a summoned Scamp](c30_summon.png)
was also hostile. The knight eventually advanced into range of a second
Caitiff and [died at t5535](c30_death.png), 23/25. Both Caitiffs survived.

The seventh scored group is c31, c32, c33. Snapshot
`de1c6083d1c2d66e7ae4c479fb350306fca0bf9391c0c1a8747672a76528683e`
includes the longer patrol wait. It also distinguishes outdoor map
boundaries from doors. Replaying c28 t2138 removes the 16-point detour
away from the Scout. The interior control retains all 16 points.

This group sets `VIBQA_DUEL_PULL_SUMMONER=1`. At t3837 the Scamp
was out of sight, 1,489 away, and had no recorded attack. No summoned
Scamp (000C8924) appeared within 1,500 of the destination within 900
frames of the ten observed crossings with a hostile summon nearby in
the Blood Feast, Corridors and Rending Halls. The new check allows
crossing only for a confirmed Caitiff attacker with one such idle
summon at least 1,000 away and within 300 of the caster. Replaying t3837
now permits 0001D11A. A regular Scamp or a recorded attack still blocks
the crossing. Every attacker still requires observed death.

The separate bait10 diagnostics both died against three attackers.
In bait10b the patrol cleared after 27.5 seconds, but the knight missed
twice from [the same angle](bait10b_aim.png). [The first projectile
in flight](bait10b_flight.png) shows how close the firing line was to
the wall. Neither shot changed the target's HP or position. Closing the
distance then woke both Scamps and the upper guard. After group seven
was frozen, the retry now prefers another stationary target when the
first hasn't moved 30 units from the missed shot.

#### Inventory and the return path

The [inventory in c28 at t4791](c28_potions.png) ended at Restore
Fatigue. The knight had three Restore Magicka potions below the visible
rows and closed the inventory without using one. The duel now scrolls
the Alchemy list and verifies that the count of matching potions drops
by one. Two scripted inventory checks from `sig_p68_t02476` started
at 25.209 MP on build 323. Neither counts toward the full runs.

| Check | Potion count | MP after 300 more game frames |
| --- | --- | --- |
| sig_drink1_old, group seven | [3 → 3](drink_old.png) | 33.539 |
| sig_drink1_new, scroll and verify | [3 before](drink_scroll.png), [2 after](drink_new.png) | 49.139 |

In c29 the knight jumped against gate 00093EE0, rising from z509 to 593
and landing at 506. The return route mistook that jump for a drop. At
t4476 the first Caitiff was 1,088 away, its idle partner 1,080 away.
The knight advanced and both attacked. Removing the airborne samples
only after landing back at the takeoff spot restores a 17-point route
to the entrance in replay. Lower, distant or other-cell landings retain
the drop check.

#### Seventh group encounters and the eighth group

In c31 and c33 both Scamps, FF002093 and FF002094, followed the knight
back outside separately and died. The trajectories match through those
pulls. They diverged on entering Rending Halls. In c32 the knight canceled
the shot and killed both Scamps inside. The following pulls occurred
after the knight cleared the ground floor of the Blood Feast.

| Run | Exit from Rending Halls | Result |
| --- | --- | --- |
| c31 | [0001D118](c31_door.png), t4385 | The knight stayed at the door and [died at t4644](c31_clannfear.png), 9/11. |
| c32 | 0001D118, t4280 | FF002096 followed at t4290. It [fought alone](c32_pulled.png) and died at t4648. |
| c33 | 0001D11A, t4337 | FF00209E followed at t4349. It [fought alone](c33_pulled.png) and died at t4897. |

In c31, FF0020A2 (000C8BCD, 180 HP) appeared within 85 units of
FF00209F (00092D9A) during a cast at t4344. At t4385 the Clannfear was
753 away and had yet to attack. The knight tried 21 touch attacks and
one heal during 190 steps where the game reported active Silence
(`SLNC`) between t4455 and t4644.

The eighth scored group is c34, c35, c36. Snapshot
`3a61218b76828b86a409b8a755906e076026f376a7c89079c6ceeacd2ce823bf`
includes inventory scrolling, the alternate shot and the shorter path
back after a jump. The knight can back away even in melee and hold at
the edge of previously walked ground. The verified exit now permits
the c31 summoner case only with a witnessed summon, idle at least 600
away, no recorded attack from it and no additional alert opponents.
`VIBQA_DUEL_KITE_CHASED=0` preserves the crossing check. In 66 previous
crossings with at least two alerted non-summons within 2,000, two appeared
on the other side 57 times. Counting just the first such crossing per
session gives 14 of 21. The window ends at the next crossing or 900 frames.

The [seventh group](consistent_7.json) finished **1/3**. In c33, 26 of 26
attackers had a confirmed death when the knight took the stone. The audit
checked 12,167 consecutive observations in one autonomous attempt. The
prepared save still carries the harness verdict `unverified` for assisted
origin. The minimum was 9.793 HP at t9843.

| c33 turn | Evidence |
| --- | --- |
| 12264 | The knight activated [the Sigil Stone](c33_stone.png) at ref 00032D44. |
| 12271 | [Subjacent Sigil Stone added](c33_added.png). Inventory gained one 00042006. |
| 12303 | Quest 000224D8 advanced from stage 10 to 50. The knight returned to exterior cell 0000DB46 at 176 HP. The [last frame](c33_return.png) is still dark during the transition. |

#### When the second follower is a summon

Twice the knight led a caster back to [door 0001D4F0](c32_exit.png) in
the upper Blood Feast. Both times the caster summoned a Scamp **before**
the crossing. Both Scamps followed into the Corridors of Dark Salvation.
No second guard was present when the caster first noticed the knight.

| Run | Caster | Summon appeared | Door used | Result in the Corridors |
| --- | --- | --- | --- | --- |
| c32 | FF00208E | FF0020B1 at t6726 | t6754 | [Death at t7166](c32_death.png). The caster still had 18.6 HP. |
| c33 | FF002096 | FF0020CD at t8737 | t8773 | [Health fell below 10](c33_last_ten.png) at t9843. The knight survived and recovered to 176 by t9937. |

In c32 the caster and Scamp were 1,280 and 1,420 away and both out of
sight before crossing. The caster appeared at t6770 and the Scamp at
t6772. FF0020B6 first became hostile at t6887, after FF0020B1 died.
The c33 caster got two further Scamps, FF0020D2 and FF0020D6.

Four summoned Scamps (c32 FF0020B1 and c33 FF0020C7, FF0020CD, FF0020D2)
showed a death flag with positive HP 1,157–1,235 world frames after
appearing. These observations support trying a wait of up to 22 seconds
in cover. With `VIBQA_DUEL_WAIT_SUMMON=1`, the knight only waits at a
verified return door while both foes are idle, out of sight and at least
1,000 away. After waiting it needs an observed death and a fresh safety
check before activating the door. Losing the Scamp from view is insufficient.
On replay c32 t6753 begins waiting. At c31 t4385 and c33 t8772 the
knight declines to cross without waiting. In c38, the guard waited five
steps at [the Rending Halls exit](c38_wait.png), t5115–5119. The caster
and its Scamp regained sight at 1,226 and 1,278 away. The knight stayed
in the Rending Halls and turned to fight. This verifies cancellation
on regained sight. A solo crossing after expiry remains unverified.

#### Pulling at the lower entrance to the Corridors

The same two Scamps can first detect the knight at different points in
the approach. The following replays use the recorded observations. They
check the decision and leave the outcomes for a fresh session.

* In c34 at t6471 the [central Scamp](c34_center.png), FF00209F, was
  1,350 units away. The nearer Scamp was 937 away by a pillar. FF00209F
  alerted at t6480 and FF0020A0 at t6484. [Both were still alive at the
  knight's death](c34_scamps.png) at t7260. With
  `VIBQA_DUEL_FLARE_CORRIDOR=1`, the planner offers FF00209F at t6471
  after verifying the 2,434-unit trail back to the landing. The shot
  requires a stationary target in the central opening and cancels on alert.
* At [c35 t7028](c35_ramp.png) FF0020D8 already had line of sight
  from 248 above the knight. This was outside the 150-unit floor check.
  The mapped route to it was 1,680 units. Five steps later FF0020D7
  alerted too. The revised travel check stops at t7028 and the planner
  finds the route back to the entrance.

In the live c35 recording, FF0020D8 died first. Against FF0020D7, the
knight drank all three Restore Magicka potions. Items FF000DBD, FF000984
and FF00098E disappeared from inventory. The duel timed out at t8361
after 20 successful heals from 22 attempts, zero touch spells, 28.4
damage dealt and 221.1 taken. The Scamp followed through both doors
and [killed the knight at t8696](c35_end.png).

The [eighth group](consistent_8.json) finished **1/3**. The last counts
were 10/12 in c34 and 13/14 in c35. In c36, all **24/24** attackers
had a confirmed death before the [stone pickup](c36_added.png) at
t11844. The [return to exterior cell 0000DB46](c36_return.png) at t11877
is still fading in. Quest 000224D8 advanced from stage 10 to 50 and
the knight had 176 HP. The run covered 11,739 consecutive observations.
The minimum health was 29.862. The same prepared-save limitation applies.

Two watch-list actors were last seen alive. While hostile, FF002059
stayed at least 1,079 away and FF0020BD at least 1,004. Their only
recorded actions were idle or no action. Neither met the attack criterion.
At t10444–10453 the knight [dropped 576 units](c36_drop.png) in Sigillum
Sanguis while waiting in ambush, lost about 35 HP and recovered.

#### Ninth group

c37, c38 and c39 use snapshot
`723d953b10300eff070491f4b3a47ccb401b18243bc32ca1b8ff08d2ab2a3f66`.
The checks above are active. The knight stops holding position in
sight of ranged enemies and can use the walked trail for cover. Both
crossing exceptions are off. The rule that stopped pursuit at the
edge of walked ground is off because it also held the knight in
the Scout's line of fire and stalled against an idle target in c36.
The recordings are under `var/agent-chat/gate-volume/ai_sessions` on C.
The host still uses its normal admission lock, status and controls.

c37 and c39 each spent 476 steps in `hide` against Scout 00033478.
For comparison c28–c36 spent between 2 and 27 steps in that action
against the Scout. In c37, the [pursuit at t3930](c37_scout.png)
brought FF002057 and FF002058 into the fight. The Scout still had
14.1 HP. Both sessions [died with 5/8](c37_end.png) on frame 4188.
Their final images are byte-identical. Repeated trajectories reduce
the evidence for generalization, even in separate game processes.

The [ninth group](consistent_9.json) finished **1/3**. In c38 all 26
attackers were confirmed dead before the [stone pickup](c38_added.png)
at t11009. Quest stage 50 and the return to Kvatch at t11044 confirmed
closure. Minimum HP was 65.719, final HP 176. Of two other hostiles
on the watch list, FF002063 cast facing 128 degrees away with no line
of sight. Neither showed a directed attack. The three recordings are
also back in the normal session directory on E.

#### Tenth group

c40, c41 and c42 use snapshot
`0131dd29f855e4a6db4aa3f2023288659b6e2567c7092cc2c22601eabeaf6352`.
The walked trail still guides pulls. `VIBQA_DUEL_HIDE_TRAIL=0` disables
the further search for cover along that trail. `VIBQA_DUEL_MEND_CLOSING=1`
delays healing against a foe following through within its reach plus
100 units while health is at or above 25%. Storage is the same as group 9.

All three sessions drew both lower Blood Feast Scamps outside separately.
Each crossing through 0001D0E3 led to one live hostile and its confirmed
death in 00021072 before the attack action ended. The pairs below give
the crossing turn and the end of the attack.

| Session | First Scamp | Second Scamp |
| --- | --- | --- |
| c40 | 2097 at 3551–3779 | 2096 at 3822–4111 |
| c41 | 2096 at 2868–3287 | [2095 at 3337–3603](c41_second_outside.png) |
| c42 | 2095 at 2891–3111 | 2096 at 3287–3512 |

In c42 the [upper Caitiff](c42_summoner.png) FF002097 alerted at t4964,
884 away with no line of sight. Four further walking steps exposed the
knight. The first summoned Scamp followed the retreat and prevented
crossing at 0001D109. It expired, then a second appeared beside the knight.
At t5281 the player was dead and the Caitiff had 5.8 HP left.

#### Eleventh group

c43, c44 and c45 use snapshot
`1ca48850b6a700df3c66df90418d012ae68a96e849faf776bc756be465e7c7c6`.
Group 10 settings carry over with `VIBQA_DUEL_EARLY_SUMMONER=1`. On
the first alert from a lone Caitiff behind cover on the same floor, the
knight can stop early if a short route connects them and the previous
landing was clear. The c42 replay stops at t4964 with a ten-point route
back to the landing. The door still requires a fresh safety check.

### Changes under test

- In c09 the AI targeted a portal 2,068 units below the bridge and
  [fell](c09_bridge_drop.png) to 3.041 HP. Replaying t7361 and t7388
  now rejects a steep descent without a connected route. The path to
  [the upper door used in c06](c06_corridors.png) remains available.
- At the rockfall trigger the AI pauses once for up to five seconds, checking
  threats every quarter second. Near the ramp it can draw a melee foe back to
  recently walked ground. Replays of p53 and c11 stopped at first sight about
  1,130 units away, before the exposed stretch. A ranged threat in sight
  releases the movement restriction.
- In p58 the first heal spent no magicka. An arrow cost 4.1 HP and ended
  recovery. In c06 the AI was still at 63 HP after a missed heal at t4632.
  The opt-in recovery retries after a missed or partial heal when safe.
  It stops if another attempt fails to improve health or a threat closes.

### Live checks on the first repeatability group

| Session | Observed behavior |
| --- | --- |
| c14, t787–1050 | The Runt started 1,407 units away. The controller spent 120 steps drawing it back and [guarded at the ramp](c14_ramp_guard.png). It [finished the fight](c14_ramp_finish.png) at z 533, down from 537. HP went from 176 to 121, then back to 176. |
| c15, t1649–1845 | Runt FF00204F fell away from the ramp. The AI stopped at the edge, retained 176 HP and resumed travel. There was no evidence of an attack from this Runt during that encounter. |
| c14, t2009–2186 | At [first contact](c14_first_contact.png) Scamp FF00206F was 1,153 away, FF002070 was quiet at 1,432 and FF002071 was 986 above. The player exited through 0001D0E3 at t2024. [Only FF00206F followed](c14_scamp_outside.png). It died outside and the player returned to full health. |
| c13, t2824 | After killing Scout 00033478 the player could not wait. Eight heals took HP from 102.515 to 158.515. The new follow-up finished recovery to 176 before returning control. |

## Attacks during travel (build 323, single life)

The first two Codex sessions used the existing travel rule. The next four used isolated
copies of the travel and duel code. All started from the steel knight before the gate,
with zero recoveries and no checkpoints.

- In `sig_c01`, Scamp FF002039 cast at the player at t65 from 1,075 units away.
  Travel continued to t208, by which point the Scamp was 6,757 units away. It was
  last seen alive. The player later entered the Blood Feast at full health, went
  through 0001D127 at t2168, escaped back through 0001D11A at t2290, and
  [died fighting three enemies](c01_trio.png) at t2540. Five of nine attackers had confirmed deaths.
- In `sig_c04`, Scamp FF002035 spent 9.8 magicka at t842 from 947 units away.
  Travel stopped immediately and returned control at t843. The driver chose to
  [fight beside Ilend](c04_scamp.png). The Scamp was confirmed dead at t950,
  with 176 HP left on the player. The two encounters exercise the travel decision
  under different spawns and do not establish a change in survival rate.

For goals with `finish_targets`, travel now yields once per new confirmed attacker
even beyond the 450-unit proximity check. A repeated move can still reposition.
The situation driver also receives unresolved attackers on subsequent decisions,
with distance and bearing to the last observation only in the same coordinate space.
The reminder was added after c01–06 started. It does not clear the finish check.
Regression coverage is in `test_play_travel.py`, `test_play_attackers.py` and `test_situation_v1.py`.

## Separating attackers on build 323

With `VIBQA_DUEL_ENGAGEMENT=1`, the controller checks the actual entrance,
the previous side's hostile contacts and the walk back to the door front. The
Blood Feast entrance is a good example of why the front matters. Its pivot is
about 354 units above the floor. The walk ends only 95 units higher.

In `sig_c01` the first opportunity was t2134, with one alert Scamp. The path
back through 0001D0E3 was 653 units. At t2152 it was 1,510 units, two Scamps
had line of sight and an upstairs Caitiff was alert. The new planner selects
that return at t2134 and refuses to cross at t2152. It also rejects p48's
entrance, where the Scout was still attacking on the other side.

`sig_c10` tested a first version of the planner. At [first contact](c10_contact.png)
only FF002084 was alert. During the walk to 0001D0E3, FF002086 woke up on the
floor above (t1586). The player crossed at t1598 with 176 HP. The Scamp appeared
at t1621 and the Caitiff followed 25 game frames later. [Both reached the player](c10_both_followed.png),
who died at t2093. The added final check vetoes crossing on t1597. Replaying
that sample with only the upstairs alert cleared permits crossing. See
`tests/test_gate_engagement.py`.

In `sig_c06`, with escapes disabled, the player [fought the Rending Halls pair](c06_rending.png)
without changing rooms. FF002080 died at t3477 and FF002081 at t3772.
The player killed the Sigil Keeper by t5623 and [took the key](c06_key.png) at t5640.
This session used an earlier isolated variant. Its outcomes do not validate the new planner.

The separate rockfall experiment paused for up to five seconds at linked impact
triggers in 15-frame steps while safe. The [p52 rockfall](p52_rock.png) illustrates
the risk. Runs c09, c10 and c12 reached the upper path. In c11 the AI paused at
both triggers but [fell under the ramp](c11_fall.png) during melee at t1490–1499.
The pause remains experimental.

## Sigillum Sanguis on build 323

**Live run `sig_c06`.** The isolated variant used `VIBQA_DUEL_ESCAPE=0`,
`VIBQA_DUEL_FLOOR_PULL=1`, `VIBQA_GUARD_ROUTE=1` and `VIBQA_DUEL_HEALTH=1`.
It predated the engagement planner. Its travel interrupt did not cover
`go_to`. The player walked up the ramp to the Sigil Stone while two Dremora
became alert. The fight with FF0020B0 lasted until t8016. Four summoned
Scamps cast at the player. Each later had a raw death flag.

The player withdrew through 0001DAB1 into the Blood Feast at t8649 with
39.75 HP. Seven requests to rest at t8650–8656 returned `unsafe` without
advancing world frame 83114. [The pursuer arrived](c06_pursuit.png) at t8671.
The player went back through 0001DAA4 with the Caitiff following, then
left Sigillum again. At t9091 [FF0020B1 died](c06_last_caitiff.png) in the
Blood Feast. Player health had fallen to 13.004 before that final exchange.

**Replay of the revised planner.** The door activation at t7052 opened a
menu. The cell changed during a harness wait at t7055. The planner now
recognizes this transition only when the activation, target and fade agree.
On [the first alert at t7071](c06_first_alert.png) the caster was 887 units
away and 744 above the player. The other Dremora was still quiet. The route
back to 0001DAB1 measured 650 units along the recorded trail. The planner
offers the return there, then rejects it by t7073 as the player climbs.
The second Dremora woke at t7109. This replay checks the decision only.
It cannot tell us which enemies would have followed.

With the planner enabled, a second threat can trigger a withdrawal over
recently walked ground. The route stops at a gap, cell change, drop or
another enemy's reach. It follows at most three legs of up to 400 units each.
The situation driver also withholds the one-hour rest option during pursuit
and immediately after an unsafe or blocked wait. See `tests/test_gate_engagement.py`,
`tests/test_duel_chase.py` and `tests/test_situation_v1.py`.

## Pieces
- Shim (`tools/vib_shim/vib_sdl2_shim.cpp`, built to `E:\ViblivionQA\shims\play_duel`; the default DLL is unchanged):
  - With `VIBQA_OBS_EXT=1`, the shim reports per-actor `act` (HighProcess `sAnimAction`, symbol `off_proc_anim_action`) and `yaw`, plus the player's `body.act`.
  - The turn header `keep_buttons <mask>` keeps the shield raised across turns.
- `src/vibqa/play/duel.py`, used by `care.attack` when `situation-v1` and `VIBQA_OBS_EXT=1`:
  - It picks an opponent and stays committed to it.
  - It reads wind-ups and blocks melee blows.
  - It strikes recoils and staggers, with a power attack when fatigue allows.
  - It detects casts from drops in the foe's magicka and sidesteps them.
  - It lines up the melee foe between us and a caster.
  - It learns reach per base form.
  - It writes `duel_trace.jsonl`.
- The lab is a scratch tool: `duel_lab.py <tag> <set>` spawns foes in the TestingHall and fights them with the external driver.

## Engine facts used (viblivion source)
- The melee target must be within `fCombatHitConeAngle` (20°) of the attacker's heading.
- A blow that meets a raised block makes the **attacker** `Recoil()`, unless the blocker passes `CheckBlockStagger` (Block Expert) (`Actor.cpp` ~7240).
- Hitting a blocking foe therefore wastes our swing and opens us up.

## Measurements (steel knight, 176 HP)
| Foe | Old `tactical` HP lost | `duel` HP lost |
|---|---|---|
| Clannfear Runt | ~104 | ~51 |
| Scamp | – | 84 |
| Dremora Caitiff | – | 106–139 |

- `sig_p1` (live run): 8 duel kills, then two Caitiffs together took 166 → 50 HP.
  - 205 HP was lost while blocking: a blocked Caitiff blow still does ~8 of ~11.
  - A tap does ~4.4 damage; a power attack does 12–16.

## 2026-12-21 findings
- **Wait refused at full magicka:** see [AI-353](../AI-353/README.md).
- **Power attacks:**
  - A tap does ~4.4 against a Caitiff, a standing power attack 12–16.
  - `VIBQA_DUEL_POWER=idle` power-attacks a foe that stands in reach without attacking. One Caitiff: 97.6 HP lost vs 106.4 for power on recoil only.
- **Sidestepping casts does not work in heavy armor.**
  - `EVADE=side`: 134.7 lost.
  - Most damage landed during dodges, 55 HP of the ~100 lost.
- **Lunge:**
  - `VIBQA_DUEL_LUNGE=60` makes a forward power attack when the foe hovers 0–60 past our reach.
  - One Caitiff, same batch: 82.6 HP lost vs 128.2 with lunge off.
- **New shim sensor** (`play_duel2` DLL): per hostile `los` and `strat`, read from its running CombatController package:
  - `bTargetLineOfSight`
  - `eCurrentStrategy`: 1 melee, 4 ranged magic, 8 buff.
  - Symbols: `off_proc_cur_package`, `off_cc_target_los`, `off_cc_strategy`, `vt_combat_ctrl`.
  - A mage Caitiff (00000FCE) buffs, then fights in strategy 4 until its magicka falls from 180 to ~25 (about 4 bolts of 10 HP), then switches to melee.
- **`VIBQA_DUEL_HIDE=1`:** while a strategy-4 foe sees us from beyond blade reach, walk a navguide cover route, then wait out of sight with the shield raised (`ambush`).
- **Blocks only cover a 20° cone** (`IsTargetWithinStrikeAngle(target, attacker)` before `CalcBlock`):
  - A blow into a raised shield inside that cone makes us recoil.
  - In the Rending Halls two-Caitiff fight (melee Caitiffs 3EE70 / 47389, node `sig_p1_t03605`), every one of our recoils started with our swing into their block.
  - `VIBQA_DUEL_FLANK=1` circles with the shield up. It strikes only when the foe's shield is down or we are more than 24° off its heading.

## 2026-12-21 (later): archers, power punish, two foes, mid-fight heal, ledges
Lab: `duel_lab.py` on build 323 with the `play_duel2` shim. "Lost" is the HP lost in one trial. Comparisons ran in the same batch.

- **Archers** (`sig_p2` died to Scout 00033478, strat 2, kiting at 300–600 while we chased in the open):
  - `HIDE` now treats strategy 2 like strategy 4.
  - The shield goes up while closing on a drawing bow.
  - Scout in the TestingHall: won 2/2 (41.4 lost), and 29.0 lost on a later rerun.
- **Power punish on a blocker's first recoil tick** (`VIBQA_DUEL_BLOCKER_POWER=1`, default):
  - One Rending Halls Caitiff: 79.6 lost, no heals, vs 144.0 lost with 6 heals for a tap.
  - A tap there does 3.7; a power attack 15.2.
- **Two melee foes: funnel** (`VIBQA_DUEL_FUNNEL=1`, default):
  - Problem: the second Caitiff stood 65–80° off our shield, outside the 20° block cone, and all its blows landed.
  - Fix: back off and strafe away from its side so both come at us down one line.
  - Same batch: we dealt about 120 damage and lost 123.5, vs 36 dealt and 140 lost. Both Caitiffs ended at about 24/84.
- **Retreat-and-rest does not work against Dremora:** they keep pace with us in plate, at 74–260 units (36 → 13 HP, every `wait_hour` unsafe).
- **Mid-fight heal** (`VIBQA_DUEL_MEND=1`, default):
  - When: the selected spell restores health, HP is below 60%, magicka covers the cost, no foe is winding up, and every foe is either out of its reach or blocking, recoiling or staggered.
  - While a heal is in hand, the duel does not exit at the 30% floor; it backs off to cast.
  - Measured: Heal Minor Wounds costs 10.9 magicka and gives about +5 to +10 net.
  - Scamp + Caitiff together went from a loss to a win (133.4 lost).
  - Two Caitiffs is still a loss.
    - In the real run that fight is avoidable: at `sig_p1_t03605` both are calm, 2300 units off, and the Blood Feast door is 134 units away. The lab forces it with `startcombat`.
- **Ledges** (`VIBQA_DUEL_LEDGE=1`, default):
  - What happened: `sig_p3` killed 5 foes at full health. Then a fight with a Runt ended 485 units below the walkway, and travel never found the way back up (stalled under an overhang).
  - Fix: the duel no longer steps back or sideways where the pathgrid has no ground at our height within 200 of a point 120 ahead.
    - When the foe is ahead past a drop, the duel follows the pathgrid instead of walking straight at it.
    - Indoors this fired on 1 tick in 708.
- The duel trace now records `pz`, `ledges`, `funnel`, `face`, the other foes' bearing, cone error and threat flags, and the mend state.
- **Full runs `sig_p4` and `sig_p5`:** both died to two Rending Halls Caitiffs (20B0/20B1 and 207D/207E), after 9 kills each.
  - Both fights started by a door: one Caitiff hostile 400 away, the second still unalerted 950–1300 away.
  - The duel drew the second in.
  - Both duels also ended on the 45 s limit with the pair at a third of their health. The model then went through doors back and forth until it died.
- **Fixes:**
  - **Pull** (`VIBQA_DUEL_PULL=1`): before a duel, if another actor within 2000 is unalerted and a load door is within 600, go through the door and wait for the target on the other side. Each foe is pulled at most once.
    - Replay at `sig_p4_t04282`: the Caitiff followed through the door and died there (70.8 lost); the sleepers beyond stayed asleep.
  - **Progress timeout:** past 45 s the duel goes on while some foe lost health in the last 20 s (hard cap 180 s).
  - **Two-foe A/B (`ab23`, two batches, identical within each):**
    - Old funnel (back + strafe from a non-caster) without a strike gate left the pair at 51 HP combined.
    - With a strike gate (`VIBQA_DUEL_CLEAR=1`, no swing while the other foe is in reach): 116.
    - Vector funnel (`VIBQA_DUEL_FUNNEL_MODE=vec`): 107–129.
    - Defaults are now old funnel, gate off.
    - Two alerted Caitiffs together are still a loss in every variant.
- **Tests:** the full pytest has 2 failures outside this work (`test_ai_web` plans, `test_weather_sync` scenarios index). Both come from other uncommitted changes on the branch.
- **Full runs `sig_p8` and `sig_p9`:**
  - `sig_p8` cleared the Rending Halls at full health (12 kills), then stalled in The Blood Feast.
  - `sig_p9` died in the Rending Halls in a 2-on-1 against Caitiffs 20B7/20D0 after 10 kills. It entered that duel at 89 HP and mended twice.
- **Floor routes** (`src/vibqa/play/floorroute.py`):
  - The Blood Feast (`0001D0C8`) pathgrid has four parts that no walk joins: ground (35 nodes), middle (22), upper (22) and top (45).
  - `sig_p8` stood on the middle part and asked for `0001D4F0`, which is on the upper part, so go_to gave `wrong_floor` and the model spent 13 turns looking.
  - The door that climbs from there is `0001D580`. It leads into the Corridors of Dark Salvation, which is all one part, and `00085FA4` leads back into the upper part.
  - Fix: a search over (cell, pathgrid part) nodes, with each load door as an edge from the part in front of it to the part in front of its pair.
    - go_to and travel `wrong_floor` results now carry `via_ref`, `door_chain` and a hint.
    - The remaining doors appear as `floor_route` in each later observation, until the player reaches the goal's floor.
    - Ground → `0001DAA5` (top): `0001D127` → Rending Halls `0001D11B` → `0001D581` → Corridors `00085FA4` → Runed Portal `000C529F`.
- **Punish with taps (`ab30`):** one Caitiff, tag per variant, 2 reps.
  - HP lost:

    | Variant | Rep 0 | Rep 1 |
    |---|---|---|
    | Current settings | 68.1 | 80.2 |
    | Tap-only recoil punish (`VIBQA_DUEL_POWER_NEAR=0`) | 12.7 | 77.2 |
    | Back-block | 90.2 | 90.2 |
    | Follow-through punish | 94.7 | 94.7 |

  - Why: a tap lands twice inside one recoil. A power attack outlasts the recoil, and the Caitiff staggers us (36 `recover` ticks in the base trace).
  - Caveat: same-session-id traces append across lab batches. Use a fresh tag per batch.
- **`ab31` (fresh tags, 3 reps for one Caitiff and 2 for two; identical within each variant):**

  | Variant | One Caitiff, HP lost | Two Caitiffs |
  |---|---|---|
  | Base | 68.1 | win 126 lost; timeout at 4 HP |
  | Tap | **12.7** | **win, win (145 lost)** |
  | Back-block | 90.2 | timeout, timeout (16–18 HP left) |
  | Tap + back-block | 109.0 | timeout, timeout (11 HP left) |

  - `ab30`'s 77.2 tap rep ran under heavier load.
  - `sig_p10` is the first full run with taps (`VIBQA_DUEL_POWER_NEAR=0`) and floor routes.
- **Creature check (`ab32`, one rep per foe), HP lost, base vs tap:**
  - Runt 28.1 vs 58.3.
  - Scamp 67.8 vs 38.4.
  - Churl 38.0 vs 80.0.
  - Clannfear 89.0 vs a timeout at 132.6.
  - Scout 48.8 vs 69.8.
  - Scamp + Caitiff: timeout vs dead. Two Runts: dead with both.
  - Taps are not better everywhere.
- **Learned punish** (`VIBQA_DUEL_PUNISH_LEARN=1`, default): each foe kind starts with power punishes. Once it strikes back during one as often as half the clean ones, that kind gets taps.
  - The first trial (`q33`) diverged early: the Caitiff lost 100.3, the rest matched base.
  - **Chaos caveat:** identical inputs replay identically, but any change sends a fight down a different path. One sample per variant is not evidence. The lab now offsets each rep's start by 170 ms × rep (`ab34`: 4 reps per variant).
- **`sig_p10`** (taps): 5 kills at full health, then stalled outdoors.
  - After a duel ended about 460 above the dead foe, rejoin_path walked down into the pit under avalanche trap `0008DAB4`.
  - The trap's rocks sat under the crosshair of every walk out, and `hazard_near` stopped 30 turns of rejoin_path and go_to.
  - Fix (`hazards.approaching`): a crosshair hazard is reported once, until the player has been `HAZARD_REWARN_DIST` away from where it was reported, the same rule proximity warnings already used.
- **`ab34`/`ab35` (4 jittered reps), mean HP lost:**
  - Caitiff: base 69.6, tap 37.7.
  - Clannfear: base 94.6, tap 134 (four timeouts).
  - Two Runts: base won 1 of 4, tap 3 of 4.
  - "Smart" (taps for guard-raisers or with a second foe near, `VIBQA_DUEL_PUNISH_SMART`): Clannfear counts as a guard-raiser too, so it timed out four times. Off by default.
- **Per-strike exchange (about 900 strikes, damage dealt / HP lost in the 96 frames after a strike):**
  - Clannfear: power into a recoil 12.2/1.8, power at an idle foe 11.7/13.9, bash 2.7/8.0.
  - Caitiff: lunge into its follow-through 6.9/0, lunge at an idle foe 4.3/5.8, tap into a recoil 3.5/1.2, power into a recoil 8.1/4.0.
  - Scamp: lunge at an idle foe 10.8/12.3. Runt: lunge at an idle foe 10.0/13.8.
- **Strike ledger** (`VIBQA_DUEL_LEDGER=1`, default):
  - Each foe kind keeps dealt/lost per strike class: tap or power into a recoil, lunge or power into a follow-through, lunge or power at an idle foe, bash.
  - The priors are the numbers above, weighted as 2 strikes.
  - Each class is tried 2 times against a new kind. After that it is used only while its exchange is at least 1.3.
  - Into a recoil, a power attack is used while its exchange is at least 0.7 times the tap's.
  - The trace end record lists the booked strikes; `reach.ledger` is in the duel result.
- **`sig_p11`** (learned punish, crosshair-hazard dedup, floor routes):
  - `wrong_floor` on `0001D4F0` returned `via_ref 0001D581`, and the model took it into the Corridors at full health. That is the furthest so far.
  - Fights in the Corridors went down to 48 HP, all won.
  - It then wandered the Corridors for 120+ turns. The cell-level survey never offered `00085FA4`, the door into the upper Blood Feast.
- **Floor-aware survey** (`vision._floor_route`): for the top 4 static hits in an interior, the first door comes from `floorroute.chain`, and `door_chain` is attached.
  - The top hit's chain becomes the pending `floor_route`.
  - From the Corridors to Sigillum Sanguis: `00085FA4` → Runed Portal `000C529F` → `0001DAA4`.
  - `sig_p12` runs this code.
- **`ab36` (ledger, jittered), mean HP lost:**
  - Caitiff 51.0, Churl 24.7, Clannfear 82.4 (best of all variants), Runt 52.5, Scamp 86.7.
  - Two Runts: 2 of 4 won. Two Caitiffs: 1 of 4 won (126 lost); the other 3 hit the lab's time limit.
- **Dodge learning:** across all lab traces a sidestep was still hit 42% of the time by Caitiff casts and 94% by Scamp casts.
  - Each kind now counts its dodges and the hits that landed anyway. After 3 tries, a kind whose casts land through 70% of sidesteps is not dodged; the duel closes in instead.
  - `ab37`: about the same as `ab36`; two Caitiffs 1 win (102.5 lost) and 3 time-limit endings at 20–48 HP.
- **`sig_p11`** stalled in The Blood Feast with 16 kills and no deaths (code before the floor-aware survey).
- **`sig_p12`** died on the Blood Feast ground floor.
  - The model attacked Scamp 2073. Scamp 2074 also cast from 800–1100 away, and 2075 fought at the blade; we got 2075 to 14 HP.
  - Hiding from the casters cost about 50 HP. The duel ended `hp_low` at 20 HP, and the retreat afterwards failed.
- **Crowd pull** (`VIBQA_DUEL_PULL_CROWD=1`):
  - When the target and every other alerted foe within 1500 are still 250+ away, and a load door on our own pathgrid part is within 1400, lead them through it.
  - Fight whichever comes through first. The whole pack is marked as pulled, so it is never led back.
  - The first replay (`q38`) picked a door a floor up (`pull_wrong_floor`); doors must now be on the player's own part.
  - The replays from `sig_p12_t02885` (`q38`/`q39`) did not reproduce the real start: the lab alerts a different Scamp first. Inconclusive.
- **`sig_p13` and `sig_p14`**: full runs on all of the above.
- **`sig_p13` and `sig_p14`** both died on the Blood Feast ground floor / Rending Halls entry, after 7 kills each.
  - `p13`: the crowd pull's walk stopped `hp_drop` 300 short of the door, and the pair fought us in the open (166 → 27).
    - Fix: while leading a pack to the door, go_to no longer stops on a hit (`session._walk_under_fire`).
  - `p14`: a lone Caitiff (20A6) took 133 → 30: 49 through the block, 43 while staggered. The run then went back and forth through doors at 4–18 HP.
- **Evade modes (`ab40`, 4 jittered reps)**, mean HP lost for Caitiff / Scamp / Clannfear / two Caitiffs:
  - Block (default): 62 / 79 / 94 / 131 (1 win).
  - Back: 63 / 116 / 127 (all timeouts) / 159 (1 death).
  - Side: 55 / 88 / 134 / 153 (1 death).
  - Block stays.
- **Cold Touch** (`VIBQA_DUEL_ZAP=1`):
  - The knight knows Cold Touch (15 frost, touch) and Heal Minor Wounds. The Magic menu pauses the game, so the duel selects each when needed (`combat_magic.select`).
    - The first attempt failed 3 of 3: the All tab lists spells with no category.
  - Cold Touch costs 23 magicka; the duel keeps one heal's magicka back.
  - `q42`: 21 casts dealt 10.8 for 3.5 lost, against power into a recoil 14.5 for 0.5.
  - Mean HP lost: Scamp 60 (was 79), Caitiff 58, Clannfear 96, two Caitiffs 151 (1 death).
  - The prior is now the measured exchange, so the ledger casts only against kinds where the sword does worse.
- **`sig_p15`–`sig_p17`**: full runs on all of the above.
- **Fable review** (read the engine source, `duel.py` and the `sig_p9`–`sig_p17` traces). Its ranked causes of death:
  1. **Fatigue.** One fatigue multiplier scales block share, our weapon damage and our stagger resistance. A power attack costs about a quarter of the bar, and the fixed 60-point gate let fights run near empty.
     - `sig_p14` 20A6: fatigue median 56 of 208, hits at about half their rested damage, 91 of 379 ticks staggered.
  2. **The heal barely fired.** Recoil windows always went to the sword; the window needed every foe beyond `Reach.theirs`, which only grows; and the 60% trigger wasted magicka regeneration.
     - `sig_p13` 20A7: 165 → 27 HP with no heal attempt.
  3. **The ledger is biased.** It books every hit from any source with no guard baseline, a new strike closes the previous account early, and a ruled-out class is never retried.
  4. **Packs are arithmetic:** two Caitiffs cost about 165 of 176 HP. Only sequencing or more sustain helps.
  5. **The block's value has never been measured cleanly.**
  6. **The 30% exit leaves an unwinnable state.**

  Method advice:
  - Stop 4-rep A/Bs of mean HP lost.
  - Compare two arms at a time with 24–32 jittered reps, scored on win rate with HP above a threshold.
  - Measure mechanics with controlled tests.
- **Changes from that review:**
  - **Fatigue governor** (`VIBQA_DUEL_FATIGUE_SHARE=0.65`): power attacks and lunges need 65% of the highest fatigue seen; below that, taps.
  - **Heal:**
    - Triggers below 60% HP, or 20+ missing with magicka at 90% of its peak.
    - Its reach check is capped at 200.
    - Below 50% HP a recoil window goes to the heal before the sword (`MEND_URGENT`).
    - The Magic menu is opened only once a heal is otherwise ready (before, the condition opened it before checking the rest).
  - The trace now records our magicka.
  - `ab43`: one Caitiff, 24 reps each, new vs all of this off.
- **`sig_p17`**: died in The Blood Feast after 8 kills.
- **`sig_p16` death, reported by the user while watching** ("defeated the dremora, but dies to the scamp… never tried to run away and recover… backpedalled a little, got stuck, and died"):
  - t138: killed Caitiff 2094, 176 → 104 HP, 0 heals.
  - t140: the duel on Scamp 20B5 went 92 → about 24 HP while taking the Scamp 80 → 22.9, then left (`hp_low`) with 2 heals cast and magicka 80+.
  - t141–t146: the model alternated `go_to` (spike trap `hazard_near`), `attack`, `retreat` and `evade`.
    - Every re-entered duel started below the floor and left at once (0 frames).
    - The Scamp stayed within about 280 the whole time, so retreat never opened a gap.
    - It died two hits from a kill.
- **Every death in this set followed an `hp_low` exit** with the foe nearly dead:

  | Run | Our HP at exit | Foe HP at exit |
  |---|---|---|
  | `sig_p12` | 27 | 11 |
  | `sig_p14` | 30 | 39 |
  | `sig_p15` | 46 | 26 |
  | `sig_p16` | ~24 | 23 |

  No run survived leaving. A daedra runs as fast as a knight in plate, and magicka comes back at about 1.5 a second, so walking away heals nothing.
- **Changes:**
  - **Finish projection** (`VIBQA_DUEL_PROJECT`, on by default):
    - The duel keeps a running total of health dealt and health lost this fight. Their ratio is shrunk toward 1.0 over 40 HP of evidence.
    - It leaves at low health only when `hp + 0.5 × the heals magicka can buy − the cost of finishing every foe within 800` is below 0.
    - For `sig_p16` that works out to `24 + 0.5 × 49 − 22.9 / 0.84 ≈ +21`: stay. A fresh Clannfear at 20 HP with no magicka gives −106: leave.
    - The `hp_low` result reports `projected_left`.
  - **Mid-fight potions** (`VIBQA_DUEL_DRINK`, on by default):
    - `combat_magic.drink(session, effect)` drinks one potion with that single beneficial self effect, from the inventory. The inventory pauses the game.
    - **Restore Magicka** is drunk when we are hurt and below one heal's cost.
    - **Restore Fatigue** is drunk below 35% of the highest fatigue seen.
    - Each effect waits 900 frames between drinks.
    - The steel knight node carries no Restore Health potion. It has Restore Magicka ×3 (about 39 each), Restore Fatigue ×4 and Speed ×1.
    - The trace end record adds `drank`, `dealt_lost` and `margin`.
- **`ab43`, interim after 13 reps each:**
  - New (fatigue governor + heal changes): 13 of 13 won, mean HP lost 49.8, median 60.
  - Old: 12 of 13 won, mean 66.5, median 75.
  - From rep 13 on, both arms also run the projection and drink code. Each lab rep is a fresh subprocess.
- **`sig_p18` and `sig_p19`:** full runs on all of the above.
- **`ab43` final (24 reps each, one Caitiff):**

  | Arm | Won | Mean HP lost | Median | Won with >100 HP left |
  |---|---|---|---|---|
  | New (fatigue governor + heals) | 23 | 52.3 | 53.1 | 18 |
  | Old | 21 | 67.1 | 75.3 | 10 |

  - Losses counted as 176.
  - Permutation p = 0.02. P(new loses less) = 0.70.
  - **Adopted.** It is already the default.
- **`ab44`** (two Caitiffs, 16 reps each, projection + drinks vs off):

  | Arm | Won | Timeout | Died |
  |---|---|---|---|
  | Projection + drinks | 9 | 6 | 1 |
  | Off | 10 | 6 | 0 |

  - The HP-lost lists match almost pair for pair.
  - **Not a test of the projection:** the lab driver heals and re-attacks after any exit (up to 6 restores), so leaving costs nothing in the lab. In real runs it cost the run every time.
  - The one death was a correct "leave" call. The projection gave −29.5 after dealing 40.8 and losing 198.8. Re-entered duels then left at once 14 times (margin −2 to −17).
  - Two Caitiffs together are lost toe to toe. Only the pull and the fight budget address that.
- **`sig_p18`/`sig_p19`:**
  - 4 kills each outdoors, with no low-HP exit.
  - Both then attacked Dremora on a tower ramp 540 units above them, out of sight and not fighting. The duel ended `stuck` twice in each run.
  - Change: the `stuck` result now carries `foe_dz`, `foe_sees_us` and, for such a foe, a hint to leave it.
  - Both runs were stopped and relaunched on the new code as `sig_p20`/`sig_p21` (restart rule).
- **Shield timing** (the user, watching: "we have triggers… instead I just see random times when the shield goes up"). Measured over the `sig_p16`–`sig_p20` traces:
  - **Foe winding up within 250:** the shield was up in 25–37% of those ticks. In 50–64% we were mid-swing or mid-cast and could not block.
  - **Archer drawing on us in sight:** the shield was up in 0–1% of those ticks.
  - **Foe idle:** 30–50% of all shield-up ticks.
  - **What we were committed to when the foe wound up:**

    | Our commitment | Foe at the time | Starts | Foe wound up during it | HP lost per start |
    |---|---|---|---|---|
    | Lunge | Follow-through | 27 | 19 | 4.7 |
    | Power attack | Follow-through | 16 | 15 | 5.3 |
    | Heal cast | Follow-through | 28 | 13 | 3.3 |
    | Lunge | Idle | 22 | 18 | 3.7 |
    | Power attack | Recoil | 34 | 17 | 1.7 |
    | Tap | Recoil | 15 | 5 | 1.3 |

    A follow-through is not an opening. Creatures chain into the next blow.
  - **Our own cast** shows as act 2 → 3 for about 23 ticks (1.5 s). Against Scout 3478 (`sig_p20`) 17 heals stopped the chase: 0 dealt, 87.6 lost.
  - **Arrows** land one tick after the archer leaves act 5, which lasts 11–14 ticks. `sig_p20`: 5 arrows, about 17.5 each.
- **Changes:**
  - **`BOW_SHIELD`** (on by default): the shield goes up while an archer in sight holds a drawn bow on us (act 5). The rest of the chase runs with the shield down.
  - **Heals** are no longer cast while an archer in sight is drawing on us.
  - **`RECOIL_ONLY`** (`VIBQA_DUEL_RECOIL_ONLY`, off pending A/B):
    - Lunges only into a recoil or stagger.
    - Idle power attacks only at a foe in no action, after 3× the stand-off.
    - No power attacks into a follow-through.
    - No heal cast with a blade mid-attack within its reach + 150.
- **`ab45`:** a lone Scamp, 24 reps each, recoil-only vs default.
- **`sig_p22`** (recoil-only) and **`sig_p23`** (default): full runs.
- `sig_p20` (9 duels, then lost to Scout 3478 on a timeout) and `sig_p21` were stopped for the restart.
- **Correction:** the "5 arrows, 17.5 each" figure divided the whole fight's loss by 5 matched hits.
  - A per-arrow count (an HP drop within 8 ticks of the bow leaving act 5) gives 28 arrows at 3.9 each in `sig_p20`.
  - In the earlier scout lab reps: 170 impacts. 160 with the shield down at 4.1 each, 10 with it up at 3.4.
  - Impacts land 0–4 ticks after the release is seen (1 tick = 4 frames), most often at 1, and about 1 in 6 in the same sample.
- **The user's direction:** raise the shield when the arrow is loosed, not during the draw, and hold it through the flight.
  - `BOW_SHIELD` modes:
    - `release` (default): shield for `min(30, 8 + d/60)` frames after each release in sight.
    - `draw`: also during act 5.
    - `off`.
  - **`ab46`:** Scout, 12 reps an arm. It measures shield state at each impact (`scratchpad/arrows.py`) and damage per arrow.
  - `ab45` (Scamp, recoil-only vs default) is still running. `sig_p22`/`sig_p23` were stopped before this change.
- **Strikes into a recoil: do they leave us open?** (User: "after a block, the enemy should be staggered. If not, you leave yourself open to followup attacks.")
  - Measured over `sig_p16`–`p20` and the `q43`–`q45` lab traces:

    | Strike | Started | N | Foe wound up during our commitment | HP lost | Damage dealt |
    |---|---|---|---|---|---|
    | Power attack | Ticks 0–1 of the recoil | 136 | 44% | 1.5 | 13.3 |
    | Power attack | Tick 4+ | 9 | 67% | 1.6 | 4.7 |
    | Tap | Ticks 0–1 | 49 | 0% | 0.9 | 2.5 |
    | Tap | Tick 4+ | 20 | 80% | 1.2 | 4.0 |

  - **Timing:** a power attack commits us for about 21 ticks, against a median of 13 recoil ticks left (stagger: 18 vs 9). A tap commits about 14, which fits a recoil but not a stagger.
  - **Verdict:** a power attack into a fresh recoil stays the best trade (about 9 dealt per HP lost, against 2.8 for a tap). The opening it leaves costs about 1.5 HP on average.
  - Late strikes and strikes into a follow-through or an idle foe are the ones punished. `RECOIL_ONLY` removes them (pending `ab45`).
- **Scamp fireballs** (the user: "the scamp throws fireballs a lot too. i wonder if blocking reduces those"). From 45 Scamp lab traces:
  - **Hit rate:** 207 casts (Scamp magicka drops by more than 3), 202 hits.
  - **The shield does nothing against them:** 10.0 a hit with it up (n=30), 9.9 down (n=172).
  - **Melee-range hits:** 8.6 with the shield up, 10.8 down.
  - **Share of the damage:** about 4.6 fireballs a fight, roughly 45 of the 60–70 HP a Scamp costs.
  - **By our distance at the cast:**

    | Distance | Casts | Scamp wind-up ticks |
    |---|---|---|
    | Under 120 | 9 | 1251 |
    | 120–200 | 68 | 2180 |
    | 200–300 | 125 | 1278 |
    | 300+ | 10 | 79 |

    Up close it claws. The casts come once we have stepped back.
  - **New `PRESS`** (`VIBQA_DUEL_PRESS`, off pending A/B): against a kind that has cast at us (or `strat` 4), within 600, every back-off move (recover, mid-swing, block, guard) becomes "step in beyond 110, hold between 70 and 110". Closer than 70, it backs off as before.
- **The knight's spells** (game data):
  - **Protect:** Shield 5 for 30 s. Armor against physical blows only, so no use against fire.
  - **Heal Minor Wounds:** Restore Health 8.
  - **Star of the West:** a daily power, Absorb Fatigue 100 on touch. A foe at zero fatigue collapses. To be probed on the hardest foes.
- **`ab45` final** (a lone Scamp, 24 reps each):

  | Arm | Won | Mean HP lost | Median | Won with >100 HP left |
  |---|---|---|---|---|
  | Recoil-only | 23 (1 timeout) | 73.1 | 74.0 | 17 |
  | Default | 24 | 67.4 | 64.0 | 19 |

  - Two-sided permutation p = 0.46.
  - **`RECOIL_ONLY` stays off.** Against a caster a slower fight means more fireballs, and those are most of the damage.
- **`ab47`:** `PRESS` on vs off against a lone Scamp, 24 reps each.
- **`ab47` final** (Scamp, `PRESS` vs base, 24 reps each, all won):

  | Arm | Mean HP lost | Casts a fight | Ticks within 120 | Median distance |
  |---|---|---|---|---|
  | `PRESS` | 72.8 | 4.21 | 32% | 148 |
  | Base | 70.7 | 4.67 | 27% | 159 |

  - p = 0.81. The Scamp keeps its own range.
  - **`PRESS` stays off.**
- **`ab46` final** (Scout archer, 12 reps an arm, all won; `scratchpad/arrows.py`):

  | `BOW_SHIELD` | Mean HP lost | Impacts with the shield up | Shield-up share of ticks | Shots |
  |---|---|---|---|---|
  | `release` | **30.5** | **100 of 174 (57%)** | 15% | 180 |
  | `draw` | 34.3 | 138 of 226 (61%) | 35% | 229 |
  | `off` | 35.3 | 18 of 198 (9%) | 11% | 201 |

  - A blocked arrow did 3.0–3.1 damage, against 4.1 unblocked.
  - Raising the shield on the release (the user's call) blocks nearly as many arrows as holding it through the aim, with less than half the shield time. The faster chase means fewer shots.
  - **`release` is the default.**
- **Post-kill restore** (`care.restore_after_kill`, `VIBQA_KILL_WAIT`, on by default):
  - After a kill, with no threat in view and HP or magicka short of full, it waits an hour through the game's Wait menu, which restores both in full (`sig_p16` t4011: 74.8 → 176 HP).
  - If the game refuses ("enemies nearby"), it closes that message itself (it used to cost the model a turn) and falls back to heal casts.
  - Before this, a kill was followed only by heal casts. The fatal `sig_p16` Scamp fight began at 92 of 176.
- **Star of the West** (`VIBQA_DUEL_STAR`, off): cast once into the recoil of a foe with 100+ full health. The Magic-menu selector takes powers when asked. Not tested yet.
- **`sig_p24` and `sig_p25`:** full runs on these defaults.
- **`sig_p24`/`sig_p25`:** 4 and 5 kills outdoors with no low-HP exit.
  - The first post-kill wait was refused (`unsafe`, more Caitiffs about) and fell back to heals.
  - Both attacked Clannfear Runt `FF002057` (base `0003E9CC`) on a disconnected level above them. Both duels ended `stuck`. See [AI-355](../AI-355/README.md) for the controller fix and [AI-354](../AI-354/README.md) for the audit of confirmed kills in ab43–47.
  - `sig_p25` against Scout 3478: 0 dealt for 56.3 lost and 7 heals, then `menu_opened`.
    - The ledge guard refused 51 of 235 advance ticks at 200–300. The Scout stood on an off-grid rock 50–100 above us.
    - We spent 40 ticks staggered by arrows.
- **Changes:**
  - **Uphill:** the forward step toward a foe more than 30 above us within 500 is no longer refused by the ledge guard, and does not count as blocked.
  - **No heals with an archer (`strat` 2) in sight within 1500** unless below half health. Between shots a cast still stopped the chase.
  - **`care.wait_hour`:** when the game refuses to wait, the harness closes the message box itself and returns a hint.
- `sig_p24`/`sig_p25` were stopped and relaunched as **`sig_p26`/`sig_p27`**.
- **`sig_p26`:** the first run to kill Scout 3478 (duel #6: 69.7 dealt for 53.0 lost), after Scamps 2039/2036, Stunted Scamp 2037, Clannfear Runt 204B and Clannfear Runt FF002057 (base 0003E9CC, on the tower ramp; earlier runs called it a Dremora). Identities checked against the ESM by Codex. The uphill fix made 2057 reachable.
- **`sig_p27`:** wedged off-grid on the Oblivion plane at (−6555, 10317).
  - `rejoin_path` chose the node at z 50, about 100 east, then aimed past it at that node's farthest neighbour, at **z 600** up the tower ramp.
  - It failed 3 times in a row on the same node and target.
- **Fix in `navguide.rejoin_path`:**
  - Aim at the farthest neighbour on the node's own level (dz < 100) when there is one.
  - Record a node that ended stuck, blocked or timed out from a spot. Later calls within 300 of that spot in the same cell skip it, and the result says so.
- **`sig_p27` was replaced by `sig_p28`.** It runs the latest tree, including Codex's AI-354 promotion handling. `sig_p26` continues on its earlier code.
- **Codex is coordinating through the bridge** (`var/agent-chat/merge.md`):
  - **Codex owns:** promotion/notice handling, the inactive-Runt `approach_only` guard, independent raw-death audits (`tools/duel_audit.py`), the Star of the West probe and the Scamp fireball problem.
  - **Claude owns:** duel decision logic, the post-kill restore, `rejoin_path` and the `sig_pN` runs.
  - **Codex's audit** found the legacy lab counts a vanished foe as a kill. `q46off`: 11 of 12 real clears.
- **Codex audit (raw ref + `dead=1`):** all six `sig_p26` kills through t2185 and all three `sig_p27` kills are real. Scout 3478 shows a stale 0.5 HP but is dead.
- **Lab alias fix:** `duel_lab.py` spawned `0001F1AA` as "clannfear". Per Codex it is LVLC OrcAdventurerRandom100 (an Adventurer). The alias is now CREA CreatureClannfear `00034EA3`. Earlier "clannfear" lab results were against an Orc adventurer.

### sig_p26 death in the Blood Feast (2026-12-21)

- **Cell:** 0x0001D0C8, the Blood Feast (Codex, from the ESM). The cell places three `LL1DaedricBeastLvl100`. **Pack:** FF002087 (a Scamp, still at 52 HP at the end), FF002088 and FF002089. All three are daedric beasts from that list. My earlier notes called 2089 a Dremora; that was wrong.
- **Losses:** 151 HP lost for 49.5 dealt. Exit `hp_low` at margin −357 (t2654, player at 16.4 HP), then retreat/evade and death.
- **Why the crowd pull did not fire:** `pull_plan` used nearby `dist`, which is across the floor only. FF002089 (a daedric beast) was 194 away on the floor but about 1000 above, one storey up. Its 194 broke the `all(gap ≥ PULL_CROWD_GAP)` check, so the pack was engaged as one fight.
- **Fix:** `pull_plan` now measures every gap in 3D (`_d3`), for the crowd check, the quiet check and `target_dist`.
  - Regression test: `test_a_foe_a_storey_above_does_not_block_the_crowd_pull`.
- `sig_p28` was on the code from before the fix. It was stopped and relaunched as **`sig_p29`/`sig_p30`**.
- **Codex controls on the disconnected-level guard:** both pass.
  - The p26 replay from t1369 killed 2057 with all 251 inputs matching the record.
  - `p25_t01326` yields: 12 matching steps, 176 vs 158 HP.

### Star of the West in a single life

Build 323, `play_duel2`, `kvatch_pregate_steel_clean_t00060`, Testing Hall.
Each `duel_survival_ccstar2_{foe}_{rep}_{flag}` run started at 176 HP.
Reps 0 and 5 differed by an 850 ms spawn delay. Both arms used the lab-only
`VIBQA_DUEL_STAR_HP=1` so the 41 HP Churl was eligible. The only paired
change was `VIBQA_DUEL_STAR=0` or `1`. Loss is initial minus final HP.

| Opponent | Off, wins and mean HP lost | On, wins and mean HP lost |
| --- | --- | --- |
| `clannfear` (00034EA3, 180 HP) | 0/2, 160.85 | 0/2, 160.05 |
| `dremora_churl` (00000FCB, 41 HP) | 2/2, 55.65 | 2/2, 63.15 |

Both Clannfear pairs ended at `hp_low`. Only rep 0 cast the power in
each enabled arm. On both casts, `00047ADE` was selected, the cast key
was sent and player fatigue rose to 208. The same live target `FF002035`
remained in recoil (act 7) and then attacked (act 2).

- [Clannfear at t50](star_clannfear.png) went from 248.8 to 149.7 fatigue
  and [attacked at t60](star_clannfear_attack.png).
- [Churl at t327](star_churl.png) went from 173.2 to 94.0 fatigue
  and [attacked at t337](star_churl_attack.png).

No collapse was visible and neither target reached zero fatigue. Leave
the power off by default. These few trials do not test an exhausted foe.
The lab now uses the ESM's `CreatureClannfear`. Form `0001F1AA` is
`OrcAdventurerRandom100`. The four earlier `ccstar1_clannfear` attempts
failed spawn verification and are excluded.

### What can spawn on the Kvatch route

The steel-knight save is level 8. Among 52 placements in the Kvatch
Oblivion world and five route interiors, the standard 180 HP Clannfear
(`00034EA3`) first appears at effective level 13. The relevant placement
modifiers are zero or negative. This finding covers natural spawns in
these cells. It excludes summons and other Oblivion gates.

| Cell | Relevant lists in Oblivion.esm |
| --- | --- |
| Rending Halls `0001D0C7` | `0003ECFD` and the Dremora list `0003ECF9` |
| Blood Feast `0001D0C8` | Three `0003ECF5` beast lists. Runts start at level 5 and Scamps at 7. |
| Corridors of Dark Salvation `00085E4F` | Two `0003ECF5` and three `0003ECFD` |
| Reapers Sprawl `00033B5E` | Two `00034097` lists |
| Sigillum Sanguis `0001D4D5` | Dremora boss `0003ECF0` and mage `00088B50` only |

### Campaign audit

Run `tools/duel_audit.py --session sig_p26 sig_p27 sig_p28 sig_p29 sig_p30 --out var/gate-audit.json`
with the repository Python. The report checks each primary and incidental
claim against the same actor's live and dead flags, records the start and
end cells of each attack and preserves the pull plan. An observed death
alone does not identify who killed the actor.

On build 323, `sig_p26` had seven confirmed claims across six successful
attacks, including Scout `00033478` at t2185. The seventh attack ended
at t2654 with `hp_low`, player HP 16.4 and Scamp `FF002087` alive at
52 HP. The first zero-HP sample was [during retreat at t2691](p26_retreat.png)
in the Blood Feast. All four claims in `sig_p27` and all three in
`sig_p28` were confirmed before those sessions were stopped.

### Scamp fireballs in the Testing Hall

**Keep the current default.** On build 323, all 18 completed trials
confirmed the same spawned Scamp `FF002035` dead. Reversing direction
reduced likely fireball hits, but one fight cost 26.8 extra HP. For
one-life play we wanted a lower mean without a loss of more than about
20 extra HP in any pair. Neither tactic met both conditions.

| Trials | Kills | Mean net HP lost | Mean damage before healing | Likely hits / releases |
| --- | ---: | ---: | ---: | ---: |
| Current behavior, all reps | 7/7 | 76.61 | 107.61 | 34/35 |
| Reverse, all reps | 7/7 | 70.06 | 98.06 | 24/40 |
| Current behavior, reps 0, 3, 6, 9 | 4/4 | 78.35 | 109.85 | 21/21 |
| Close and interrupt, same four reps | 4/4 | 75.08 | 85.58 | 15/15 |

Reversal cost less net HP in five of seven pairs. Rep 0 cost 79.5 HP
versus 52.7. Rep 4 showed the largest saving, 33 HP, but its world
clocks differed by three frames before the first combat input. Excluding
that pair leaves 71.82 versus 69.67 net and 96.32 versus 97.67 gross
for current behavior versus reversal.

The isolated lab snapshot (package SHA-256 prefix `c21ea057`) used
`VIBQA_DUEL_SCAMP` with `off`, `reverse` or `interrupt`. No campaign
setting was added. The player began at 176 HP on the same node as the
Star trials. Reps delayed combat by 170 ms times the rep number.

- **Reverse** for a lone Scamp winding up from at least 165 units.
  Strafe, [change direction near release](scamp_reverse.png) at 40
  frames and continue through frame 60.
- **Interrupt** by closing during the first 35 frames and trying a
  quick strike within 43 units of sword reach. In rep 9 the Scamp
  [released its bolt](scamp_release.png) before the [strike landed](scamp_impact.png).
  Some fights gave no opportunity to try the strike.

The hit estimate matches each 8.5–11.5 point Scamp magicka drop to
one unused 9–11 HP drop within 30 world frames. The shim does not
identify the damage source. Net HP loss uses final HP and gross damage
uses the duel trace's `dealt_lost` counter.

Session IDs use `duel_survival_ccscamp{batch}_{rep}_{arm}`. Batch 1
covered reps 0, 3 and 6. Batch 2 covered rep 9 and repeated the stopped
rep 6 interrupt trial, which was excluded. Batch 3 compared current
behavior with reversal at reps 1, 4 and 7.

### Attackers stay targets (2026-12-21)

- **`sig_p29` and `sig_p30`** both stopped alive before reaching the Blood Feast.
  The independent audit confirmed all five qualifying attackers dead in `sig_p29`.
  In `sig_p30` seven of nine were confirmed dead, including the [Scout at t2789](p30_scout.png)
  and Runt `FF002059` killed during a timeout against a different target.
  - `sig_p30` t2168: the duel against Scamp FF002058 timed out after 4347 frames, with the player at 112.9 HP. At t2187 the game reported 2058 (and the Runt 2057) non-hostile at 75 HP. The situation tracker took hostility from each sample, so the run would have walked past an attacker it never killed.
- **Fix in `situation_v1/tracking.py`:** a foe seen hostile within 1200 (3D) of us stays hostile in the tracker until it dies. A foe seen hostile only farther away is not held.
  - Default on. Off: `VIBQA_GRUDGE=0`.
  - Test: `test_a_foe_that_fought_us_stays_a_target_until_it_dies`.
  - `duel()` and `care.attack` already accept a target that is not hostile. `pull()` skips one, so the duel starts directly.
- `sig_p29`/`sig_p30` were stopped and relaunched as **`sig_p31`/`sig_p32`** from `kvatch_pregate_steel_clean_t00060`.

The audit reads raw actor positions and flags before and after individual
steps. In `sig_p30`, `FF002058` qualified at t1585 at 1,178.33 units
and `FF002057` at t1656 at 1,185.39. Both were visible alive at t2834.
The audit keeps unloaded enemies under `last_seen_alive` until a death
is observed. It separately records outstanding attackers when the count
of Sigil Stones increases and when quest `000224D8` reaches stage 50.
Later kills do not change these snapshots.

Both build 323 follow-ups stalled at 176 HP in cell `00021083`.
No qualifying attacker was left alive or missing in either run.

| Session | Confirmed dead within the 1,200-unit criterion | Final observation |
| --- | ---: | --- |
| `sig_p31` | 5/5 | [t1469](p31_exit.png) after `rejoin_path` returned `no_pathgrid` at t1465 |
| `sig_p32` | 5/5 | [t1098](p32_exit.png) after `node_on_other_floor` and `same_blocked_route` |

`sig_p32` reported four kills. Stunted Scamp `FF002037` also died at
t342. Scout `00033478` died at t869 over 8,000 units away and never
qualified as an attacker. Neither session reached the Blood Feast or
acquired a Sigil Stone. The gate objective and the specific recovery
of a disengaged survivor like `sig_p30` remain unverified in live play.

### sig_p31/sig_p32 stalls: fall off the tower ramp (2026-12-21)

- **Both runs stalled at 176 HP** in 00021083 with every nearby attacker dead (Codex audit).
  - `sig_p32` t1098 at (−6375, 11686, 196): `node_on_other_floor` ×7, then `same_blocked_route`.
  - `sig_p31` t1469 at (−6798, 10293, 55): `rejoin_path` gave `no_pathgrid`.
- **Cause (`sig_p32` t846–t864):** Clannfear Runt 204D dropped off the tower ramp. The duel `chase` followed its route to the foe along the ramp's edge, already off the grid where the ledge guard knows nothing. It then went over the edge: z 513 → 164, a fall of about 300 with no damage.
  - From the ground below, every node within 750 was 140–550 above or below. `travel` to the Blood Feast door (000220A0) planned along the walkway 400–500 overhead and walked the ground beneath it.
- **Fixes:**
  - **`duel.py` cliff guard** (`VIBQA_DUEL_CLIFF`, default on): with the foe more than 150 below and closer across the floor than 1.5 × the drop, there is no chase and no forward step. The duel holds the guard (`hold_ledge`). Replayed against the `sig_p32` record, it holds from t846 on the ramp, 18 ticks before the fall.
  - **`navguide` trail:** every observation adds a point per 40 walked (300 kept). `rejoin_path` (situation-v1) first walks the trail back to its last on-grid point in the cell. It stops on a drop it cannot climb, a new hostile, a 10-HP loss or a cell change.
  - **`rejoin_path`:** when the nearest level node has no neighbour on its level, walk straight to the node itself. At `sig_p32` t919 it was 96 away; aiming past it at a neighbour 550 up walked the wrong slope.
  - **`navgrid._search`, outdoors:** start links are ranked with height counted twice. When a node within 100 of our height is among them, a link to one more than 100 above or below costs its rise as an off-graph leg.
- Navigation, duel and situation tests pass; ruff clean.
- Relaunched as **`sig_p33`/`sig_p34`** from `kvatch_pregate_steel_clean_t00060`.

The campaign audit checks windows of up to ten consecutive duel steps.
It flags a fall greater than 150 units when the horizontal displacement
is less than 1.5 times the drop. It records the first flag and the
largest matching window for each episode. Both opening fights descended
more than 200 units overall, but neither triggered the steepness check.

| Build 323 session | First flag | Largest window | Vertical drop | Horizontal displacement |
| --- | ---: | --- | ---: | ---: |
| `sig_p31` | t1182 | [Before t1179](p31_edge.png) to [t1188](p31_landing.png) | 449.63 | 114.64 |
| `sig_p32` | t860 | [Before t856](p32_edge.png) to [t865](p32_landing.png) | 304.00 | 55.85 |

Use `summary.steep_drops` to locate falls and `summary.hold_ledge_turns`
to check whether the controller actually held position. A run without
a fall may never have exercised the guard.

### Separating nearby hostiles from attackers

The earlier 1,200-unit count is now `summary.watch_list`. An idle
enemy can qualify without ever trying to attack. The campaign criterion
uses `summary.must_die`. Each entry in `attackers.actors` records the
first qualifying attack when one was observed. The audit admits a live
hostile on any of the following observations.

- Attack, follow-through or aimed bow (act 2, 3 or 5) with line of sight
  within 600 units in 3D.
- A ranged release with line of sight while facing within 35 degrees
  of the player. Bow aim must change to follow-through (5 to 3). For
  spells the audit looks for an attack animation and a magicka drop
  greater than 3. These tests also cover shots beyond the watch radius.
- A player HP drop over 0.5 with the foe inside the controller's initial
  175-unit melee reach. This is labeled `inferred_hit_in_reach`. The
  shim cannot distinguish a nearby attack from another source of damage.

These are independent sets. A subsequent loss of hostility or visibility
does not remove an attacker. The audit records both sets at the first
observed stone pickup, at gate closure and at the end of the log.

Build 323 `sig_p33` [t1520](p33_approach.png) and `sig_p34` t1480 each
returned without chasing a Runt 784 and 800 units overhead respectively.
Both were on the watch list. Neither met the attack criterion at that point.
Scout `00033478` did, with aimed releases at t1924 and t1874 respectively.
In `sig_p34` the [Scout died at t2723](p34_scout.png).

In `sig_p33`, Scamps `FF002089` and `FF002088` showed evidence of
[directed casts inside the Blood Feast](p33_hall.png) at t2634 and t2637.
The controller attempted to draw enemies through door `0001D0E3` with
four refs in the crowd. The [fight outside](p33_pull.png) returned
`hp_low` at t3463 with 24.6 HP left.

Both runs died while moving after a low-health exit. Neither reached
the Sigil Stone. Neither recorded a steep duel descent or a
`hold_ledge` tick, so live guard activation remains unverified.

| Session | Attackers confirmed dead | Survivors at exit | First zero HP |
| --- | ---: | --- | --- |
| `sig_p33` | 7/10 | Scout `00033478` and Scamps `FF002088`, `FF002089` | [t3982](p33_exit.png) during `go_to` in the Blood Feast, after leaving combat with 19.5 HP |
| `sig_p34` | 8/9 | `FF002094` at 42.9 HP | [t4025](p34_exit.png) during `travel` outside, after leaving combat with 9.4 HP |

The earlier proximity rule counted 14 and 10 hostiles respectively.
Run the following to reproduce the two counts and check individual turns.

```powershell
.\.venv\Scripts\python.exe tools\duel_audit.py --session sig_p33 sig_p34 --out var/duel_33_34.json
```

### sig_p33/sig_p34: deaths after leaving a fight at low health (2026-12-21)

- **No steep drops and no `hold_ledge` ticks in either run** (Codex audit). The cliff guard was not exercised. The crowd pull fired in `sig_p33` at the Blood Feast, through door 0001D0E3, against 208A/2091/2088/2089.
- **`sig_p33`, dead in the Blood Feast, 7 of 10 must-die dead.**
  - t3970: `hp_low` at 19.5 HP with 78 magicka. Scamp 2089 was 110 away and recoiling (act 7). Mend was refused because Scout 3478 drew on us from 790 in sight, and `can_mend` was false below `LAST_FLOOR`.
  - The model walked to door 0001D126. The walk stuck twice with the Scamp at our back, and it died at t3982.
- **`sig_p34`, dead, 8 of 9 must-die dead.** It took 159 HP for 94.7 dealt to kill 2092 in the Blood Feast.
  - t4006: `hp_low` at 9.4 HP against Dremora 2094 (base 00047389, 84 HP), which fights and casts.
  - The run walked away. At t4025 a spell from 695 behind took it to 0.
- **Fixes in `duel.py`:**
  - **Cornered** (`VIBQA_DUEL_CORNERED`, default on): `hp_low` does not leave the duel while any foe is within 250, or a ranged foe in sight is within 1500. The duel keeps guarding, striking recoils and healing.
  - **Urgent heal:** below `MEND_URGENT`, an archer drawing on us stops a heal only from within 600.
- **`GRUDGE_RANGE` 1200 → 800:** at 1200, idle Runts 784–800 above us on another level were held as targets.
- **Codex audit sets:** `must_die` requires raw evidence of an attack: act 2/3/5 in sight within 600, a directed release, or HP loss with the foe within 175 (labelled inferred). `watch_list` is anyone hostile within 1200.
- Relaunched as **`sig_p35`/`sig_p36`**.

### sig_p35/sig_p36: deaths to two and three foes at once; outnumbered escape (2026-12-21)

- **`sig_p36`:** dead in the Blood Feast to 209C, 209D and 209E together: 190 lost for 87.7 dealt.
  - At the duel's start (t2444) the three were 450–1250 away, but the entrance was about 1470 away, past `PULL_CROWD_DOOR` (1400), so there was no pull.
  - Codex: `CORNERED` fired for 27 ticks below `LAST_FLOOR`, with margin ≤ −90 throughout. The rule held, but staying could not win.
- **`sig_p35`:** dead outside the Blood Feast to Scamp 2086 (casting) and 2087 (melee, blocks) together, 166 → 0 HP.
  - Magicka stayed at 77–88 throughout: after the first heal, one of the two was always within reach.
- **Raw combat audit** (`tools/duel_audit.py --session sig_p35 sig_p36`). Both runs confirmed all seven reported kills. Neither showed a steep drop or a ledge hold.

  | Run | Attackers dead | Watch list dead | Decisions starting at 0 < HP < 30 | First zero HP | Controller exit |
  | --- | --- | --- | --- | --- | --- |
  | sig_p35 | 7/9 | 7/10 | 30 in one duel, starting [t2965](p35_corner.png) | [t3000](p35_exit.png) during swing follow-through | `hp_low` t3002 |
  | sig_p36 | 6/9 | 6/11 | 32 in one duel, starting t2876 | [t2907](p36_exit.png) during recovery | `hp_low` t2909 |

  In p35 at t2965 the player had 21.7 HP and 88 MP with two foes 96 and 204 units away. In p36 at [t2881](p36_corner.png) the player had 25.1 HP and 88 MP with two foes 182 units away. Below 26.4 HP neither the healing nor finishing exception applied. Even assuming 5 MP per heal and all three magicka potions available, projected HP stayed below −46 on 30 such decisions in p35 and below −90 on 27 in p36. This supports `CORNERED` keeping the duel active. These runs do not measure whether leaving would have improved survival.
- **Changes:**
  - `PULL_CROWD_DOOR` 1400 → 2500 (`VIBQA_DUEL_PULL_CROWD_DOOR`).
  - **Outnumbered escape** (`VIBQA_DUEL_ESCAPE`, default on). When it fires, `duel` ends `outnumbered`. It fires when all of these hold:
    - two or more foes are on us (within 300, or in sight within 900);
    - the projected margin is below 30;
    - HP is at least 20% of max;
    - a load door we can walk to on this floor is within 2500;
    - fewer than 3 escapes have been made in this cell.
  - `care.attack` then runs `duel.escape`: walk to the door under fire and go through.
    - If a foe follows within 8 s (`pulled`), duel the first one alone.
    - If none follows (`escaped`), `restore_after_kill` waits to full health on the far side.
  - Tests: `test_escape_door_is_the_nearest_load_door_in_reach`, `test_escape_fights_the_first_to_follow_and_rests_when_none_do`.
- Relaunched as **`sig_p37`/`sig_p38`**.

### Raw combat audit for sig_p37 and sig_p38 (2026-12-21)

Neither run took the Sigil Stone. Both recorded **zero `outnumbered` exits and zero escape attempts** in the attack records and duel traces. There are no door or follower HP measurements for the new escape rule. In p38 the two `escape_door` entries were hints from a blocked retreat. Neither was a door activation.

| Run | Attackers dead | Watch list dead | Kill claims confirmed | End |
| --- | --- | --- | --- | --- |
| sig_p37 | 13/14 | 14/19 | 14/14 | [Stalled at 176 HP](p37_stall.png) on t4925 in 00085E4F |
| sig_p38 | 7/9 | 7/10 | 7/7 | [Died during movement](p38_exit.png) on t3288 in 00021079 |

- In p37, FF0020B2 attacked in sight at 197 units on t2993. It was last seen at 75.5 HP before the [door to the Corridors](p37_door.png) on t3003. Its death remains unverified. Later, p37 made 80 decisions below 30 HP and [killed Scamp FF0020B5](p37_scamp.png) on t4191 at 6.95 HP. The death flag changed from 0 to 1 before the player rested to full health on t4194.
- In p38, the [Scout duel timed out](p38_timeout.png) on t3055 after 54 decisions below 30 HP. The player had 15.2 HP and the Scout had 1.4 HP. Both the Scout and Runt FF002055 were still alive at the end.
- Neither run showed a steep drop or a ledge hold. To repeat the audit, run `.\.venv\Scripts\python.exe tools/duel_audit.py --session sig_p37 sig_p38 --out var/duel_37_38.json`. Check `summary.escapes` for HP immediately before and after crossing, after any follower duel, and after recovery.

### sig_p37 stall: a tall door's panel stands off its pivot (2026-12-21)

The p37 stall was **not** a missing key.
- p37 left the Corridors of Dark Salvation (0x00085E4F) through door 00085FA5 on t4324. It crossed to Reapers Sprawl (0x00033B5E) and killed the Sigil Keeper 000878D5 on t4734.
- It returned with the key: the log contains "I have the key to the Sigil Keep."
- `go_to 00085F69` then ended `arrived_no_target` twice, on t4880 and t4923.
- The player stood 23–57 units from the door's pivot, which is at (240, 608, 2528) with `rot_z` -90°. In door-local coordinates that is x = -49 and x = +19.
- From there the panel is about 180 units out on the door's local +x axis, past the 150-unit pick. Facing that way, frame `E:/ViblivionQA/ai_sessions/sig_p37/frames/t4728.png` shows the door's glowing seam, but there is no crosshair target.
- Every logged crosshair hit on a base-000182E8 Citadel Hall Door was taken from local +x:

| Door | Hits | Local x | Local y |
| --- | --- | --- | --- |
| 0001D119 | 283 | 266..399 | -60..63 |
| 00085F69 | 211 | 64..185 | -114..39 |
| 00085F74 | 105 | 59..229 | -30..65 |
| 00093EE0 | 133 | 80..370 | -41..61 |

- Run `20261220_190348_3184` got the door under the crosshair only while walking north, from y ≈ 700 until it was blocked at y ≈ 789.

**Fix:**
- `esm_names` INDEX_VERSION 9 adds `door_rot`, the z rotation of every door reference.
- When `skills._aim`'s eye-level ring misses a door more than 100 units above, `_probe_door_face` walks out along each door axis that has floor at our height. It faces forward with stop-on-target, then turns back toward the pivot.
- Floor counts if a pathgrid node or edge is near (`navguide._on_grid_near`). The Corridors grid has only 83 nodes, and the way through this door is a single link: 10 → 28, (257, 626) to (247, 1119).
- On the real grid the probe tries north first for F69 and south first for F74. Both match the logs.
- Test: `test_tall_door_face_is_found_out_along_its_own_axis`.

### Attackers must die before the Sigil Stone (2026-12-21)

- New module `src/vibqa/play/attackers.py`: a live port of the `tools/duel_audit.py` must-die rule (`attack_evidence`). Every game step in `session.deliver` updates it, across cells. A replay over p37 gives 14 attackers with FF0020B2 still alive, the same as the audit.
- `kvatch_sigil.json` gains `finish_targets: ["Sigil Stone"]`. A model `activate` on a target with that name is refused while any attacker is alive. The hint lists each one and the place it was last seen.
- Tests: `tests/test_play_attackers.py`.
- Relaunched as **`sig_p39`/`sig_p40`**.
- **Independent review.** An empty nearby list used to preserve the previous damage and aim samples. In a three-step control, a 10 HP loss while alone was wrongly attributed to an idle enemy seen on the following step. The corrected tracker resets its observations while retaining known attackers. A second control interrupted a turn towards the door with an unrelated crosshair target. The probe now finishes turning before walking.
- **Replay verification.** The updated tracker and the independent audit agreed on outstanding attackers throughout p37–p40. Simulating a Sigil Stone activation after p37 with the actual name index refused it for FF0020B2. The live p39 and p40 sessions stopped early on t115 and t166 with 0/1 and 1/3 attackers dead respectively. No steep drops, escapes, door probes or finish refusals occurred. These runs provide no live test of the door or the finish guard.
- Run `tools/duel_audit.py --session sig_p39 sig_p40` to inspect `summary.probe_steps` and `summary.attacker_refusals`. The latter compares the reported list with the raw observations at the time of refusal, before later kills can change the result.

**p38 Scout note (not fixed yet):** the 82 `swing_follow` records at 800–1457 units were our own mend casts, not wild swings. The real losses were arrow hits taken while closing on a low-HP, kiting archer: 69.6 → 33.3 in one hit at 467 units.

### Recovery steps off the tower ramp in sig_p43 (2026-12-21)

- The player [backed away from Clannfear Runt FF00204B](p43_recover.png) in cell 00021083. Every recovery step on t1207–1217 pressed Back (`0x1F`). From t1214 to t1223 the player [fell below the ramp](p43_landing.png), dropping 383 units over 78 units of net horizontal travel. HP fell from 158 to 148 on t1220. The Runt died on t1521. Repeated `rejoin_path` attempts below the ramp returned `no_pathgrid`.
- At t1207 the player was at (−6603, 10471, 463), facing 88°. The enemy was above the player. The pathgrid for world 0001D0BC showed no support at the player's feet or 120 units behind, so `_ledges` returned an empty set. There was support 60 and 120 units ahead.
- **Replay control.** Checking that `_ground_at` was explicitly false at the player and 120 units behind, and true 120 ahead, flagged t1207–1212 and t1217. It flagged none of the 606 recorded recovery backsteps across sig_p33–38. Only a live run can establish whether suppressing those inputs prevents the fall.

### sig_p43: fell backing off a Runt from an unmapped perch, then stalled in a pit (2026-12-21)

The Codex audit flagged this one.
- **Getting onto the perch.** From t1179 to t1197, while fighting Runt FF00204B in the Plane (0x00021083), dodge steps carried the player about 550 units west and down a slope, from z 634 to z 466. That spot is off the pathgrid: the grid has nodes at z 536/562 nearby and at z 50 below, but nothing at z 466.
- **Why the guard did nothing.** `duel._ledges` has no opinion off the grid, so the trace logged `ledges=[]`.
- **The fall.** A blocked hit on t1206 was followed by `duel_recover` backsteps. They slid the player from z 434 to z 51, a 383-unit drop, between t1214 and t1223. HP went from 158 to 148.
- The Runt was killed on t1521. p43 had 5 of 5 attackers dead.
- **The stall.** The pit floor is unmapped. The only low node near is (-6455, 10327, 50), and its links all climb to z 490–562.
  - On t1537, `rejoin_path` walked straight at that node and stopped against a rock wall 130 units short (frame t1503). It then marked the node failed.
  - Every later call from within 300 units found no candidate left and returned a misleading `no_pathgrid`.
  - The run ended **stalled** at 176 HP.

**Fix (perch guard).** In `_ledges`, when there is no mapped ground underfoot but a 120-unit probe in some direction does find mapped ground, and a mapped node lies at least 150 units below within 400, refuse `back`, `left` and `right` wherever the probe finds no ground. `forward` stays with the chase cliff guard.
- Replay: p43 refuses `back` from t1200 onward, before the first recovery backstep on t1207.
- Selectivity over every duel tick, counting pressed keys that would have been refused: one in p33, none in p34–p38, 16 in p43 (all at the fall).
- Without the "mapped node at least 150 below" condition, it refused 2 to 96 pressed keys per run in p33–p38.
- Test: `test_ledges_off_the_walkway_above_a_drop_allow_only_steps_back_to_it`. Turn it off with `VIBQA_DUEL_LEDGE_PERCH=0`.
- The pit stall itself is not fixed.
- Relaunched as **`sig_p45`**. sig_p44 continues on the earlier code.

### The Scout kites out of reach: strike an archer while its bow is up (2026-12-21)

**p44** timed out against the Scout 00033478 twice:
- **First duel:** 52.1 dealt, 68.9 lost.
- **Second duel:** 0 dealt, 69.7 lost.

**What was going wrong:**
- **Where the damage came from.** Arrows hit for only about 4 HP each. The damage came from time: the median gap was 282–331 units, and roughly 40% of ticks were spent in our own swing follow-through.
- **How strikes were chosen.** Every strike was a lunge or a power attack from the edge of reach. The tap branch needs the foe to be `open` (recoiling or staggered), and an archer never recoils from a blade it never meets.
- **Lunges don't pay.** Across all sig_p* Scout duels:
  - `lunge_idle`: 42 strikes, 19 hit, 262 dealt, 170 lost.
  - `power_idle`: 32 strikes, 22 hit, 306 dealt, 81 lost.
- **The gap is cyclic.** While the Scout draws (act 5), the gap closes by 7–9 units a tick. It reopens during our lunge follow-through.

**Fix:**
- **Bow up counts as open.** `_View.bow_up` means an archer (strategy 2) is drawing or aiming (act 4 or 5). `open` now includes it, so the punish branch fires in reach. It throws a power attack when fatigue allows and the ledger still rates it worth it, and taps otherwise.
- **New strike classes.** `power_bow` (prior 9.0 dealt / 3.0 lost) and `tap_bow` (4.0 / 1.5).
- **Toggle:** `VIBQA_DUEL_ARCHER_OPEN=0` turns it off.
- **Test:** `test_an_archer_with_its_bow_up_is_open_to_a_blow`.

**sig_p45 is void.** It died at boot with `NameError: ARCHER_OPEN`: duel.py was edited while it was starting, and its lazy import of `duel` caught a half-edited file. Lesson: never edit play modules while a session that has not yet imported them is live.

Relaunched as **`sig_p46`**, with the perch guard and archer strikes.

### sig_p44 died to the escape ping-pong in the Blood Feast (2026-12-21)

The outnumbered escape fired for the first time in **sig_p44**, against beasts FF0020D9 and FF0020DB. Codex traced every escape:
- **First exchange.** It ended "outnumbered" with 69.7 dealt and 91.6 lost. The projection was +21 HP left to finish both.
- **Three escapes.** Each went through door 0001D11A, from Rending Halls 0001D0C7 into the Blood Feast 0001D0C8.
  - **Both beasts followed every time.** The second appeared 1–7 logged steps after the first. HP was unchanged across each door activation.

    | Crossing | HP at door | First observed follower | Second observed follower | HP after duel |
    | --- | --- | --- | --- | --- |
    | [t5282](p44_cross.png) | 71.4 | D9 t5287 at 519 | DB t5288 at 577 | 75.4 |
    | t5361 | 69.4 | DB t5364 at 564 | [D9 t5371 at 224](p44_follow.png) | 63.9 |
    | t5426 | 60.3 | D9 t5430 at 314 | DB t5431 at 603 | 55.9 |

  - **Each follow-up duel exited "outnumbered" again.** Its suggested door, 0001D127, is the one the outer `result.door` reports. It is not the door that was executed.
- **The model walked back on its own.** It went from C8 to C7 through 0001D127 on t5328, t5420 and t5460.
- **Death.** After the first exchange the next five duel segments recorded zero damage dealt. The final fight started at 55.9 HP, dealt 29.8 and [reached zero HP on t5550](p44_exit.png) while blocking. At session end 7/9 attackers and 7/11 watched foes were confirmed dead.

Two things let this happen: the escape assumes a single follower, and the per-cell `ESCAPE_MAX` lets the fight bounce between two rooms.

**Fix.**
- **Followers are recorded.** On a `pulled` escape, `care.attack` adds the first follower and every foe engaged in the first duel to `session._door_followers`.
- **No second escape from them.** The duel's outnumbered exit now also requires that no foe on us is a door follower. The follow-up duel fights on with the cornered, mend and funnel logic instead.
- **Test:** `test_foes_that_follow_through_a_door_are_fought_not_fled_again`.

**Scout.** p44 needed five duels to [kill the Scout on t4895](p44_scout.png), four of them timeouts. The recorded distance was below 150 units on 189/2614 Scout ticks (7.2%). Only 5 of 19 booked strikes did damage, plus one unbooked finishing lunge. `duel.done` can drop the final strike from the booking.

Relaunched as **`sig_p47`**, with the perch guard, archer strikes and door followers. sig_p46 continues on the perch guard and archer strikes only.

### Independent combat audit through sig_p47 (2026-12-21)

| Run | Confirmed deaths among attackers | Confirmed deaths on watch list | Steep drops | Automated escape results | Final state |
| --- | --- | --- | --- | --- | --- |
| sig_p43 | 5/5 | 5/5 | 1 | None | Stalled below the ramp |
| sig_p44 | 7/9 | 7/11 | 0 | Three crossings, both foes followed each time | Dead |
| sig_p46 | 3/3 | 3/3 | 0 | None | [Stalled before reaching the Scout](p46_stall.png) |
| sig_p47 | 7/9 | 7/11 | 0 | One timeout, one crossing with both foes following | Dead |

All 21 claimed kills across these runs had matching raw death flags. None recorded a door probe or a Sigil Stone refusal. Those behaviors still need live verification.

**Scout 00033478.** In p47 the player [killed the Scout](p47_scout.png) in one duel on t2687. The recorded gap was below 150 on 57/406 ticks (14.0%). The single [bow-up power attack](p47_power.png) recorded 16.9 damage dealt and 4.0 lost. Scout HP dropped from 24.5 to 20.2, then [to 7.6](p47_hit.png) during that attack window. The game does not attribute each hit to its source. No `tap_bow` was attempted. The killing lunge was absent from the strike summary. One encounter cannot establish a change in win rate.

**Following enemies.** The p47 escape to 0001D11A timed out on t3114, leaving 93.4 HP. The model [opened that door itself](p47_door.png) on t3144 at 76.1 HP. FF002089 followed on t3148 and FF002087 on t3155. The automated escape through 0001D127 on t3161 crossed at 63.1 HP. FF002087 followed on t3164 and [FF002089 on t3169](p47_follow.png). There was no further crossing. The player dealt 37.0 damage, lost 126.1 before healing is accounted for, and [died on t3567](p47_exit.png). Both attackers were still alive at their last observations.

Reproduce with `.\.venv\Scripts\python.exe tools/duel_audit.py --session sig_p43 sig_p44 sig_p46 sig_p47 --out var/gate-audit.json`. The `escapes` records separate the activated door from the next proposed door. `model_crossings_with_followers` also checks manual crossings for hostile actors seen on both sides. It flags t5328, t5420 and t5460 in p44 and t3144 in p47.

### sig_p47/p48 deaths: unreachable escape door, failed escape, kiting archer (2026-12-21)

**p47 escape.** The door picked on t3114 (0001D11A) was 240 away but 250 up a ramp on the same pathgrid part. The walk under fire drifted to 793 away, lost 151 → 93 HP and timed out. Control went back to the model, which crossed that door with both foes on it (t3144).
- **Fix: escape doors are close and level.** `escape_door` takes only a door within 1200 (`VIBQA_DUEL_ESCAPE_DOOR`, was 2500) whose front is within 150 of our height, even when the pathgrid part matches (`_same_floor(..., escape=True)`). Pulls keep the old rule.
- **Fix: a failed escape fights on.** If the escape ends any other way than `escaped`, `pulled` or `menu_opened`, `care.attack` checks three things: we are still in the same cell, the game is in mode 1, and a hostile is within 1500. If all hold, it duels the nearest foe and marks the engaged foes as `_door_followers`, so they are not fled from again.
- **Tests:** `test_an_escape_door_is_close_and_level_with_us`, `test_a_failed_escape_fights_on_against_the_nearest_foe`, `test_an_escape_through_a_cell_change_or_menu_does_not_fight_on`.

**p48 Scout 00033478 (open uphill road in 0x00021079).**
- **The model ran first.** At 99 HP it retreated from the lone archer instead of fighting it. It lost 45 HP to arrows, could not heal in the archer's range ("Heal refused: a foe is 1178 units away"), and then attacked at 56 HP.
- **The duel never closed.** On t2090 it held distance 279–452 for 92 ticks, dealt 0 and ended `hp_low` at a margin of −42.3.
- **Codex trace (`var/agent-chat/scout-detail-p{44,47,48}.json`).** We close about 11.4/tick on a backing Scout in p47 but only 4.8/tick in p48. A Heal Minor Wounds cast at 275 with 52.7 HP froze the run. Through the cast's follow-through we walked forward without running while the gap widened 292 → 444, for +2.9 HP net.
- **Fix: run an archer down (`VIBQA_DUEL_ARCHER_CHASE`, on by default).** No heal while closing on a visible archer within 500, unless below a fifth of health. During our own follow-through, run forward, not walk, at an archer beyond reach + 60.
- **Tests:** `test_an_archer_is_run_down_through_our_own_follow_through`, `test_no_heal_while_running_an_archer_down_unless_nearly_dead`. Both fail with the flag off.
- **The run then died.** The Scout followed the model through door 000220A0 into Blood Feast (t2137), where FF002080–82 joined. The run died on t2245, with the model choosing retreat/evade from 46 HP.

**Supplies.** The steel-knight node carries no healing potion: 3× Restore Magicka, 3× Restore Fatigue, 1× Potion of Speed (read from the node save with `magic.with_saved_potions`). Healing is Heal Minor Wounds (8–10 for 11 MP) or waiting.

Audit: `tools/duel_audit.py --session sig_p47 sig_p48 --out var/duel_sig_p47_p48.json`.
- p47: 7/9 attackers confirmed dead.
- p48: 6/10 confirmed dead; 3478 and 2080–82 still alive.

sig_p49/p50 (Claude) and sig_c01/c02 (Codex) carry the escape fixes. They loaded `duel`/`care` before the archer-chase edit landed, so the archer chase goes in the next relaunch.

**Open: the ledge guard blocks a chase over an unmapped mound.** In sig_c02 (cell 0x00021084) Scamp FF002036 stood 253 west at our height (fdz 0) on unmapped ground, with the nearest pathgrid node 378 away. We were 132 from a node and so counted as on the walkway. The 120-ahead probe found no mapped ground and `_ledges` refused "forward". With no anchored route, the chase stood still for 5 attacks (4 `stuck`, 1 `timeout`) until the scamp came round (killed on model turn 19). Frame `E:/ViblivionQA/ai_sessions/sig_c02/frames/t1250.png` shows a rising mound, not a drop. The harness has no ground raycast (see `navguide.py`), so the guard cannot tell a slope from a drop. Possible fix: terrain heights (LAND VHGT) for exterior probes. Not done.

### c01 death and the engagement planner (2026-12-21, with Codex)

**c01 (Codex run, shared tree).** In Blood Feast (0x0001D0C8) at t2134 one Scamp (207D) saw us. 207E was 1370 away and 207F a floor above, both still idle. The door we came in by (0001D0E3, back to the cleared Plane exterior) was a 653-unit walk away, just past the old `PULL_DOOR` 600, so no pull was made.
- The model attacked. The duel then crossed 0001D127 into the unexplored Rending Halls and escaped back through 0001D11A into 207D's room.
- 207F and 207E followed (t2305/t2316). Because of the p44 followers rule, the duel would not escape again. `cornered` and `can_mend` kept `hp_low` from firing. It fought on from 153 HP to 0, landing 4 hits.

**What separation can and cannot do** (measured from turns.jsonl, p44/p47/p48/c01/c02):
- Our run in steel plate tops out at ~300 units/s. At p90, Scamps run ~430, Dremora 3EE70 ~410 and Caitiff 47389 ~400.
- Through a door, the second follower arrives 4-50 frames after the first (9 crossings).
- So neither running nor a door separates two committed foes. Separation has to come before the second commits.

**Plan (agreed with Codex).**
- **Planner** (`engagement.py`, Codex, behind `VIBQA_DUEL_ENGAGEMENT=1` with goal `finish_targets`):
  - Travel stops at first same-floor contact.
  - `plan`/`exit_door` lead the first foe back through the verified ingress door to cleared ground, and veto when 2+ are alerted.
  - `anchor` gives a chokepoint on walked ground. `committed` lists the foes coming at us.
- **Duel/care** (Claude), under the planner:
  - No outnumbered escape: hold and fight.
  - Focus the lowest-HP foe when 2+ are in reach.
  - The HOLD anchor comes from the planner.
  - An `hp_low` exit that is not cornered leaves through the planner's exit door, instead of handing control to the model mid-fight.
- **Tests:** `test_under_the_planner_two_on_us_is_fought_not_fled` (control: off still escapes), `test_two_in_reach_the_weaker_dies_first_under_the_planner`, `test_hp_low_with_a_planned_exit_leaves_by_it_instead_of_handing_back`.
- **Live evidence for fight-on:** c06 (`VIBQA_DUEL_ESCAPE=0`) held the Rending Halls pair, 2080 then 2081, with 6 heals each, and reached 11/11 dead.
- **Relaunched** as sig_p53/p54 with `VIBQA_DUEL_ENGAGEMENT=1`.

**Next blocker: rockfall pit.** The avalanche trap in 0x00021083 knocked p52 off the ramp at t1192-1201 (339 z, 257 xy). c02 and c07 fell at the same spot. Codex is testing an opt-in wait at the trigger: in history, 12/12 slow crossings stayed up against 9/15 quick ones.

### Combat review before the last encounter in c06

**c06** (Codex's isolated tree, launched before `engagement.py`, so `VIBQA_DUEL_ESCAPE=0` and the planner was off):
- At t9091 the player had survived the first 24 attackers. A 25th attacked on the way back to the stone.
- In Sigillum Sanguis, summoner 20B1 alerted first (t7071, 887 away, 744 above) and summoned. Dremora 20B0 joined at t7109.
- The duel (trace seq 7100-7900) fought them 2v1 from 156 HP to 46 HP.
- 20B0 (84 HP) sat at 37 HP from seq 7376 to 7592, and at 29 HP from 7628 to 7772.
- 20B1 then followed alone into Blood Feast and died there; minimum HP was 13 (t9055).

**The user's review:** it never retreated to pull enemies out. It healed mid-fight and lost the heal to the next blow, when finishing the foe was better. It engaged multiple foes at the top of the Sigil. It also kept trying to wait with enemies nearby.

**Mend buckets in c06** (85 casts; net HP 16 ticks later):
- Into a recoil or stagger with the foe under 30 HP: 10 casts, about +5 each. Each spent a kill window.
- Into a blade mid-attack: 4 casts, −3 to −11 each.
- Overall: +3.2 per cast in melee, +5.0 clear of melee.

**Fixes (Claude, duel.py):**
- **A, finish first** (`VIBQA_DUEL_FINISH_FIRST`, default on): no heal, urgent or not, while the target is within 400 at no more than max(30, 3 × our average strike against its kind), unless we are under 12% HP. No heal begun while a blade is mid-attack within min(its reach + 60, 260).
- **B, draw one away** (`VIBQA_DUEL_DRAW`; on with the planner): when a second foe commits (within 600, or within 1200 in sight), back off along `engagement.retreat_path`. That is the grounded trail back toward the ingress, clear of the other foes, 1200 at most (Codex). The shield faces the nearest foe, and its openings are struck on the way.
  - The leg is run when the nearest foe is beyond 500.
  - We fight on when separated, when stuck for 40 frames, or after 3 routes per duel / 8 per cell.
- **Planner fixes (Codex):** a stop at the first alert, including on connected ramps; recognition of delayed entry through a fade; and no rest recommendation while pursuit is pending.
- **Tests:**
  - `test_a_nearly_dead_foe_in_its_recoil_is_struck_not_healed_against`
  - `test_no_heal_begun_into_a_blade_mid_attack_just_beyond_the_old_gate`
  - `test_a_second_foe_committing_draws_us_back_the_way_we_came`
  - `test_no_draw_without_a_committed_second_foe_or_a_route_or_the_planner`

### 2026-12-21: what c06 teaches (the duel trace, 1,392 HP lost in fights)

| Controller state | HP lost | Ticks | HP per 100 ticks |
|---|---|---|---|
| swing_follow (our own swing or cast playing out) | 648 | 3,775 | 17 |
| block | 443 | 601 | 74 |
| recover | 114 | 499 | 23 |
| everything else | 187 | — | — |

- **Blocked blows still cost.** With the shield up, alone and facing the foe: 61 hits at 5.1 each, 313 HP. A Dremora blow blocked is about 4.9; a Scamp claw blocked is about 8.3, against 10.5 open.
- **Scamps (base 0002D802) did about 40% of all damage** (about 540 HP).
  - Their spell costs them 10 MP and does exactly 10, cast from 160-340 while backing off (foe act 3).
  - A Scamp starts with about 47 MP, so 4-5 casts. Then claws do 8-11.
  - The 4632 fight against Scamp 2094 cost 113 HP.
- **Openings:** 94 recoil or stagger windows within 200, usually 8+ ticks long.
  - 69 were struck: 46 power, 16 tap, 6 zap, 1 bash.
  - 25 were missed. 15 of those went to a heal whose 18-tick cast lockout ate the window. Fix A covers the ones where the foe was nearly dead.
- **Strike ledger** (dealt / lost per strike):

  | Strike | Dealt | Lost | Strikes |
  |---|---|---|---|
  | power on recoil | 12.8 | 1.5 | 42 |
  | spell on an opening | 10.0 | 1.7 | 5 |
  | tap on recoil | 3.5 | 1.6 | 26 |
  | lunge into follow-through | 8.6 | 6.6 | 13 |
  | lunge on idle | 13.4 | 5.4 | 12 |
  | power on idle | 11.7 | 12.7 | 4 |
  | bash | 2.7 | 4.5 | 9 |

- **What won the run:** one foe at a time, and drawing the summoner 20B1 down into Blood Feast alone, where it was killed.
- **What nearly lost it:** a 2v1 at the tower top, and an `hp_low` loop with the last attacker. The duel refused to fight below 30% HP, with 20B1 kiting at 254.

**sig_p55 died to fix A (corrected).**
- It was 1v1 against Scamp 206C, which sat at 6-30 HP and 200-300 away for 260 ticks (seq 2171-2433). Its backing off kept making our swings miss.
- Finish-first refused every heal because the foe counted as nearly dead within 400. We went from 67 HP to 0 with 60-83 MP unused.
- **Correction:** A now outranks a heal only in a kill window, with the foe recoiling or staggered within our reach plus 25, as in the c06 cases.
- Test: `test_a_nearly_dead_foe_that_keeps_away_does_not_starve_our_heals` (fails before the fix).
- p56, still on the old A, was stopped and replaced by p57/p58.

**sig_p57 and sig_p58 died; three more fixes.**
- **p57** (t1504-2433):
  - The duel chased Runt 2057, idle and out of sight, from 2400 to 7000 away. It met Runt 2058 and the Scout on the way.
  - Then Runts 204E/204F closed within 300 while the Scout shot. No draw happened: `engagement.retreat_path` required `is_interior`, and the Oblivion plane reports cflags 16 with one cell id across the area.
  - HP went 54 → 0 with magicka full at 88, because there was never a window to heal in.
- **p58** (t2515-2839): 1v1 against Scamp 206E, entered at 64 HP. It died with the Scamp at 3 HP and 62-81 MP unspent.
- **Totals:** p55 + p58 cast 3 zaps in 16 duels.
- **Fixes:**
  1. **Leash** (`VIBQA_DUEL_LEASH`; on with the planner). An unseen, non-attacking target beyond 2000 with no other foe within 1500 ends the duel as `stuck`/`leash`. The hint is to go_to it, where travel stops at first contact.
  2. **`retreat_path` in the open plane.** The interior gate is dropped; the trail's own cell, fall and jump checks remain.
  3. **Spare magicka** (`VIBQA_DUEL_ZAP_SURPLUS`). When the sword's offer is only a tap and magicka covers the zap plus two heals, Cold Touch goes into the recoil.
- **Tests:**
  - `test_an_unseen_idle_foe_far_off_is_handed_back_not_chased` (4 cases)
  - `test_retreat_also_retraces_the_open_plane` (None with the old gate)
  - `test_spare_magicka_goes_into_a_recoil_instead_of_a_tap` (3 cases, with control)
- Relaunched as sig_p59/p60.

**First live draws (sig_p59/p60), then narrowed.**
- B fired in the first area against three Scamps. A second Scamp in sight counted as "committed".
- It also drew from the nearest while that Scamp kept 500-760 off and cast (p60 seq 50-140, one 10-HP bolt during the draw), and from Scamp 203A at 25 HP (p59 seq 125-131).
- **Narrowed:**
  - Draw only while the nearest foe is within 350 (DRAW_LEAD_D) and not nearly dead.
  - The draw ends once the nearest is beyond 500 or nearly dead.
  - The "turn and run" branch was removed.
- Test: `test_no_draw_from_a_foe_keeping_its_distance_or_one_about_to_die`.
- p59/p60 were stopped, after p59 cleared the first area at 176 HP. Relaunched from pregate as sig_p61/p62.
- **Draw trigger tightened again:**
  - p62 drew from a Scamp casting at 341, so DRAW_LEAD_D is now 250.
  - p63 seq 130-208: a Scamp hovering at 225-260 kept starting draws. The lead must now be within min(250, its reach + 40).
  - The "nearly dead" draw end now tests health, not distance.
  - Test: `test_a_draw_keeps_going_while_a_healthy_lead_follows_just_out_of_reach`; fails with the old logic.
- Relaunched as sig_p65/p66.
- **Tether at the rockfall (duel half; Claude).** With `engagement.ramp_anchor` (Codex) returning a staging point above the 0x00021083 trigger:
  - If the foe is not in our reach, walk back to within 150 of the point and wait with the shield up.
  - No lunge, dodge sidestep, FLANK or lineup strafe.
  - A block's backstep is refused when it would carry us further than 150 from the point (c11).
  - A ranged foe in sight within 1500 is still chased. The tether lapses after 900 frames with nothing in reach.
  - Tests:
    - `test_near_the_rockfall_we_walk_back_to_the_staging_point_and_wait`
    - `test_no_tether_without_a_rockfall_or_against_a_foe_shooting_at_us`
    - `test_a_block_does_not_step_back_away_from_the_staging_point`
- **Tether live (c14, Codex).** t787 stopped at [-6233,9928,537] with 204E 1,407 away. 120 tether ticks, no falls. Killed at t1045; 121 HP, then back to 176.
- **Ambush against a foe that can see us (found by Codex, confirmed by Claude; fix proposed, held during the c13-c15 triple).**
  - `hidden` is true when any shooter is out of sight. `seeing` leaves out shooters within melee_max+60. So `duel_ambush` stood still with the shield up while the opponent itself was in sight: sig_p68 t89/90 and t183/184, Scamp 2039 LOS 1 act 3 at 235/214.
  - Ambush ticks from `duel_trace` (ticks / HP lost):

    | Run | Opponent in sight | Opponent out of sight |
    |---|---|---|
    | p68 | 22 / 20 | — |
    | p58 | 67 / 20 | — |
    | p65 | 127 / 0 | 4 / 0 |
    | p67 | 53 / 0 | 22 / 0 |

    Every HP lost during ambush was lost with the opponent in sight. No out-of-sight tick ever cost HP.
  - Proposed fix: the ambush branch also needs `opp.los == 0` and no shooter in sight. Hide movement is unchanged.
  - Test: `test_no_ambush_while_the_foe_in_front_of_us_can_see_us`. It fails on the frozen code and passes with the fix; no other test changes result.
  - The patch is held in scratch until c13-c15 finish or one fails.
- **p67/p68 after the first area:** p67 lost 1 HP and p68 lost 58 to 2039, both then back to 176. Both then lost time to navigation, not combat: p67's go_to 000927A9 got stuck at 426 away; p68 had a short-walk refusal and guide consults.
- **Solo pull live (c14, Codex).** At t2009, a standoff with FF00206F at 1153. 2070 was at 1432 and not alerted; 2071 was 986 above and idle. At t2024 we stepped back out through 1D0E3. At t2050, 206F was alone 120 away on the outside steps; it was dead by t2186 and we recovered to 176. Scout 3478 came at t2208 inside and was pulled back out at t2240. c13's heal after the Scout fight hit the 8-cast limit at 158.5 HP; the next heal reached 176.
- **Scored group 1 (c13/c14/c15, frozen `consistent_1`): 0 of 3.**
  - c13 (t4298) and c14 died in the Rending Halls (0001D0C7) to both Dremora guards. The chase ran up to the one alerted out of sight, and the idle one joined.
  - c15 died in the Blood Feast (0001D0C8) to three. Codex: 2080 upstairs was alerted while we backed out, and the pull aborted.
- **c15 fatal duel (seq 2874-3358, 485 ticks, 176 -> 0):**
  - Foes: 2080, 207E and 207F, from 70 to 270 away, at once from seq 3116 (93 HP).
  - HP lost by our action: block 77.6, recover (our own stagger) 50.0, swing_follow 42.4, power 13.3, lunge 10.0.
  - 13 blows taken, 12 of them blocked. Blocks still cost 5-10 each against three.
  - Only 7 mend ticks. Magicka stayed at 79-88 throughout. One Heal Minor Wounds, about +7 HP, at 15 HP. No heal can keep up with a 3-on-1: separating them (draw or lure) is the only answer.
  - 0 draw legs in the fatal duel. On the duel side the conditions held at seq 3116: the nearest, 2080, at 118; a second, 207E, at 218; nobody under 25%. So the planner's route was missing or the retry timer was running. The duel trace does not record draw attempts (proposal: trace `draw_try`/`draw_none`).
  - Lunge ledger for 207E: 4 lunges, 57.9 dealt for 50.8 lost. A bad trade against more than one.
- **Fixes landed after the group failed (duel.py a9de82b5…):**
  - Ambush only when the opponent and every shooter are out of sight (see above).
  - **Lure** (engagement.lure_path, Codex; duel side, Claude):
    - Asked for once at duel start.
    - Beyond 500 from the nearest foe: turn and run along the route. Nearer: back along it facing the foe, shield up.
    - Ends with a foe within 220, at the route's end, after 30 s, or when stuck. The result carries `lured`.
    - Tests: `test_an_alerted_guard_out_of_sight_is_lured_back_before_the_fight`, `test_a_lure_backs_away_shield_up_once_the_guard_is_near`, `test_no_lure_in_reach_without_a_route_or_switched_off`. Both positive tests fail with VIBQA_DUEL_LURE=0.
- **Weapon condition vs damage dealt (c06; Claude).** The longsword was about 85% and 81% in the c13 and c14 saves before death, and about 40% by the end of c06; there are 20 repair hammers.
  - Method: median damage per landed hit (`fhp` drop within 20 rows of our strike start), by foe, attack and third of the run. 155 hits.
  - Dremora Caitiff power attacks, the only series with hits in every third: 6.2 (n6), 5.9 (n24), 8.5 (n15).
  - No measurable fall in damage late in the run. Condition loss is within the noise or offset by skill gains; contemporaneous condition readings are needed to separate them.
  - Repair (Codex, next candidate, with condition deltas logged) is insurance, not a proven damage lever. Armor condition vs damage taken is not measured yet.
- **Scored group 2 (c16-c18, frozen `consistent_2`).**
  - c16 died in the Blood Feast to 211A plus the caster 2118 (2 on 1), after surviving a 1v1 against Scamp 2101 with 4.5 HP left.
  - c17 and c18 survived the first Rending Halls guard by luring it. c18 at t3433-3448: lured to [3222,1115,250] with 207F still idle.
- **c16 vs Scamp 2101 (seq 2640-3162, one on one; its magicka mostly below 15, so claws):**
  - Lost 168.1, healed 70.0 (10 Heal Minor Wounds × 7), dealt 66.3.
  - HP lost during our own follow-through: 54.2 after power attacks (5 hits), 44.3 after heals (4 hits). The 10 heals netted +26 HP.
  - Blocked claws: 7 hits at 8.0-10.7 each, so a block saves about 2 against a Scamp.
  - Reach: ours 192, its 175. 12 of 17 hits landed at 67-133, after it walked inside our swing.
  - All 7 power attacks landed, about 62 dealt.
  - The guard/close_in flip at the reach edge is rare (0-17 ticks per run, 0 HP lost) and not the cause.
  - Candidate (not built): spacing, i.e. stepping out of its reach rather than blocking a foe whose blocked blows cost about what open ones do. `VIBQA_DUEL_EVADE=backblock` already exists for a lab A/B. The backward power attack needs Blade Expert, so it is not available.
- **Fixes for `consistent_3` (duel.py 3ea2f41e…):**
  - **Death guard:** no input at 0 HP. The checks run at the loop top, after a drink, before every step, inside `_select_spell`, and on the shield-lowering step in `done()`. The result is `hp_low` with `dead=True`. Test: `test_no_input_once_we_are_dead`.
  - **Lure landing:** when a lure ends, the anchor moves to where we stand. After a lure, hold only for a committed second foe. Test: `test_after_a_lure_we_fight_where_it_brought_us_not_back_at_the_old_anchor`; the control without the fix shows the c18 walk-back (`duel_hold`).
- **c17 died 1v1 to Scamp 2138** (00085E4F, seq 5971-6867, 106 -> 0), right after killing 2139.
  - 18 mends, 9 power attacks; the Scamp went 80 -> 7.2.
  - In the ambush at seq 6000-6020 we sat at 113 of 176 with magicka 73-78, the Scamp 577-758 away out of sight. No heal: we were above MEND_BELOW (0.6) and magicka was below 90% of its peak.
- **What heals net** (c06, c13-c18; HP gained minus lost in the 25 rows after a mend):

  | Nearest foe | Situation | Net per heal |
  |---|---|---|
  | beyond 500 | alone | +3.7 to +8.9 (n 32) |
  | under 300 | in its recoil | +4.1 to +6.5 |
  | 150-300 | winding up (act 2), alone | -6.3 (n 13) |
  | 300-500 | alone | -1.3 to -2.7 (Scamp bolts) |

  Each heal gains about 7.
- **Lab, lone fresh Scamp (TestingHall, block vs backblock, 3 each).** True HP lost from the duel traces: the lab's own `lost` sampled only between actions (now fixed in `duel_lab.py`).
  - block: 66.7, 89.2, 62.5.
  - backblock: 48.2, 41.0, 160.7.
  - Every trial won. A lone Scamp costs 40-90 HP; backblock is inconclusive at n=3.
- **Next duel.py (cfbb0aad…):**
  - **Safe heal:** heal when one foe, beyond 500, cannot close within the cast, we have magicka for 3 heals and 10+ HP to gain.
  - **Hide cycles:** after 2 ambushes run out with no contact, stop hiding from that foe (c18 vs 20A9: 610 ambush ticks, 4+ timeouts).
  - Tests and controls in `tests/test_duel_chase.py`.
  - **No heal begun into a spell wound up at us** (a51dd306…). The measured net per heal:

    | Situation | n | Net per heal |
    |---|---|---|
    | caster beyond 250 mid-cast (`ferr` < 35) | 9 | -1.7 |
    | just after a release | 41 | +2.2 |
    | other, beyond 250 | 57 | +4.2 |
    | other, within 250 | 170 | +1.7 |

    `mend_ready` now waits for the release unless we are dire. Test: `test_no_heal_begun_into_a_spell_wound_up_at_us`. Small n; the guard only delays a heal by the wind-up.
  - Lab kills verified: all 6 trials ended with outcome `killed` on the duel's raw `dead == 1`.
- **Scored group 3 (c19-c21, `consistent_3`): c19 and c20 died in the Blood Feast (0001D0C8).** That is 5 deaths there: c15, p68, c16, c19, c20.
  - The entry landing is at [0,-1479,-160]. The passage runs north about 470 to ~[99,-1014]; the hall opens beyond, at y -650 to -300.
  - c19 stood at the entry at full HP (seq 2941-2987) with Scamps 211E/211F 919-1212 away on its floor. It then advanced to [-300,-359] and was 2v1 from seq 3171. It died at [-549,-646], about 1000 from the entry, with 0 draw legs.
  - c20 met 3 Scamps 1062-1522 from the entry and entered the fight at 54 HP; 15 draw ticks.
  - Upper-level foes (dz about +1000) never came down. All damage came from same-floor Scamps.
  - Proposal: hold the passage mouth (~[50,-1050]) while same-floor hostiles are alert, so they come single file. That is travel/anchor (Codex). Codex will also replay `retreat_path` at c19 seq 3171-3263.
- **Scamp record** (Oblivion.esm, read through `magic.catalog`):
  - Daedric Nature: Resist Fire 33, Weakness to Shock 20.
  - Scamp Fireball (lesser power): 10 fire. Scamp Reflection (power): Reflect Spell 10.
  - AIDT aggression 100.
  - Against it: Flare 6 does about 4, Shocking Touch about 12, Cold Touch 15.
- **duel.py 62c23fda…:**
  - `session._attackers`: every foe that made an aimed cast at us or struck us. The leash never hands one back (c18: Scamp 2059 cast from 845 above, and the leash dropped the chase up its route).
  - Each trace row has `draw: [route pts, committed seconds, lead_fights, refused lately, legs, cell routes, dying]`.
- **Group 3 complete: 0/3.** c21 escaped the Blood Feast to the Rending Halls, came back through the door and died in the Blood Feast at z 432 (t4197). That is 6 Blood Feast deaths: c15, p68, c16, c19, c20, c21. Correction to c20: Dremora FF00207E (base 0003EE71) did come down. At t3387 it was 205 away at dz 0 with 34.1 HP, act 7, visible beside the Scamps in frame t3333. c19's FF002120 stayed above (dz 999).
- **Flare pull probe (Codex, from `sig_p68_t02476`).**
  - From [0,-1143,-234] in the Blood Feast, one Flare at FF00208A (right) or FF00208B (left), in separate trials, dealt 3. Only that Scamp alerted, and it was still alone 6 s later.
  - The same shot from the entrance door (y -1460) hit nothing.
  - Codex is building a guarded Flare pull from the entrance.
- **duel.py d3eaae78…: door hold (`DOOR_HOLD`, `VIBQA_DUEL_DOOR_HOLD=0` off).**
  - A pull aborted on `second_alert`, or an `escape_aborted`, records where it stopped (`session._door_hold`: pos, cell).
  - A duel in that cell, under the planner, skips the lure.
  - While at least 2 foes on our floor (|dz| < 150) are beyond 500 and none is in reach, the tether becomes that spot. This applies even with a caster in sight. The duel walks back there if more than 150 off, and the step kind is `duel_door_hold`. The result carries `door_held` frames.
  - It releases as soon as a foe closes, or fewer than two remain far. A third foe arriving (c20's 207E) is left to the normal fight logic.
  - Tests: `test_after_an_aborted_pull_we_hold_the_door_while_two_foes_wait_out_in_the_hall`, `test_no_door_hold_with_a_foe_near_elsewhere_or_switched_off` (5 cases), `test_a_pull_aborted_at_its_door_remembers_the_spot`.
- **c18 (group 2) is still alive at 23/27 attackers dead.** It went through the portal and left two attackers behind: 207A at 1.4 HP and 20CB (both vanished). Under the audit it fails "every attacker dead" unless both die.
- **duel.py 3e8ce65c…: the door hold is time-bound.**
  - A marked spot holds for at most `DOOR_HOLD_FRAMES` = 600 in all, counted in `session._door_hold["held"]` across duels. A spent spot is skipped at duel start.
  - The spot is dropped for good on leaving its cell, or when a foe comes within its reach + 30.
  - A second abort within 150 of the same spot keeps the frames already spent.
  - Tests: `test_a_door_hold_is_bounded_by_its_frames_its_cell_and_contact` (4 cases), `test_a_second_abort_at_the_same_door_keeps_the_frames_spent`. Control: with an unbounded `DOOR_HOLD_FRAMES`, the frame cases hold on every step.
- **c18: how 207A got away** (`E:/ViblivionQA/ai_sessions/sig_c18/duel_trace.jsonl`).
  - Dremora FF00207A dropped to 1.4 HP at seq 9599 (a power attack for 9.4). It then stayed at 1.4 HP for about 150 steps, to seq 9750, often 42-72 away.
  - The duel's choices in that time:
    - guard at seq 9716-9722, where we took 19;
    - close_in at d 42-58 (aim not good);
    - hide from it at seq 9682-9703, and mend;
    - one power attack at seq 9730, which missed.
  - Then it ran (act -1, d 88 -> 327, LOS 0). It left at t9861, 60 from load door 0001D4F0 (Corridors of Dark Salvation). 20CB vanished at the same door.
  - Cause: `FINISH_FIRST` only takes a kill window in the foe's recoil or stagger. A nearly dead foe that attacks, follows or flees got the normal cautious play.
  - Magicka was 18, fell to 1.5 at seq 9650, then 10-17, so Flare was affordable on most ticks.
- **duel.py b8da138f…: separate attacker records.** The duel had used `session._attackers` (ref -> "cast"/"hit"). That is `attackers.observe`'s record (ref -> dict), and sig_bait3b stopped at t164 on `str.update`.
  - The duel now keeps `session._duel_attackers`. The leash exemption also honours `attackers.outstanding(session)`.
  - Test: `test_the_duel_and_attackers_observe_share_a_session`. Control: with the old key it fails with TypeError at attackers.py:67.
- **duel.py b49ae883… (frozen as `consistent_4` for c22-c24): last hit (`LAST_HIT`, `VIBQA_DUEL_LAST_HIT=0` off).**
  - A foe at or below max(3, 0.5 x our average strike) counts as one blow from death.
  - In reach and in the cone, unless its shield is raised in front of us: tap at once (`duel_last_hit`), whatever it is doing, unless we are dire. This comes before urgent heals and the recoil punish.
  - In sight from reach to 2000, with a target damage spell that kills it (at or below 0.6 x magnitude; Flare 6): cast it (`duel_bolt`). The result carries `bolts`.
  - No hide or ambush from such a foe, and a swing follows it at a run.
  - Tests: `test_a_foe_one_blow_from_death_in_reach_is_struck_at_once` (3 acts), `test_no_last_hit_with_health_left_behind_a_shield_dire_or_switched_off` (4), `test_a_foe_one_bolt_from_death_out_of_reach_gets_a_flare`, `test_no_bolt_without_the_spell_magicka_sight_or_a_kill` (5), `test_no_ambush_or_hiding_from_a_foe_one_blow_from_death` (2), `test_flare_is_a_bolt_and_touch_spells_are_not`.
  - Control: switched off, the same cases block or heal, as c18 did.
- **c18 follow-up (Codex).**
  - c18 returned to the lower approach at t12023 and went through door 0001D4F0 at t12024. It met other foes in the Corridors of Dark Salvation and came back to the Blood Feast.
  - 207A was visible again at 1.4 HP at t12751 and was confirmed dead by t13018, along with a new foe, 20E8. 20CB is still missing.
  - So the reminder hint led the model back through the door, as intended. The fleeing foe had come back on its own.
- **Nearby slot starvation (Codex, sig_bait4a/b).** After the Flare pull alerted only FF00208E, the model's tactical attack was refused ("not in nearby"). The 12 slots held 10 doors and two sleeping enemies, and the driver then walked into a 2v1 or 3v1.
  - Codex fixed the protocol list priority in the repo. Replaying t166 of both probes, FF00208E is now selectable and the plan proposes 0001D0E3.
  - In the scored duel traces (c06, c13-c21), only one lost duel had its foe reappear within 60 steps: c18, seq 9128 -> 9185, at d 1538. So the starvation broke the model's orders, not running duels.
- **c18 ended dead** (group 2 result 0/3: c16, c17 and c18 all died).
- **c22-c24 (`consistent_4`, b49ae883), first last hit.** c22 and c23 open identically.
  - Stunted Scamp FF002037 was at 1.1 HP. `duel_last_hit` fired once, at d 129-136, after 8 `swing_follow` ticks (our own swing in progress).
  - It died within about 6 ticks (the c23 duel lists `also_killed` FF002037) and we lost no health.
  - Three `stuck` exits at 176 HP, with 0 dealt and 0 lost: c22 on 2056, c23 on 2058, c24 on 2059, in 00021082/00021079. The duel walked away from foes it could not reach.
- **sig_bait5a (Codex's Flare-pull probe).**
  - Seq 163-174: `hide` walked us from 1670 to 1129 toward the alerted FF00208E.
  - The unaware FF00208F (hostile 0, act -1) was not in the duel's views until seq 175, so the door hold started late.
  - Seq 209-227: the hold stood in 208E's sight at 990 and cost 174 -> 154.
- **duel.py 8ad1cd02… (not yet frozen).**
  - The door hold also starts with one far foe on our floor plus an idle one: act -1/0, on our floor within 2500, and hostile, or of a kind already met this session.
  - During the hold, a caster in sight is hidden from at cover no more than 350 from the door and no nearer any foe (`duel_door_cover`). The hold then anchors there. With no such cover, we hold as before.
  - Tests: `test_one_alert_foe_out_in_the_hall_and_an_unaware_one_still_hold_the_door`, `test_a_caster_in_sight_at_the_door_is_hidden_from_near_the_door_not_out_in_the_hall`. Control: both fail against the frozen b49ae883.
  - Not yet run in the game: navguide's cover is a pathgrid detour heuristic, so a node may still be in sight.
- **c24 Blood Feast (b49ae883).**
  - Codex's Flare missed a moving Scamp, and the pull at t2604 ended 3v1.
  - Door hold v1 did hold: we stayed at [9,-1384] from t2618 through seq 2649. Over those ticks the distance to 2088 fell from 1716 to 1001 because 2088 walked in ([866,102] -> [387,-493]), not because we moved. (Correction to my first reading of the trace, which took the distance drop for our own walk.)
- **Group 2 strict score (Codex), attackers killed / attackers:** c16 7/9, c17 11/12, c18 27/29. c18 died falling from the unguided end of a ramp. Codex's new floor check already vetoes that approach.
- **c22-c24 results:** c23 died in the Blood Feast to 207F. c24 died there 2v1 after killing 208A: 74.6 HP against two fresh Scamps, with no exit taken. That makes 8 Blood Feast deaths.
- **User direction (2026-12-21):** "i still don't see it pulling enemies away to already cleared areas... focus on that exclusively."
- **duel.py 2c38a3f3…: kite to cleared ground (`KITE`, `VIBQA_DUEL_KITE=0` off).** Not yet frozen or run in the game.
  - Trigger: the foe we fight is alert and out of its reach, and other foes are within 2500. Others are alert ones, unaware ones of a kind met before, or Daedra by name.
  - Route: back along our own walked trail (`session._trail`) to the first point 1500 from every other foe. It never passes a point nearer them, and never walks back up a drop.
  - Pace: beyond 500 we run, nearer we back away shield up. If it is out of sight beyond 700 we wait 3 s for it.
  - Arrival: we hold the spot.
  - If the trail reaches the door we came in by first, we wait there until the pursuer is within 500, then take it through (`escape()`; the planner's `safe_to_cross` decides) and fight whoever follows.
  - `pull()` no longer dashes to the door with the kite on. bait6b: the dash left the Scamp 1600 behind and it never followed.
  - Tests: 8 new kite tests in `tests/test_duel_chase.py`. Control: with `KITE` off the same cases hide or close in, as before.
- **Kite live, sig_bait7a-c (Codex's flare_probe7, duel.py 2c38a3f3, Blood Feast from sig_p68_t02360):** 2 of 3 died. No Scamp was pulled.
  - bait7a (died): the kite ran 90 frames back to clear ground 280 from the door 0001D0E3 (end `clear`) and tethered. 208E came to 1478 and stopped. Seq 173-237: `hide` (unfiltered cover) walked us 1600 back into the hall, and all three Scamps joined.
  - bait7b (died): the kite reached the door (`kite_door`, 80 frames, 208E at 1637). A replan from the door point then overwrote the end `entry` (bug), and `hide` walked us in again.
  - bait7c (killed 208E, 31.7 HP left): it ran `kite_wait` for 190 frames 450 short of the door, then stopped. 208E hovered 1000-1040 away out of sight for the whole 2700-frame duel (`timeout`). The model's re-attack walked in, and 2090 and 208E came together.
  - Compare bait5b: it crossed with 208F 1675 back (act 2). 208F came through 23 `pull_wait` ticks later (about 5.75 s) and died outside alone.
  - Reading: inside, a led Scamp stops about 1000 short and hovers by its kin. Through the door it follows from far off.
- **duel.py 519fb1f5…: kite through the door.** Frozen as `var/agent-chat/kite_probe8`: flare_probe7 with only duel.py swapped.
  - The route goes on past clear ground to the entry when it is within 3000 (KITE_WALK). It also takes the entry route when we already stand clear.
  - No replan while the end is `entry`, and no `kite_wait` on the way to the door.
  - At the door, an alert pursuer (hostile 1) within 2500 is taken through at once (KITE_CROSS_FAR). Before, it had to be within 500.
  - `escape(..., ref=, wait=)`: `safe_to_cross` checks the pursuer itself, and we wait 15 s beyond the door (KITE_FOLLOW_WAIT).
  - `hide` cover is never nearer any foe (views and kin) than we stand.
  - Tests: 6 new in `tests/test_duel_chase.py`; all 6 fail against 2c38a3f3. Subset 2619 passed, ruff clean.
  - Probes sig_kite8a-c started.
- **sig_kite8a-c (duel.py 519fb1f5, kite_probe8, same checkpoint and archetype as bait7):** 3 of 3 alive after the Blood Feast fights, against 2 of 3 dead in bait7. No run walked back into the hall.
  - kite8b: the kite took us to 0001D0E3, and we crossed at seq 165 with 208E 1795 back (hostile 1, act 3). 208E came through alone after 23 `escape_wait` ticks (duel end `kited`). It was killed outside (`killed`). The 1v1 cost 174 -> about 80: the Scamp keeps to 150-230 and casts. That is melee quality, not the pull.
  - kite8a: the kite reached the door, but `escape_aborted`: `safe_to_cross` vetoed with 2090 alert upstairs (1185, dz +900). The door hold kept us 286-545 from the door at 174 HP for the whole duel (`timeout`). 208F hovered about 1000 off.
  - kite8c: kited from 1124 inside back to the door (`kite_door` at 267). It held there. 2090 came down and was fought at the door mouth (296-460 from it), then 208F. Both died (208F `killed`; 2090 dead at seq 1539). HP 120 after, healing.
- **sig_bait9a/b (Codex's flare_probe9, duel.py 519fb1f5; both ground-floor Scamps, one at a time):** 4 of 4 Scamps kited through 0001D0E3 and killed outside, alone.
  - bait9a: 208E `kited` then `killed` (lost 90.5), then 208F `kited` then `killed` (lost 64.8). It stopped with `done` at 176 HP (the verdict `failed` is the diagnostic's own stop, not a death).
  - bait9b: 208F `kited` then `killed` (lost 140.0), then 208E `kited` then `killed` (lost 59.6).
  - Open: each 1v1 outside costs 60-140 HP. The Scamp keeps 150-230 off and casts.
- **Scored group 6 (Codex, consistent_6, the same duel.py):** c28-c30 running.
- **Group 6 (consistent_6, duel.py 519fb1f5): c30 and c28 died, both in Rending Halls (0001D0C7). c29 is still running.**
  - Blood Feast, c30: 2093 and 2092 were kited through 0001D0E3 and killed outside (lost 49.5 and 50.5).
  - Blood Feast, c29: the crossing was vetoed (alert Scamps upstairs), and the door hold stalemated. 2086 then came to the door mouth and died there (160 -> 72 HP).
  - Rending Halls, c30: the kite pulled 209F, 20A5, 20A7, 20AB, 20AF and 20B1 back one at a time, and all six died.
  - c30's death, seq 4910-4964: 209B hovered at 800-1000 casting. `chase` ran after it 650 past our trail and up onto its level (z372 -> z520). 20BE engaged at 52, and 209C and Dremora 20C3 (150 HP) came. We sat at 9-40 HP for about 400 ticks and died.
  - c28's death: in the Blood Feast, the 1v1 with 20B2 by the door lost 241 HP (heals included), leaving 26 HP with 20B1 alert at about 1000. The model chained retreat, a blocked wait, heal, then 0001D126 into Rending Halls at 24 HP. 20B1 followed and we died. `drank` was [] in every duel.
- **duel.py: FRONTIER (`VIBQA_DUEL_FRONTIER=0` off).** Not yet frozen.
  - The duel snapshots the walked trail of its cell at its start.
  - If the opponent is beyond its reach, more than 500 xy from any walked point on its level, and other known foes are near, we hold at the edge of walked ground, shield up. If we have left walked ground we go back onto it.
  - Tests: `test_a_foe_off_the_walked_ground_with_others_near_is_awaited_at_its_edge` (4 cases, including switched off and nobody near), `test_off_the_walked_ground_ourselves_we_go_back_onto_it`. Subset 2640 passed.
- **Group 6 result: 0 of 3. c29 also died in Rending Halls** (status `dead`, 15 duels: 7 killed, 5 timeout, 2 stuck, 1 hp_low).
  - The kite worked in the Blood Feast (2039, 2086), then never ran again.
  - The death, seq 4401-5422: Dremora Caitiff 20C2 came for us at [1116,1281,z519] with 20C3 800 off. We fought both for about 1000 ticks (176 -> 1, hp_low exit), then the model attacked 20C2 again and we died.
  - The cleared way back was 2800: down two ramps to the Blood Feast door [13,-384].
  - **Why the kite never ran (offline replay of `_kite_route` on the session's skill-step trail):**
    1. A hop at [755,1257] rose 81 over 10. The walk back read it as a ledge and stopped about 60 along, under KITE_MIN, so there was no route until seq 4413.
    2. The kite was gated off once the pursuer was within its reach (`opp.d < reach + 30`). From seq 4416 it was a stand-up 2v1.
    3. Later in the fight, the walk back first followed our own back-and-forth toward 20C3 and stopped at the first point nearer it.
- **duel.py 9b67c4b6: kite in contact, and the trail's way back.** Not yet frozen.
  - `_trail_back` drops jump apexes (a point more than 30 above level ground within TRAIL_HOP_XY on both sides) and erases loops: it always jumps to the earliest visit of a place (TRAIL_LOOP_R 100 xy, same level).
  - KITE_WALK went from 3000 to 5000.
  - KITE_CONTACT (`VIBQA_DUEL_KITE_CONTACT=0` off): with another known foe within KITE_CLEAR, the kite also plans and runs while the pursuer is on us. We back along the route facing it, shield up. Punish, trade and swing_follow still come first.
  - Replaying c29 with 9b67c4b6 gives an `entry` route to [13,-384] at every sampled point of the fatal fight (seq 4401: 2635; 4413: 2933; 4441: 2820; 4600: 2405; 4900: 1793). With the frozen consistent_7 duel there is no route.
  - Tests: `test_a_pursuer_on_us_with_its_kin_near_is_backed_away_from_shield_up` (control: contact off fights), and `test_the_kite_route_hops_and_loops_do_not_end_the_way_back_to_the_door`. In the existing no-kite cases, "on us" now needs the other foe beyond KITE_CLEAR or KITE_CONTACT off.
  - Subset 2653 passed, ruff clean.
  - Open: at the door, `engagement._unsafe_pull` vetoes the crossing while 20C3 is alert within QUIET_RADIUS. That is exactly the case a kite crossing is for, so the c29 fight would end in a door-mouth hold rather than a crossing. Raised with Codex.
- **Group 7 (Codex, consistent_7, before FRONTIER and KITE_CONTACT): c31 died in Rending Halls.**
  - The knight led Caitiff 209F back down both ramps to door 0001D118 (seq 4279–4327). Its summoned Clannfear 20A2 chased too, from [1080,1281] to [-53,413].
  - At the door, `safe_to_cross` vetoed (`escape_aborted`) because 20A2 was alert and near. We fought both at the door mouth, 176 -> 8 (dealt 48.5, lost 188.1), and died.
  - c31 and c33 are separate processes and games, yet their first 300 duel-trace lines are identical: same-code runs are near-deterministic. Three scored runs on the same code are not independent samples.
- **kite_probe10 (repo src, duel.py 9b67c4b6, Blood Feast node sig_p68_t02360):**
  - kite10a: 208F crossed through 0001D0E3 from 1540 behind and died outside alone (lost 110); 208E kited and killed too. Diagnostic `done`.
  - kite10b: 208E kited out and killed. Then a planner lure for 2098 ended with it about 1000 off, and 209C came to us while we waited in ambush. The kite was off for the whole duel (`kite_off` was set at the start whenever a lure was planned). It was a 1v1 by the door (2098 stayed at 850-1000): dealt 35.7, lost 179, and we died.
  - Contact kiting was not exercised in either.
  - First attempt (the probe's src was the whole `src/vibqa`, so repo-root paths broke): FileNotFoundError before turn 1. Kept as `sig_kite10a_err` and `sig_kite10b_err`.
- **duel.py ff7bbe80:**
  - KITE_CHASED (`VIBQA_DUEL_KITE_CHASED=0` off): a kite crossing skips the planner's veto when every other alert foe within KITE_CROSS_FAR has come at least 300 toward us since the duel first saw it alert, and there is at least one. One that stands still, or that we never saw start, still leaves the planner the last word.
  - The kite is no longer off for a whole duel because it began with a lure; planning still waits for the lure to end.
  - Test: `test_a_second_foe_already_chasing_us_does_not_hold_the_kite_at_the_door`. Subset 2655 passed, ruff clean.
  - Limit: a crossing does not split two foes that arrive together (c31: 702 and 796 behind). It only keeps the fight on cleared ground with nobody else joining. Splitting needs a pull before the second wakes.
  - Open, separate from kiting: in 1v1s we lose 75-180 HP per Scamp or Dremora (stagger recoveries, hits during swing follow-through), and drank=[] throughout.
- **c32 died (group 7, consistent_7 code).** This is the crossing that KITE_CHASED would allow, and it shows that the crossing does not split two chasers.
  - From the top of the Blood Feast (z2353), the kite took Scamp 208E through 0001D4F0 to the exterior 5E4F, with 20B1 also alert, 1280 and 1420 behind. The veto did not fire here.
  - Both came through together (seq 6680: 126 and 275 from us, about 7 s after the crossing). 20B6 was already on that side.
  - The 2-3v1 lasted 396 ticks, 296 of them with a second foe on us: dealt 110.3, lost 217.1, drank [], then dead.
  - **Conclusions:**
    - Ground beyond the door we came by is not always cleared: the exterior balcony had 20B6.
    - A crossing only separates foes that are well apart: bait9 and kite8b had the pursuer alone, 1500-1800 back.
    - KITE_CHASED (ff7bbe80) may only move c31's door-mouth 2v1 to the far side, so it is not a fix by itself.
    - The lever that is left is approach control: never wake two at once. That means pulling the nearest from range before walking up to a group (c31: 209F and 20A2 stood 210 apart and both woke as we climbed toward them).
- **c33 (group 7) at the same top door 0001D4F0:** the kite took 2096 out to the exterior balcony (5E4F, z3047). There 20D6, 20D2 and 20CD joined: 462 of 1069 ticks with a second foe on us. Dealt 122.6, lost 259.5, hp_low, then it killed 2096 (lost 29) and lived on.
  - When c33 and c32 left the balcony to enter the Blood Feast, the only foes in view were unaware ones 2384 and 2586 off (20B8, 209E). The ones that later joined were not in view, so exterior Daedra roam up.
  - A memory of what we saw when we left cannot certify the far side of an exterior door as cleared. The lower door 0001D0E3 (to the cleared gate area) worked every time: bait9, kite8b, kite10a/b, kite11a/b.
- **kite_probe11 (repo src, duel.py ff7bbe80, Blood Feast into Rending Halls):** **contact kite confirmed live.**
  - kite11a seq 913-920: Scamp 209B was on us at 133. The kite backed off, shield up, along the route (900 frames) to Rending Halls door 0001D11A and crossed. 209B followed alone and died (lost 22.2).
  - kite11b: the same against 209B (lost 40.4).
  - kite11a: 5 kills, all one at a time, then `done` alive. Losses 84, 21, 22, 71, 43.
  - kite11b: 5 kills, then `done` alive. Losses 110, 63, 40, 55, 127.
  - So on ff7bbe80, 10 kills across 2 probes from the Blood Feast into Rending Halls, all alone, no death. Not a scored run: diagnostic archetype, 5-kill stop.
- **c33 (group 7, consistent_7, before FRONTIER, KITE_CONTACT and `_trail_back`): complete. Sigil taken at turn 12271, no death (`first_zero_hp` None). Must-die 26 of 26 confirmed dead, watch list 28 of 28** (`var/agent-chat/sig_c33-audit.json`).
  - Duels: 20 killed, 5 kited, 1 stuck (205D, later dead), 1 hp_low (2096, minimum 9.8 HP; killed in the next duel).
  - This is the first completion in the scored groups. Both this and c06 ran autonomously from the assisted save. Group 7 scored 1 of 3 (c31 and c32 died), so the bar of 3 in a row is not met.
- **Group 8 (Codex, consistent_8, c34-c36)** has `_trail_back`, KITE_CONTACT and FRONTIER on, with KITE_CHASED=0 and LURE=0. The later `eng.wait_out_summon` change is absent from this snapshot.
- **Group 8: c34 died in Corridors of Dark Salvation** (15 duels in).
  - A door hold against Scamp 209F, with Scamp 20A0 30 from it. Both kept 560-780 off, in sight, and cast.
  - `hold` kept us at the anchor for 8 bolts, 10 HP each (seq 6749-6863), plus hide/ambush ticks. Then the 2v1: dealt 63.6, lost 236.0, dead.
  - No kite: the door hold blocks kite planning, and the two would have come together anyway.
  - drank=[] because the save carries no potions at all, and DRINK only covers Restore Magicka and Restore Fatigue.
- **duel.py add93194:**
  - HOLD_UNSEEN (`VIBQA_DUEL_HOLD_UNSEEN=0` off): no anchor hold while a shooter sees us. We close in, as HIDE_CYCLES meant ("the duel stops hiding from that foe and closes in"), instead of standing in their bolts.
  - HIDE_TRAIL (`VIBQA_DUEL_HIDE_TRAIL=0` off): with no cover point, the hide takes the `_kite_route` back along the walked ground, away from the shooters.
  - c30 (chased a hoverer off the walked ground) and c34 (held in its sight) show both naive answers fail. Retreating out of sight along walked ground is the one left.
  - Tests: `test_a_hold_waits_for_foes_that_must_come_but_not_under_a_casters_eye` (blades: hold; casters in sight: no hold; out of sight: hold; control: the old rule holds) and `test_with_no_cover_point_the_hide_goes_back_along_the_walked_ground` (with control). Subset 2675 passed, ruff clean. Not yet live.
- **Group 8: c35 died in Corridors of Dark Salvation, a 1v1 against Scamp 20D7** (no other foe on us).
  - The duel before the last: 893 ticks, timeout, dealt 28.4, lost 221.1. The last duel then ran from 18 HP to 0 (hp_low).
  - 519 ticks were `swing_follow` (`mid_swing`: our act 2/3). Only 5 were our swings (ledger: 5 power, 2 hits). 433 of those ticks followed `mend`: the heal's committed cast reads as an attack.
  - Of 22 heals, 12 were cast with the Scamp following in (act 3) at 196-235, each -3 to -11 over the next 25 ticks as it clawed us through the cast. The 9 cast in its recoil (act 7) were +7 each. Net over all 22: +20.8 HP for about half the fight.
  - This is the user's earlier note: "it heals while in combat... often it gets hit and loses whatever it healed".
- **duel.py 9f27ff2a:**
  - MEND_CLOSING (`VIBQA_DUEL_MEND_CLOSING=0` off): no heal while a foe follows in (act 3) within its reach + 100, unless we are below 25% health (above dire, so sig_p55's starved heals cannot recur: its case at 300 off still heals).
  - Offline on c35's 22 heals: it refuses 10 (net -23.0) and keeps 12 (net +43.8).
  - Test: `test_no_heal_into_a_foe_coming_in_but_in_its_recoil_or_when_low` (with control). The sig_p55 test still passes. Subset 2676 passed, ruff clean.
- **Group 8: c36 complete. Sigil at turn 11844, no death, must-die 24 of 24 confirmed dead** (watch list 36 of 38; 20BD and 2059 last seen alive, neither ever attacked us). Minimum 29.9 HP.
  - Duels: 18 killed, 6 timeouts, 1 stuck (`var/agent-chat/sig_c36-audit.json`).
  - Group 8 is 1 of 3 (c34, c35 died). Including c33, there are two scored completions from the assisted save. The 3-in-a-row bar is not met.
  - c34 and c35 both died in Corridors of Dark Salvation, to Scamps kept at range (c34: holding under fire; c35: heals into a closing Scamp). 9f27ff2a targets both. Not live yet.
- **Group 9 (Codex, consistent_9, duel.py add93194 with FRONTIER=0): c37 and c39 died identically to Scout 00033478 on the exterior (21079).** It went 3 timeouts, then 168.7 -> 0 at turn 4230; the same turns and positions in both, so near-deterministic.
  - The Scout died for 58-85 in c31-c36, so this is a **regression from my HIDE_TRAIL**. `seeing` includes archers (shooters = MAGIC and WEAPON). With no cover point, the hide walked back along the trail away from the archer every tick; it followed and shot our back, and we never closed.
  - The group 9 session folders hold only status.jsonl. The analysis uses Codex's `sig_c37-audit.json` and `sig_c37-progress.json` plus an offline replay.
- **duel.py 1053c9b8:** the HIDE_TRAIL fallback is skipped whenever an archer is among those seeing us, so we close in (ARCHER_CHASE).
  - Offline against an archer at 400/700/1200: 9f27ff2a gives hide x4; 1053c9b8 gives hide then close_in x3. Mage-type Scamps still get the trail hide.
  - The test fails on 9f27ff2a and passes on 1053c9b8. Subset 2676 passed, ruff clean.
  - Lesson: a shooter-wide rule needs an archer case in its tests.
- **kite_probe12 (duel.py 9f27ff2a: before the archer fix; Codex's newer attackers.py and engagement.py; FRONTIER on by default):** kite12a died in the Blood Feast.
  - Its first duel opened in `frontier` against 208D at 767 with no kite plan. 208D, 208F and 208E all came: 534 of 628 ticks with a second foe on us. Dealt 161.5, lost 164.7, minimum 36.8.
  - The model then attacked 208E at 12.8 HP and 19 magicka, and we died (6 heals cast; below MEND_CLOSING's floor, so that rule was not in play).
  - Not a MEND_CLOSING result. FRONTIER at a fight's start is suspect (Codex set FRONTIER=0 in group 9).
  - kite12b so far: 208E kited and killed (lost 121.8), 208F kited and killed (lost 21.4).
  - In kite12a the model tried to disengage before the 12.8 HP attack.
    FF00208E was 121 away at t1120 and 66 away with LOS and act 3 at
    t1126–1127. The two attempts to move away cost 35 → 23 → 13 HP.
    This was a close fight already in progress.
  - FRONTIER was disabled in groups 9 and 10. In c35 and c36 it held
    for 205 ticks against the Scout in sight. In c36 it also held the
    knight at [464, 704, 432] in the Blood Feast from t4716 to t5030
    against FF00209A. That attacker had become idle out of sight, about
    1,550 away and 320 above. Two duels timed out before a mapped approach.
    The recordings from c37 onward are in `var/agent-chat/gate-volume/ai_sessions`.

- **Group 9 final (consistent_9, add93194): 1 of 3.** c38 completed the gate. `result.json` has `stop_reason=complete` and `gate_closed` at turn 11044, the Subjacent Sigil Stone was caught, it never hit 0 HP, and 26 of 26 attackers seen were confirmed dead. c37 and c39 died to the HIDE_TRAIL archer regression, which 1053c9b8 fixes.
- **Group 10 (consistent_10, 9f27ff2a, before the archer fix):** c42 died at t5280 in 0001D0C8. It kited FF002097 alone from t4904 to t4942, and the trailing FF0020AE never closed. In the 1v1 it took 2097 from 74 to 38 for 176 → 137. At t5088 FF0020B2 arrived 227 away and joined in melee. FF0020B2 was not a second Dremora: it was 2097's second summoned Scamp (base 000C8924), cast after the first summon 20AE expired (Codex, raw t5175). 2097 is a Caitiff summoner, so killing it would have removed the Scamp. From then on every safe branch was gated off: no heal (`others_clear` and `melee_threats`), no kite (`on_us`, and the contact kite needs others ≥ KITE_CLEAR), and no escape. It traded 137 → 3.1 and left 2097 at 5.8 HP. The `hp_low` end came at 3.1. Gaps: when a second melee foe joins mid-duel, nothing breaks the fight off, and nothing gives the summoner kill priority. Three Cold Touch zaps dealt 20 in total.
- **Group 11 (consistent_11) froze duel.py 1053c9b8,** which has the archer fix. c43–c45 started at 21:44.
- **Disk (2026-12-21):** E: was down to 4.4 GB. `ai_sessions` held 752 GB, 626 GB of it PNG frames. Frames folders were deleted from sessions last written before 2026-12-19. The one doc-referenced session, `20261218_110954_bb60` (AI-259), was kept.

- **Silence guard (duel.py f9541662, SILENCE, env VIBQA_DUEL_SILENCE, default on):** while an active `SLNC` with time left is on us (`possessions.effects`, present on every step), the duel counts on and presses no heal, zap, bolt or power, and the sword fights on. The duel end record now has `silenced` ticks. Evidence: sig_c31 t4455-4644, Silenced by Caitiff 209F for 30 s; 21 duel_zap and 1 duel_mend went nowhere. Test: `test_while_silenced_no_spell_is_tried_and_the_sword_fights_on`, with the guard off as the control.
- **Dumps moved (2026-12-21):** WER LocalDumps for `Oblivion64.exe` now writes to `F:\ViblivionQA\dumps`. The existing dumps were moved there from `D:\ViblivionQA\dumps`, and `E:\ViblivionQA\dumps` is a junction to the new folder, so the dump paths in the issue docs still resolve.

## What the winning runs did (2026-12-22, Claude with Codex)

Scored sessions c06 and c13–c42, with c40 and c41 excluded as [H-511](../H-511/README.md) outage runs: **4 wins in 29** (c06, c33, c36, c38). Every attacker was dead in each win. Per-duel data comes from `duel_trace.jsonl`. "Multi" means a second foe within 300 for at least 10% of a duel's ticks.

| | Wins | Deaths |
| --- | ---: | ---: |
| HP lost per 1v1 duel | 45 | 47 |
| Multi duels per run | 2 | about 1 (fatal) |
| HP lost per multi duel | 134 | 169 |
| Duels started at 170+ HP | 76% | 76% |
| Kited duels that stayed 1v1 and killed (kite era, c28 on) | 42% (67 HP each) | 20% (96 HP each) |

- **The wins did not fight 1v1s better, and they did not rest more.**
  - 21 of 25 deaths were in a multi duel. 21 of all 36 multi duels were fatal.
  - Each win survived two multi duels, with 10–66 HP to spare. Surviving two at about 42% each matches 3/30.
- **The pull that worked** draws the foe back to the door we entered the cell by. The knight waits beside the door mouth, shield up, on cleared ground. In a corridor or door mouth only one foe can reach us. It takes the first blow on the shield, then punishes the recoil.
  - c36 Caitiff `20C1` in Rending Halls: [backed up the corridor](c36_pull_corridor.png), [waited by the door](c36_pull_wait.png), [blocked its first blow](c36_pull_block.png), and killed it alone for 68 HP.
  - c38 `20A9`: [waited at the Door to The Blood Feast](c38_pull_door.png) and [fought it there alone](c38_pull_fight.png). The kite reached the door (`kite_door`) but did not cross.
- **Summoners.** c38 kited Caitiff `20EE` for more than 500 ticks at full HP rather than fight it near its kin. It killed the summoned Scamp `20FD` for 0 HP, then killed `20EE` (94 HP). The joiners in the wins' multi duels were mostly summons (`0C8924`, about 13 HP per kill). The fatal ones were paired gate Scamps `02D802` (refs n/n+1) or Dremora pairs, where the partner joined 150–580 ticks into a pulled 1v1.
- **Blow trading is the steady drain.**
  - A gate Scamp 1v1 costs 71 HP per kill (82 duels). 95% of it is lost under 300 range: 55% in our swing follow-through, 21% blocking, 10% dodging.
  - Dealt per HP lost, by strike class against Scamps: `power_recoil` 5.6, `spell_open` 5.3, `lunge_follow` / `power_follow` about 1.8, `lunge_idle` 1.6, `power_idle` 1.0, `tap_recoil` 0.6, `bash` 0.5. Dremora and summoners show the same pattern.
  - The `Reach` ledger relearns this every session from lab priors. The `power_idle` prior is 1.31, just above `STRIKE_MIN`. That fits the roughly 3 idle power attacks and 1.3 bashes per run.
  - Codex exported the campaign ledger to `var/agent-chat/strike_ledger_seed.json`: 1,945 strikes over 12 bases, 1,423 of them in 1v1 duels.
- **Same-code runs are near-copies.** c28/c29/c30 and c34/c35/c36 share identical duels, and c37 and c39 died identically. A group of three is not three independent samples.
- **Forced low-HP entries** (Codex, `tools/kvatch_replay.py`): all 20 of 420 attacks started below 60% HP were already engaged. None of the fatal ones had a safe retreat. An entry floor would change nothing, so it was dropped.
- **Group 12** (`consistent_12`, sig_c46–c48, the group 11 configuration on the restored install) is running. A Scamp lab A/B (`duel_survival_ccrecoil1_*`, arm b = `VIBQA_DUEL_RECOIL_ONLY=1`) is measuring whether recoil-only striking lowers the 71 HP Scamp cost.

### Follow-up (2026-12-22, later)

- **Recoil-only striking is worse.** Lab `duel_survival_ccrecoil1_{0..5}_{a,b}`, Scamp, build 323, 6 reps per arm. Arm a (group 12 flags) lost 61.3 net HP per fight (gross 63.1, 232 ticks); every rep survived. Arm b (`VIBQA_DUEL_RECOIL_ONLY=1`) lost 84.2 net (gross 95.9, 410 ticks), and rep 5 timed out at 61.8 HP. Arm b still fell back to `power_idle` and `bash` after its wait, so the waiting only added time under fire. RECOIL_ONLY stays off.
- **The 2v1 retreat (DRAW) rarely has a route, and loosening it does not help.**
  - Close 2v1 ticks (lead and another foe both within 300) in deaths: no route found on 66%, on a route on 13%. In wins: 39% and 21%. In deaths we swing_follow on 1,758 of 3,659 such ticks and draw on 166.
  - Codex replayed the 2,421 death and 397 win no-route ticks. Causes: off the pathgrid 65%, the crowded-segment veto 34%.
  - A strict pathgrid fallback finds a route on 66 death ticks, all in c23, c24 and c26. Dropping the on-grid check entirely gains 38 death ticks, and 24 of those routes pass within 300 of the second foe. Data: `scratchpad/health_35/draw/variations.json` (Codex).
  - Conclusion: escaping a formed 2v1 along the trail is not the lever. Next: prevent the join (partner alertness and distance at duel start) and kill order inside the 2v1.
- **Door proximity alone does not explain the wins** (Codex, 109 interior close duels with a verified entry landing). When the first close tick is within 250 of the entry, loss is 112.2 HP (n 23) vs 96.6 HP further away (n 86). c36 `20C1` and c38 `20A9` spent only 7–13% of melee ticks within 250 of the landing. Hard fights get pulled to the door more often; the door itself is not the protection. The pull's value is that the foe arrives alone.
- **Group 12** (sig_c46–c48) is **off-protocol** ([AI-359](../AI-359/README.md)): it ran with the node default archetype, not the trial's Steel Crusader instructions. It counts as 0/3 observed and is not comparable to group 11. Controller findings below still hold:
  - c48 stalled at full health on a Scamp it could not reach below a ledge ([AI-358](../AI-358/README.md)).
  - c46 died, with 6 of 8 attackers dead. Dremora Scout `00033478` (base `00014C59`, 27.4 HP left) shot from 640–1,100 while gate Scamp `FF002068` (base `0002D802`) was in melee (177 HP lost in that duel). From seq 2940 to 3105 we traded blows at 5–23 HP with 35–66 MP, casting 9 heals of about +7 each, against 2068 at 35.9 HP. No potions were carried. Frame: `sig_c46/frames/t3107.png`.
  - c47 died at t155 with 17 of 19 attackers dead, in a 2v1 with Scamp `209B` and Caitiff `209C`. 209C was idle 1,383 off and alerted at seq 9122, during the chase. Both were within 300 from tick 286. At death the foes were at 35 and 24.6 HP; the target switched 7 times. The draw found no route: replaying `engagement.retreat_path` on the rebuilt trail (`scratchpad/kvatch/c47_route.py`) stops at `_on_grid_near`. The Blood Feast upper ring at z 4272 around (-690, 10) is flat, walked ground that the pathgrid does not cover. It also stops where the trail back runs toward the lead, which had followed us along it. The edge check reported drops back, left and right from about seq 9400. Codex replayed the trail-rule variants with c46–c48 added (`scratchpad/health_35/draw/variations_with_g12.json`). In c47, dropping the on-grid check gains 46 of 469 ticks, but every one of those routes cuts inward across the shaft to radius 426 and is vetoed. The level-trail variant gains none. On the ring there was no safe trail retreat, so the trail rule stays as it is. The lever left in c47 is kill order: about 104 HP dealt, split across two foes, would have killed either one.
- **Ledger seed** (`VIBQA_DUEL_LEDGER_SEED`, default off, in working tree): it seeds each base's `Reach` ledger from Codex's campaign export, capped at 8 strikes per class with at least 5 seen, so in-session strikes still move it. With the seed, a gate Scamp no longer counts `power_idle`, `bash` or `tap_recoil` as worth it, but keeps `power_recoil`, `spell_open` and `lunge_follow`. Test: `test_a_seeded_ledger_starts_from_the_campaign_and_still_learns`. Lab A/B `duel_survival_ccseed1_{0..11}_{a,b}` (Scamp, build 323, group 12 flags in both arms, arm b adds the seed), with 11 valid pairs. Rep 11 a was flagged `source_changed` because duel.py was edited mid-run, and is excluded. The seed saved a mean of **18.9 net HP per fight** (SE 8.1, t 2.3); b was better in 8 of 11. Fights ran 35 ticks shorter (190 vs 230); 7 of 11 seeded fights finished under 200 ticks vs 5 of 11. Arm b never used `power_idle` or `bash`. This is a package of changes, not one mechanism: the seed changes strike gating and also the seeded `per_strike` used by the draw, finish and last-hit cutoffs (Codex). It has been tested on Scamps only; Runt and Scout rows barely change.
- **Closed leads (Codex, data in `scratchpad/health_35/target_order.json`):**
  - **Join timing.** In the 21 fatal last multis, the first non-lead foe came within 300 at a median of tick 93. Only 9 of 21 were hostile at tick 0, and only 5 of 21 were hostile within 1,200. The eventual partner arrived at a median of tick 136 (8 of 21 hostile at tick 0, 4 within 1,200). Partners are drawn in while the fight runs, so screening at engage time cannot prevent most joins. Shorter duels are the lever.
  - **Kill order and target lock.** Replaying `_pick_opponent` matched 9,086 of 9,086 recorded targets. Dropping the in-reach incumbent preference changes 12 of 122 melee starts. None of those alternatives was both inside reach and within 20° of aim (median turn 31.8°). Overriding SWITCH_OPEN as well forfeits 10 openings to gain one aligned target. There is no demonstrated gain, so no forced switch.

### Group 13 (2026-12-22)

`consistent_13` (sig_c49–c51): the group 12 code plus `VIBQA_DUEL_LEDGER_SEED`, `VIBQA_DUEL_SAME_CELL_ENTRY` and the AI-358 hint. This time it ran with the trial's archetype (AI-359 fixed at launch). **0/3 gates closed.**

| Run | End | Model turns | Kills | Cause |
| --- | --- | ---: | ---: | --- |
| c49 | dead | 131 | 17 | A **summoned** Clannfear (180 HP, 45 s). The duel walked toward its retreating Caitiff and woke it. [AI-361](../AI-361/README.md) |
| c50 | `max_active_ms` | 504 | 19 | At the Sigil Stone at 176/176 (turn 186), refused because outside Scamp `205C` was never seen dead. It then cycled between the stone and the way back. [AI-362](../AI-362/README.md) |
| c51 | dead | 4 | 0 | Exterior opening 2v1: Scamp `2036` with `2039` running in from about 2,400. 116 dealt for 178 lost. AI-360 replay case. |

- **Combat before the failures was clean.**
  - c49: 17 kills at full health, with four kites that ended in kills.
  - c50: 19 kills and no HP lost at the end.
  - Neither run lost to a gate Scamp or a Dremora pair once inside the gate.
- **Summons have a clock.** `Oblivion.esm` gives the Caitiff's summons 20–45 s (Clannfear 45 s). The two full-Clannfear deaths (c31, c49) came 36.5 and 31.7 s after it appeared. Killing the caster also ends the summon.
  - New flags, off by default: `VIBQA_DUEL_SUMMON_WAIT` (do not walk into a fresh strong summon; guard until it expires; hint to the model) and `VIBQA_DUEL_CASTER_FIRST` (with its summon on us, strike the caster).
  - Codex extended `wait_out_summon` to all seven summon bases.
- **Same-cell entry (`VIBQA_DUEL_SAME_CELL_ENTRY`)** was not tested by these runs.
  - c50 took the Runed Portal (`000C529F` ↔ `000C6C2F`) 16 times, all during the AI-362 cycling, and never fought near it.
  - Both runs' Blood Feast `kite_door` ticks (c49 seq 9024, c50 seq 9623) came before any portal hop.
  - Both runs also hopped door `00085F69` in `85E4F`, so a second same-cell pair is in play.
- `tools/duel_survival.py` gains foe `caitiff_mage` (`00092D9A`, the gate's summoning Caitiff). The old `dremora_caitiff` (`00000FCE`) never summoned in 315 lab sessions.

### Group 14 (2026-12-22)

`consistent_14` (sig_c52–c54): the group 13 code plus `SUMMON_WAIT`, `CASTER_FIRST` and `RETURN_ATTACKER`. **0/3 gates closed.** None of the three new flags fired.

| Run | End | Model turns | Kills | Cause |
| --- | --- | ---: | ---: | --- |
| c52 | dead | 42 | 7 | Scamp `209B`, Blood Feast. The first duel timed out at 176 → 80, then the model reattacked at 80 HP. |
| c53 | dead | 68 | 9 | Rending Halls. A kite reached door `0001D118` at full HP, the crossing was vetoed, and `close_in` walked back into four Caitiffs. [AI-363](../AI-363/README.md) part A |
| c54 | dead | 47 | 6 | Scamp `209B`, Blood Feast. The kite was in contact for 288 ticks with `209C` keeping pace; 57.9 dealt for 246.6 lost. [AI-363](../AI-363/README.md) part B |

- **Rending Halls varies by run.** c38 met two Caitiffs there and killed both one at a time (lost 64, then 0). c53 met five Caitiffs and a summon.
- **Scamp `209B`** is the most common killer: 4 kills (two of them kited first) and 4 deaths.
- **Group 15** (`consistent_15`, sig_c55–c57) adds `VETO_HOLD`, `KITE_FUTILE` and the archetype change "after a timeout, heal above 60% health before reattacking".

### Group 15 (2026-12-22)

`consistent_15` (sig_c55–c57): group 14 + `VETO_HOLD` + `KITE_FUTILE` + the archetype change "after a timeout, heal above 60% health before reattacking". **1/3 gates closed (c57).**

| Run | End | Model turns | Kills | Cause |
| --- | --- | ---: | ---: | --- |
| c55 | dead | 95 | 13 | Solo Scamp `20C1`: every recoil window below half health went to a heal. [AI-363](../AI-363/README.md) part C |
| c56 | dead | 284 | 22 | Refused at the stone over `205C` (AI-362). Went back outside; a Scamp pair killed it in exterior `2109C`. |
| c57 | **gate closed** | 170 | 22 | `KITE_FUTILE` fired 4 times, all kills (one at 26.5 HP with no heal); `VETO_HOLD` fired twice, both kills. |

- Successes so far: c33, c36, c38, c57.
- Group 16 adds `MEND_RACE` and the VETO_HOLD floor fix.

### Group 16 (2026-12-22)

`consistent_16` (sig_c58–c60): group 15 + `MEND_RACE` + the VETO_HOLD floor fix. **2/3 gates closed (c58, c60).**

| Run | End | Model turns | Kills | Notes |
| --- | --- | ---: | ---: | --- |
| c58 | **gate closed** | 313 | 28 | Refused at the stone over `205C` (turn 190). It went back out and took the outside Scamps one at a time at full health (`206F`, `206E`, `2074`, `2072`, then `205C`), healing between fights, and returned to close the gate. This is the single-out play the user described, and the first recovery from an AI-362 refusal. |
| c59 | dead | 8 | 3 | An unusual turn-2 `move` made the opening a 4-foe duel. Timed out at 15.6 HP, then retreated from the Scamp in contact and died. [AI-363](../AI-363/README.md) |
| c60 | **gate closed** | 177 | 22 | `VETO_HOLD` ×2, `MEND_RACE` ×11, `KITE_FUTILE` ×2; every flagged fight ended in a kill. |

- Successes: c33, c36, c38, c57, c58, c60.
- Group 17 repeats `consistent_16` unchanged to measure consistency.

### Group 17 (2026-12-22)

`consistent_17` repeats `consistent_16` exactly. **1/3 gates closed; groups 16 and 17 on identical code: 3/6.**

| Run | End | Model turns | Kills | Notes |
| --- | --- | ---: | ---: | --- |
| c61 | dead | 54 | 7 | A timed carry-capacity drop (275 → 175) left it over-encumbered mid-fight. It re-engaged a Caitiff at 106 HP. The duel swapped from the Caitiff at 17/84 to a fresh Scamp three times. It fled outside at 28 HP, the Scamp followed, and it died. [AI-363](../AI-363/README.md) Part D. |
| c62 | **gate closed** | 183 | 25 | Lowest 25.6 HP (it won a full Scamp from 83.9 at t78). It healed or recovered magicka between most fights. |
| c63 | dead | 90 | 13 | A vetoed door hold stood 600 frames in a Scamp's sight (176 → 137, no cover found). It killed that Scamp at 137 → 54, then engaged the second, full Scamp at 68 and died with it at 14.9/80. [AI-363](../AI-363/README.md) Part E. |

- **Not one cause.** The winners also dipped to 5.4–25.6 and won fights started below full health. The deaths followed three different chains: a crowded opening (c59), a weak target dropped for a fresh one (c61), and a door hold under fire followed by a fight at 68 (c63). See [AI-363](../AI-363/README.md) and Codex's [c61.md](../AI-363/c61.md).
- New, default off, for the next group: `VIBQA_DUEL_FINISH_WEAK` (keep a near-dead target) and `VIBQA_DUEL_HOLD_PELTED` (end a door hold that is being shot with no cover).
- Successes: c33, c36, c38, c57, c58, c60, c62.

### Group 18 (2026-12-22)

`consistent_18` = group 17 + `FINISH_WEAK` + `HOLD_PELTED` + Codex's pursuit-heal guidance and prompt wording. **0/3.** None of the deaths came from those changes ([AI-363](../AI-363/README.md) Group 18).

| Run | End | Model turns | Kills | Notes |
| --- | --- | ---: | ---: | --- |
| c64 | dead, upper Blood Feast | 118 | 15 | Had the key. A summoned Clannfear killed it 17.6 s before it would have expired. AI-363 Part G (`SUMMON_SHED`). |
| c65 | dead, Blood Feast | 49 | 6 | A Caitiff at 6.8/84 went unstruck for 250 ticks: the last-hit line was 3.3, and guard and close-in flipped every tick. AI-363 Part F (`LAST_LANDED`, `GUARD_HYST`). |
| c66 | dead, Sigillum Sanguis | 152 | 21 | The furthest: on the stone's own ramps, against a summoner, its Scamp and a second Caitiff. No fix yet. |

### Group 19 (2026-12-22)

`consistent_19` = group 18 + `LAST_LANDED` + `GUARD_HYST` + `SUMMON_SHED`. **0/3.** Groups 16–19: 3 of 12 ([AI-363](../AI-363/README.md) Group 19).

| Run | End | Model turns | Kills | Notes |
| --- | --- | ---: | ---: | --- |
| c67 | dead, Corridors of Dark Salvation | 138 | 15 | Had the key. A blow beside the upper ring's lip stepped into the shaft: z 4299 → 2463, 123.7 → 9.3. AI-363 Part H (`SHAFT_GUARD`). |
| c68 | dead, upper Blood Feast | 146 | 15 | Had the key. Walked 840 into the ring, then 2v1 with two Caitiffs. One sat at 2.5 HP unstruck for 23 ticks at our dire health. AI-363 Part I (`LAST_DIRE`). |
| c69 | dead, Sigillum Sanguis | 154 | 20 | Summoner, Dremora and two summoned Scamps. "You are over-encumbered" mid-fight: Drain Strength 20 with 15 Dremora arrows in the pack. AI-363 Part J. |

- Two of the three died with the key on the upper ring, as c64 did. One at a time, a ring Caitiff costs 50–70 HP; the pair together costs 120–172.
- Group 20 (`sig_c70`–`c72`) adds `SHAFT_GUARD` and `LAST_DIRE`.

### Group 20 (2026-12-22)

`consistent_20` = group 19 + `SHAFT_GUARD` + `LAST_DIRE`. **1/3 (c73 closed the gate).** Groups 16–20: 4 of 15 ([AI-363](../AI-363/README.md) Group 20).

| Run | End | Model turns | Kills | Notes |
| --- | --- | ---: | ---: | --- |
| c70 | stalled, upper ring | 216 | 18 | Beat both ring Caitiffs, then wedged below the walkway's outer edge for 40 turns. AI-363 Part L (`RIM_GUARD`). |
| c71 | dead, upper ring | 130 | 17 | The kite stalled 174 short of the tower door and dealt 0 to a lone Caitiff for 100 ticks. AI-363 Part K (`KITE_STUCK`). |
| c72 | driver timeout | 106 | 13 | No verdict (no model reply in 120 s). |
| c73 | **goal met** | 222 | 21 | One ring Caitiff at a time (the other stayed 724+ off), a nine-turn heal back to 168, and a full heal before Sigillum Sanguis. |

### Group 21 (2026-12-22)

`consistent_21` (hash `afec200ab6de`) = group 20 + `KITE_STUCK` + `RIM_GUARD` + Codex's `ARROW_RESERVE` and `RING_ENTRY`. **1/3 (c74 closed the gate).** Groups 16–21: 5 of 18 ([AI-363](../AI-363/README.md) Group 21).

| Run | End | Model turns | Kills | Notes |
| --- | --- | ---: | ---: | --- |
| c74 | **goal met** | 139 | 19 | `kvatch_audit` PASS: 22/22 engaged attackers dead, min HP 64.3. 19 of 23 duels had no second foe within 400, and each of the first 21 started at full HP. The one real 2v1 was the last fight, the Sigillum Caitiff pair: `20D6` was killed first, then `20D7`. |
| c75 | dead, Blood Feast top | 137 | 19 | Sigillum: a kite toward the entry ended when its summoned Scamp expired. The next duel held mid-ramp, where a summoning Caitiff, its new Scamp and `20C2` met us (176 → 35). It escaped at 35 HP, but `20C2` followed and killed it. AI-363 Part P (`KITE_CARRY`). |
| c76 | dead, lower Blood Feast | 54 | 7 | Two pelted door holds at `0001D0E3`, then the model walked into a 2v1. AI-363 Part M (`CROSS_PELTED`). |

### Group 22 (2026-12-22)

`consistent_22` (hash `9114340a7609`) = group 21 + `CROSS_PELTED` + `DRAW_FRESH` + `VETO_STICKY` + `KITE_CARRY`, with Codex's AI-362 attacker-return objective live. **2/3 (c77 and c78 closed the gate).** Groups 16–22: 7 of 21 ([AI-363](../AI-363/README.md) Group 22).

| Run | End | Model turns | Kills | Notes |
| --- | --- | ---: | ---: | --- |
| c77 | **goal met** | 172 | 22 | Audit PASS 25/25, min HP 54.0. 24 of 27 duels had no second foe within 400. Sigillum was split: `20D6` was kited to the entry bottom, came alone and was killed, then `20D5` was fought alone. The one two-foe duel outlasted a summoned Scamp until it expired. |
| c78 | **goal met** | 213 | 26 | Audit PASS 33/33, min HP 24.0, against summoning Caitiff `2091` and its Scamps (355 two-foe ticks). 28 of 33 duels had no second foe within 400. |
| c79 | dead, lower Blood Feast arrival door | 48 | 7 | The arrival door was rejected because of one idle Scamp 1,932 outside, so it held the doorway with no crossing and three foes converged. AI-363 Part Q (`PRESSURED_RETURN`). |

### Group 23 (2026-12-22)

`consistent_23` (hash `8c5a19e0ae7f`) = group 22 + `PRESSURED_RETURN`, which never triggered. **2/3 (c81 and c82 closed the gate).** Groups 16–23: 9 of 24; groups 22–23: 4 of 6 ([AI-363](../AI-363/README.md) Group 23).

| Run | End | Model turns | Kills | Notes |
| --- | --- | ---: | ---: | --- |
| c80 | dead, Reapers Sprawl | 97 | 13 | Backed off the walkway while fighting the Sigil Keeper alone and fell down the shaft. AI-363 Part S (`EDGE_GUARD`). |
| c81 | **goal met** | 169 | 24 | Audit PASS 31/31, min HP 37.1. |
| c82 | **goal met** | 172 | 23 | Audit PASS 28/28, min HP 44.4. |

### Group 24 (2026-12-22)

`consistent_24` = group 23 + `EDGE_GUARD` + `KITE_OWN_SUMMON`. **1/3 (c85 closed the gate).** Groups 16–24: 10 of 27; groups 22–24: 5 of 9. c83 died to a second foe at 35 health; c84 fell down the Blood Feast shaft with every attacker dead ([AI-363](../AI-363/README.md) Group 24).
