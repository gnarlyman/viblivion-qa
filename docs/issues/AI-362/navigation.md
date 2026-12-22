# AI-362 · Return to the missing attacker

**AI Play / goal navigation. Verified in c58 with the flag enabled.** The opt-in planner gives
the guide and travel action the same destination after the player tries to take
the stone with a confirmed attacker still alive.

## What the recorded run shows

Group 13, `sig_c50`, build 323, frozen trial `8471f06d`. The player reached
[the Sigil Stone](c50_at_stone_refused.png) at full health. The finish check
correctly refused activation at model turn 186. Of 27 attackers, the game had
shown 26 dead. Scamp `FF00205C` had aimed a spell at the player at log turn 1644
(seq 1631) in `00021082`.

At [model turn 196](c50_turn196.png) the recorded target was Runed Portal
`000C6C2F`. The player chose to head uphill. The frame shows the corridor.
The reference comes from the observation immediately before the action.
Of 507 driver calls, 492 carried a reminder for this Scamp. In 429 calls the
reminder gave only the area, and **no call gave a return door**.

The game reported the Scamp again on the high bridge, including at log turns
20567–20571, 22457–22520 and 22526–22592. At [the last observation](c50_bridge.png)
it had 70/80 HP at `[3197, 19652, 2103]`, 5,084 units away and 2,281 below
the player. The creature was in the observation list and out of view.
The exterior pathgrid connected the lower landing `000220A0` to that position
in 26 waypoints over 9,775 units. It gave no connected walk from bridge
door `00033B65`. Both landings share the name “Plane of Oblivion.”

## Replay checks

The [planner](../../../src/vibqa/play/attacker_route.py) combines an interior
floor route with a previously crossed reciprocal door and an exterior walk.
It reads the target position from the existing attacker ledger. The following
checks use the recorded observations and the installed game's door and pathgrid
records.

- Across the whole run, before applying the refusal and time limits, the
  prototype found a route with a nearby first door on 416 of 428 interior
  model records with this exterior attacker outstanding. Twelve had no route.
  The same condition occurred zero times in `c06`, `c33`, `c36`, `c38`,
  `c49` and `c51`.
- Starting at the actual refusal, all 64 recorded decisions from 187 through
  250 had a route. At 196 the new advice was to activate the targeted portal.
  At 251 the override expired. The Scamp remained on the required-kill list.
- Starting from the stone and substituting the reciprocal landing after each
  planned activation yielded all seven legs below. At the lower exit the
  planner offered the local walk to the Scamp's last position. This checks
  route continuity. It leaves physical traversal and combat unverified.

| From | Activate | Land at |
| --- | --- | --- |
| Sigillum Sanguis | `0001DAB1` | `0001DAA4` |
| Blood Feast upper ring | `000C6C2F` | `000C529F` |
| Blood Feast | `0001D4F0` | `00085FA4` |
| Corridors of Dark Salvation | `00085FA0` | `0001D581` |
| Blood Feast | `0001D109` | `0001D11B` |
| Rending Halls | `0001D11A` | `0001D127` |
| Blood Feast lower floor | `0001D0E3` | `000220A0` |

## Treatment and limits

`VIBQA_DUEL_RETURN_ATTACKER=1` enables this only for `kvatch_sigil`.
The default is off. A refusal starts one 64-model-turn search. This is an
initial budget for the descent and exterior walk. Repeating the refusal
does not extend it. The player still chooses each move and activates
each door. Travel toward an attacker cannot be offered as an escape.

[Tests](../../../tests/test_attacker_route.py) cover guide and travel agreement,
the same-cell portal, an unreachable high bridge, changed sightings, previous
attempts, missing death evidence, a second attacker, the deadline and the
disabled control. Only observing death clears the existing ledger entry.

## Live check in group 15

**The return route worked. The player died before clearing the attacker.**
In `sig_c56` on build 323, trial `cd0d91c482d0`, the same Scamp `FF00205C`
aimed a spell at the player at log turn 1645. The player targeted the stone at
model turn 202 and left voluntarily. This did not start the override. On the
next visit [activation was refused](c56_t12543.png) at model turn 252.
Every subsequent driver prompt (253–284, 32/32) carried `attacker_search` for
that Scamp. The search still had 33 turns available at the last decision.

| Model turns | Recorded action and outcome |
| --- | --- |
| 257, 261, 263 | Used `1DAB1`, the same-cell portal `C6C2F`, then `1D4F0`. |
| 268, 270, 275 | Replanned through `85FA1`, `1D104` and `1D118`. An extra activation at 272 stayed in Rending Halls. |
| 277 | Used `1D0E3` to reach lower exterior `21072` with 176 HP. |
| 278–280 | Travel followed changing coordinates. The player came [within 604 units](c56_t13472.png) of `205C`, then engaged another Scamp, `206F`, and killed it. |
| 283–284 | Travel stopped for `2074`. It aimed a cast at sequence 13976 and `206E` did so at 13985. [The player died](c56_t14205.png) in the fight. |

Both new Scamps were within 300 units in 103 physical after-observations.
The session ended with **25/28 confirmed attackers dead**. At log turn 14523,
`206E` had 24 HP, `2074` had 80 HP and `205C` had 65 HP over 5,100 units away.
The route demonstrated a return to the correct exterior and updates to the
moving target. This run ended before the player could kill the target.

An offline replay checked for an outstanding attacker when the stone was
first targeted at the end of a model action. This would have offered the
route at model turn 160 in c50 and 202 in c56. It never triggered in the
five wins c06, c33, c36, c38 and c57. The frozen controller still requires
an activation attempt. This replay cannot predict combat after an earlier departure.

### Why the return became a two-Scamp fight

Both Scamps turned hostile **during travel**, before the chase. Model turn
283 started near `[1639, 18570, 2422]`. The updated last sighting of
`205C` was `[2138, 20257, 2104]`. The 28 walking steps took the player
1,289 horizontal units southeast. The distance to that fixed destination
grew from 1,788 to 2,640. Scamp `2074` became hostile at log turn 14210
and `206E` at 14218. The [last travel step](c56_t13904.png) at 14219
recorded the first aimed cast. The next model action was combat.

Replaying the exterior pathgrid from this start and goal produced a
6,781-unit route with 21 waypoints. The closest points on its segments
passed within 32 units of `2074` and 679 of `206E` at their initial
positions. Those are projected clearances. The actual walk stopped early.
Excluding nodes within 600 horizontal units of either Scamp left no
connected route in the bounded search. The shorter fallback ended with
an unverified 488-unit drop. A candidate for testing is to stop the
approach when the first idle foe turns hostile and draw it back before
the second wakes.

### Why the original Scamp still counts

At [log turn 1645](c56_t1629.png), `205C` changed action 2 → 3 and
spent 10 magicka while facing within 2° of the player. The gap was 1,203
units, including 853 vertically. The recorded line of sight was zero.
The [ledger](../../../src/vibqa/play/attackers.py) counts this aimed cast
even if terrain stops the projectile. The frame shows the hillside.
The cast evidence comes from the adjacent observations.

The same single cast qualified in c50, c52, c53, c54 and c56.
In each of those runs the first timeout attributed to `205C` includes
**two targets**. The duel trace tracks `205C` for 450 ticks (80 → 75 HP)
and `205D` for 152 ticks (75 → 4.4 HP). The reported 75.6 damage is the
sum of both reductions. The original Scamp still had 75 HP.

In c30–c33 the Scamp attacked in sight at close range and died. The
traces for c49 and c55 show one `stuck` result each for `205C`. c57 had
two. All four attempts reported zero damage dealt or lost. There was no
duel ending on this reference in c51. In c36, c38, c49, c51, c55 and
c57 there was no qualifying attack by that reference.
Targeting it or fighting it does not by itself put it on the ledger.
Keep the requirement to kill a confirmed attacker. On the return in c56,
the vertical difference fell to 16 units at the closest approach. The
initial height difference alone cannot establish permanent inaccessibility.

## Live check in group 16

**c58 completed the return trip and closed the gate in one life.**
On build 323, trial `a02fdf5f9b2b`, the player faced the [same refusal](c58_t11137.png)
at model turn 190. The next 55 decisions (191–245) carried `attacker_search`
for `FF00205C`. The player used the same seven return doors as c56 and
reached the lower exterior through `1D0E3` at turn 219 with 176 HP.

The recorded driver prompts show the planner supplied that route. All 55
walkthrough instructions named `FF00205C`. All 35 travel actions matched
the proposed `route_step.approach`, and each of the seven return crossings
followed an instruction to activate that specific door. The extra activation
at 213 was local to Rending Halls. These records establish what the model
was shown and which actions it chose.

At turn 221 the player was within 604 units of the Scamp, near the same
spot as c56. This time, `206F`, `206E` and `2074` became hostile separately
at log turns 12755, 13175 and 13664. The player killed them at model turns
222, 227 and 230, then killed `2072` at 239. The guide kept updating the
moving target. At model turn 245, with ten decisions left in the search,
the player [killed the original Scamp](c58_t14519.png) in `00021081`.
The log first records `dead=1` at turn 14830 with 104.131 player HP.
The [body remained in view](c58_t14602.png) and the override cleared by
the next decision.

All 29 confirmed attackers were dead when the player [took the Sigil Stone](c58_t15798.png)
at log turn 16170. The gate closed at 16172 with 171 HP. This verifies
the complete route with `VIBQA_DUEL_RETURN_ATTACKER=1`. The default is
still off. The outcomes in c56 and c58 show that the return can expose
the player to additional attackers. [Group 16 audit](../AI-363/group16.md).

## Persistent last sightings after the group 21 freeze

With `VIBQA_DUEL_RETURN_ATTACKER=1` for `kvatch_sigil`, the session now supplies
`unresolved_attackers.objective` before the stone refusal too. It names the
oldest outstanding reference or the active search target. The first foe row
always describes that reference, even if six other actors fill the local list.
Each row carries a `last_seen` observation with the cell ID, position, HP when
sampled and elapsed game seconds from the world-frame counter. A clock that
goes backwards has no usable age. A new sighting without HP does not inherit
the previous health reading.

The objective survives a cell change or loss of hostility. Deal with immediate
danger first. Only confirmed death resolves the reference. The existing
64-decision route override still starts on refusal and its deadline does not
erase the objective. No duel or target-selection rule changed.

Replaying build 323 physical observations with the new reminder gave these
results. These are offline checks of decision inputs, separate from the
recorded drivers' choices.

| Session and model turn | Objective | Last cell and position | HP | Age in game seconds |
|---|---|---|---:|---:|
| c50 after 186 | FF00205C | 00021072 [3197, 19652, 2103] | 70 | 827.8 |
| c58 after 190 | FF00205C | 00021072 [−803, 18436, 2360] | 80 | 783.4 |
| c58 after 244 | FF00205C | 00021081 [−5850, 17157, 2070] | 80 | 0 |
| c58 after 245 | Cleared on observed death | — | — | — |
| c76 after 52 | FF002092 | 0001D0C8 [259, −464, −250] | 80 | 0 |

In c76 both attackers were present. The first was Scamp `FF002092`
(`0002D802`). The second was `FF002094` at 84 HP. Between the two door
holds, the turn 51 evade ended after 20 frames when `FF002094` triggered
`hostile_near`. Compare [the first hold](c76_t3497.png), [the evade](c76_t3499.png)
and [the second hold](c76_t3519.png). Neither attacker needed a search. This case tests the
distinction between a navigation objective and the immediate combat choice.

### Group 22 prompt check

The first live objective reached all three drivers on build 323, frozen
trial `9114340a7609`. In each case the reference was `FF002039`, with
80 HP and age zero. The cell ID, rounded actor position and HP matched
the observation immediately before the decision.

| Session | Driver turn | Prior log turn | World frame | Observation cell | Actor position |
|---|---:|---:|---:|---|---|
| c77 | 4 | 67 | 868 | 0002107C | [1115, 1270, 290] |
| c78 | 5 | 66 | 852 | 0001E896 | [1089, 1238, 290] |
| c79 | 4 | 65 | 852 | 0001E896 | [1089, 1238, 290] |

The cell is the player's cell when the actor was sampled. Exterior actors
can stand across a cell boundary. These checks establish delivery and
accuracy for a nearby attacker. The cross-cell return and older sightings
are separate checks.
