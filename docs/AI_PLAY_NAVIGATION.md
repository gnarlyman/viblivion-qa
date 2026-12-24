# Navigation: what the feature will do

**Status:** 2026-12-24. Step 1 is built and has passed four full Kvatch runs in a row, see
[Where step 1 stands](#where-step-1-stands-2026-12-24). Steps 2 to 5 are proposals. Issue:
[AI-368](issues/AI-368/README.md).

She names a place, a person or a thing. The feature takes her there by a way that is known to be walkable, and comes
back with one of three answers: she is there, a fight stopped her, or she cannot get there and why. Everything that
needs to move her uses it: quests, looting, shopping, foraging, retreating, following someone, stepping up to a fight.

## Why

Walking is the largest cost in every run. Eight passing Kvatch runs (`full1` to `3`, `set1` and `2`, `rt1`, `7`, `8`):

| | |
|---|---:|
| Decisions in all | 1,371 |
| Asking to walk somewhere | 491 |
| Steering by hand: move, look, inspect | 243 |
| Arrivals that took a single request | 32 of 134 |

How 730 walks ended in nine runs, `rt2` included:

| End of the walk | Share | Is something in the way? |
|---|---:|---|
| Arrived | 46% | |
| Cut off by our own timer (8 seconds) | 21% | No |
| An enemy came near | 15% | Sometimes |
| Stopped at a trap warning | 12% | Hardly ever: 8 health lost over 91 stops |
| Wrong floor, stuck, no aim, locked, fell, no route | 5% | Yes |

So two different things are wrong. **Most stops are our own doing.** And the few real failures are bad: she walked off
edges in `rt2` (172 health), in `c84` (fatal), in AI-273 (fatal) and in AI-287 (131 of 144 health).

In the open world she does better (71% of arrivals took one request), but fails in the same ways.

## What she will do

**One request, one trip.** She goes until she arrives. Time spent is no reason to stop while she gets nearer.

**She only walks where she can.** Before a leg is walked it is known that there is ground to stand on, that it is not
too steep, that nothing solid is in the way and that she fits. No leg is a hope. If the last stretch cannot be checked
yet, because that part of the world is not loaded, it is checked when she comes near.

**She goes round things.** Furniture, rocks, fences, bodies, people standing in a doorway, an open door leaf. A person
who moves is waited for or stepped around.

**She deals with doors.** Doors are part of the plan, not a surprise on the way. See [Doors](#doors).

**She keeps up with a target that moves.** See [Targets that move](#targets-that-move).

**She knows floors and places.** The way may lead through other rooms, up a tower, or outside and in again. She plans
it as a whole, as the quest marker does, and does not head for a point that is only near on the map.

**She takes the map when that is sensible.** Far places she may fast travel to, she does. Then she walks the rest.

**She respects danger without stopping for it.** She keeps to the safe side of a trap (step 1: of plants and mines, whose
reach the game's scripts tell; blades, darts and gas come with step 3), waits out a flame or a swinging
blade, and walks on. She stops only for one that has really hurt her. Deep water, lava and long drops are not ways.

**She keeps the quest first.** An enemy that bars the way, or comes after her and can get to her, is fought. Any other
does not end the trip. After a fight the same trip goes on by itself. See
[Enemies that cannot get to her](#enemies-that-cannot-get-to-her).

**She ends up ready to act.** In front of the door, beside the chest, at speaking distance, with the thing under the
crosshair. Arriving where she cannot use it is not arriving.

## What can change her mind on the way

The user: "does this mean when she decides to go somewhere she will ignore everything else like enemies and such? she
need to be able to retarget mid traversal." The old timer did give her a look around: after 641 of 1,916 walks that it
cut off she asked for something else. So the look around stays, and only the timer goes. It is taken many times a second,
also while she is at something beside the way, and the trip ends, for her to decide anew, when

- an enemy is within 700 units on her level, or farther off and on its way to her, see
  [Enemies that cannot get to her](#enemies-that-cannot-get-to-her)
- the trip has cost her 30% of her health, she is hit while under 60%, or something unknown hits her
- she fell. She is asked once she has landed
- the quest moved on, so that the goal may be out of date
- someone speaks to her, or another menu opens
- she came into another place, the way is blocked, or she gets no nearer

## Things beside the way

The user: "if there are chests, bodies, harvestable plants, will she grab those too? or will she just mindlessly seek the
destination". On six recorded runs she walked past 38 to 172 of them. She now takes them in passing, without a decision
for each, and walks on. The answer at the end lists what she took.

| | |
|---|---|
| What | Bodies, chests, loose supplies and plants that can hold something she still needs and that are hers to take. The same judgement as `loot` and `gather`. A lock that is no crime to pick is picked if her skill is enough |
| How far | Up to 500 units aside, on her level, when she is beside it. Each thing once |
| Only over known ground | What is within reach (100 units) needs none. Else the whole way there within 64 units of the path network, or over gentle open country where there is none. Without that she fell 700 units down a tower's shaft for a chest on the other side (`stop_a_s2`) |
| Not | With an enemy within 1,500 units, hurt, swimming, within 300 units of a trap, through a shut door, or on a walk that is part of a fight or a flight. Not on the way to a living person either: they may walk off, a shelf does not |
| Did not get there | After 5 seconds she walks on. A deliberate search may still try it |
| The quest first | All stops of one trip together take 45 seconds at most |

A whole room or field is still searched with `loot` and `gather`, when she decides to.

## Targets that move

People walk about, enemies charge or flee, a guide leads the way. The trip is to the target, not to the spot where it
stood when she set out.

- **She aims at where it is now.** Its place is read several times a second. The way is bent when it moves a little, and
  planned anew when it has left the way, changed floor or gone through a door.
- **She meets it.** For a target that walks steadily she heads for where it will be, not for its heels.
- **She does not run after it for ever.** If she gets no nearer for about ten seconds, she says so: "he is faster than you
  and heading for the market". What to do then is the player's choice.
- **When it goes out of sight,** she goes to where she last saw it and on through the door it took. If the game still knows
  where it is, she keeps going there. If it cannot be found, the answer names the last place and the time.
- **How near she stops depends on why she came.** To talk: at speaking distance, in front, weapon away. To follow: a few
  steps behind, never in its way. To fight: at the reach of her weapon. To retreat: the target is a safe place, and it is
  chosen again when an enemy cuts her off.
- **If it dies, vanishes or turns on her,** the trip ends at once with that as the answer.

A target can also move the other way: into her path, or straight at her. Then it is not a target but someone in the way,
and is stepped around, or it is a fight.

## Enemies that cannot get to her

It is hostile, it sees her, it wants to kill her, and there is a drop, a wall or a floor between them. She must not stand
there and aim at it.

**Today** such an enemy is let go when the game says it has no way to her and it is not coming nearer. In `shara_kv_rt7`
and `rt8` the longest wait for an enemy over 350 units away was 9 seconds. The gap: the game may say there is a way when
it is a long one that nobody takes. In `shara_kv_set2` she held her shield up for 45 seconds towards an enemy 611 units
above her, out of sight, with the game's "can reach" at yes.

**What counts is whether the two are getting together,** not what the flag says. All Kvatch runs, 985 moments with an
enemy 300 to 1,500 units away:

| Its height above or below her | Beside her within 8 seconds |
|---|---:|
| Up to 150 units | 283 of 520 |
| 150 to 250 | 41 of 85 |
| Over 250, and it sees her | 11 of 48 |
| Over 250, out of sight | 13 of 332 |

So the test is height, not distance, and not much whether it sees her. An enemy within a storey of her level is on its
way, and is met with the shield up: of 79 such that ended a walk 73 came.

| The enemy | What she does |
|---|---|
| Up to 250 units above or below her, or near and getting nearer | Stops the trip, gets ready, and fights it where she has the better ground |
| More than 250 units above or below, whether it sees her or not | Walks on. At every step it is checked whether that has changed |
| The same in a fight, and for 8 seconds neither got nearer nor did she hurt it | Leaves it and walks on, looking where she goes. Her own wounds do not keep her there |
| The same, and it shoots or casts at her | Does not stop while she can bear it. Later (step 3) with a way out of its sight where there is one |
| Shoots at the only way she can take | Runs through if she can bear it. If not: another way, or her own spell if it reaches, or `no way` with that reason |
| Stands where her trip leads anyway | Goes on. The fight comes when they meet |

The 8 seconds were tried on 1,979 recorded fights. They end 164 of them, 137 of which were not won. In the other 27
the enemy came down later, and then it counts again.

- "Can it get to me" and "can I get to it" are asked separately, of the real ground, and again when either has moved.
- She never walks up to an edge to get nearer to it, and never leaves her way for it.
- It counts again the moment it does find a way and comes.

## Doors

The game knows for every door whether it is open or shut, whether it is locked and how hard, and whether it leads to
another place. She has to know this before she sets out, not after she has walked into it. Today the shim reports only open
or shut. Locks are read off the screen when she stands in front of one, so that has to be added.

| What is in the way | What she does |
|---|---|
| A shut door | Walks up, stands clear of its swing, opens it once, waits until it is open, goes through |
| A door that is already open | Walks through. Never presses it, that would shut it |
| An open door leaf across the way | Goes round it, or shuts it if there is no room |
| A door that leads to another place | Uses it when the trip goes through it. Never by accident |
| Locked, and she has the key | Opens it with the key |
| Locked, and she can pick it, and it is no crime | Picks it, if that is quicker than the way round |
| Locked, too hard for her, or a crime to open | Takes another way. If there is none: `no way`, with the door and what it needs |
| Opened by a lever, a button or the story | Uses the lever or button if it is known. Otherwise `no way`, with that reason |
| Someone standing in it | Waits a moment, then steps around or asks them to move by walking up to them |
| Shut again by someone while she is on her way | Opens it again. After the third time it is reported |
| An enemy behind it | Opens it only if the way goes through it, shield up, and fights in the doorway |

A door has a price in the plan, a locked one a higher one. So she takes the open archway beside a locked door, and does not
walk around the whole castle to avoid opening a shut one.

## Indoors: furniture and other low things

She looks straight ahead, so a crate, a bench or a table at knee height is not in her view, and nothing in her data says
it is there. She finds it by walking into it.

- In 726 indoor steps that got nowhere, a door was beside her in 29%, a chest, barrel or crate in 12%, and other furniture
  in another 12%. While she walks freely a crate is that near in under 1%.

**So the check has to be as wide and as tall as she is,** from the ankles to the head, not one ray at eye height. The game
does it that way for its own characters: rays at step height and at head height, in the middle and on both sides
(`PathHigh::CastSmoothingPicks`). She goes round a table, between chairs only where she fits, and steps over what
is low enough. She does not climb on furniture. If something she wants lies on a shelf or behind a counter, she goes to
the spot from which she can reach it.

## Outdoors: off the network, hills and slopes

The path network covers roads and places. In the open country there is often none: in 43% of the outdoor steps there was
no point of it within 700 units.

| Distance from the network | Outdoors, steps that got nowhere | Indoors |
|---|---:|---:|
| On it, under 64 units | 0.2% | 0.7% |
| 64 to 150 | 0.3% | 2.7% |
| 150 to 300 | 1.1% | 4.4% |
| 300 to 700 | 5.1% | |

**Slopes.** The game lets her walk up to 47 degrees (`bhkCharacterController::fMaxSlopeDefault`). The recordings agree:

The speeds are from 160 sessions, 148,169 steps in all.

| Uphill | Speed, units a frame | Steps recorded |
|---|---:|---:|
| Flat | 5.7 | 46,272 |
| 10 to 20 degrees | 5.3 | 11,462 |
| 20 to 30 | 4.9 | 4,440 |
| 30 to 40 | 4.5 | 1,432 |
| 40 to 50 | 4.1 | 316 |
| Over 50 | slides or crawls | 47 |

But she fails where the straight line to the goal is steep: 62% arrive when it is level, 32% when it rises more than 40
degrees. She heads up the face instead of looking for the way round. So:

- Off the network the way is searched over the real ground, in short steps, with height, slope, rocks and water known.
- Up to 45 degrees is a way, and costs a little more than level ground. Steeper is a wall. The game draws the line there
  for its own characters too.
- A hill is taken by its gentle side or in a zigzag, even when that is three times as far.
- Downhill the limit is the drop, not the slope: no step down that would hurt her, and no slope she would slide off.
- She gets back on the network where it leads her way, and leaves it as late as she can.

**Done so far, 2026-12-24:** the height of the land comes from the master file. The leg up to the network and the leg from its
end to the goal go round ground that is too steep ([AI-390](issues/AI-390/README.md)). Rocks and water's edge are still open.

## What else the recordings show

All 35,934 recorded walks from 2,576 sessions, by all players, were read for this.

| Gap | In the data | What she will do |
|---|---|---|
| Far away in one go | Over 3,000 units: 5% arrive at the first request. Under 300: 87% | One trip, however far |
| Another floor | Over 300 up indoors 35% arrive, over 300 down 38%, same floor 81% | Plan by stairs and doors, never by height |
| Hurt on the way | 809 walks ended in a sudden loss of health, 9,600 in all, far more than falls cost. 43 deaths while walking | Know what hurts her: a trap, a foe behind her, a burning floor. Get out of it, then go on |
| There, but cannot use it | 661 times. Books 34%, chests and levers 53% arrive | The goal is a spot from which it can be used, in reach and in sight |
| Going in circles | 507 strings of eight or more walking decisions without arriving, 5,630 decisions. 63 goals missed ten times or more | Report it after the third try, with what was tried |
| The same bad spots | 339 spots where walks failed in four or more sessions, 4,097 failures | These are the test set |
| Closed at night | 94 of 146 locked doors were met between midnight and six | Say that it opens in the morning. Wait, or do something else first |
| Water | 1,550 walks ended swimming, 184 short of breath | Bridges and banks first. Swim only to a known way out, and never under |
| Interrupted by a menu | 372 walks. Someone spoke to her, or a message came up | Deal with it and walk on |
| Steering by hand | 8% of 6,453 hand moves went nowhere | Hardly any left |

**Not in the data as a cause, but known from the game.** She will have to notice each of these and say so: she carries too
much to walk, is knocked down, paralysed or sitting, the game holds her during a scene, a guard stops her, the target was
removed or is not there yet, a door opens from one side only, a ladder or hatch has to be used, a gap has to be jumped, a
companion or someone she leads cannot follow.

## What it answers

| Answer | Comes with |
|---|---|
| `arrived` | What is under the crosshair, ready to use |
| `fight` | Who bars the way. The trip is kept and goes on afterwards |
| `no way` | The reason in one line, and what would change it: "the only way is through the Citadel Hall Door, which needs the Sigil Keep Key" |

There is no `timeout`, no `stuck` without a reason, and no trap warning that hands the wheel back.

## How it finds the way

The game already does this for every character in it, with its real walls, floors and doors. We have been keeping a
poorer copy: the path network read from the master file, without the ground between its points, and repairs for each
place where that failed. The feature asks the game instead.

1. **The whole trip.** The game's search across places gives the doors to pass, with locks counted. It is what draws
   the quest marker (`PathLow::BuildLowPathForActor`, `AStarWorld`).
2. **The way through one place.** The game's search on its path network (`AStarGrid`).
3. **Each leg, checked against the real world.** Can she stand there (`PathHigh::CheckActorStandpoint`)? Can she get
   from this point to that one (`CanActorMoveBetweenPointsClose`)? What does a ray hit (`TES::Pick`)? These see
   everything solid that is loaded, also what a mod or a script put there.
4. **While walking, the next few steps again.** People and doors move. What is ahead is checked a few times a second,
   and the leg is bent around whatever has come into the way.
5. **Off the network,** for a chest in a corner or a plant on a hillside, short checked steps are searched the same
   way. If none lead there, that is the answer.

The master file's network stays for places that are not loaded, and to compare with.

**This finds game bugs too.** Where the game says "walkable" and she is stopped, or the other way round, one of them is
wrong. Each such place is recorded with its position, as a lead for the port.

## What we have learned, as rules

| Learned from | Rule |
|---|---|
| 21% of walks cut off while still going well | Stop for lack of progress, never for time |
| 91 trap stops, 8 health lost | A warning steers. Only real damage stops |
| AI-273, AI-287, `c84`, `rt2`: walked off an edge | Never walk a straight line over ground that was not checked |
| Five decisions made during one fall | While she falls or a door loads, wait. Do not ask the model |
| AI-331, AI-333: rock lips in a cave | Where the way is a single chain, step up or jump. Do not plan around it |
| AI-329, AI-365: network with islands and gaps | The network is a help, not the truth. The ground decides |
| AI-341: a bed inside a tent, 91 units away | Come from the side it can be reached from |
| AI-269, `nat_01_zn`: gates pressed twice, or pushed her aside | Read whether a door is open. Stand clear of its swing |
| AI-374: fought through a shut door | A shut door between her and the goal is opened |
| AI-315, AI-326: swam along a harbour wall for 40 walks | Water is a way only with a known way out of it |
| AI-369, AI-376: the game's "can reach" flag was out of date, or meant a way nobody takes | Go by whether the enemy is getting nearer |
| AI-376: the game runs while her code thinks | Plan ahead of her feet. Never stand still to think |
| AI-378: 46 trips through the same two doors | The same trip without anything new in between is reported |

## What it cannot promise

- **"Shortest" and "always".** It can promise that a way it takes is walkable as far as the world is loaded. It cannot
  promise the shortest one, or that no one steps into it.
- **Unloaded ground.** Far outdoor legs are planned on the network and checked on the way. Now and then she will turn
  round.
- **Timing puzzles.** Moving platforms and pillars that must be crossed at the right moment are for later. She will say
  that this is what stands in the way.
- **Riding.** She walks and swims.

## How we get there

Each step is useful by itself, is tested before the next, and can be switched off. For step 1: `VIBQA_TRIP=0` gives the
single walks back, `VIBQA_WAYSIDE=0` trips without stops on the way, `VIBQA_STAND_OFF=0` fights that wait for ever.

| Step | What changes | Done when |
|---|---|---|
| 1. Stop stopping | The timer, trap warnings and enemies that do not come no longer end a trip. Useful things beside the way are taken in passing. She keeps to the safe side of a trap. Shut doors are opened on the way, a moving target is followed, and an enemy that is not getting nearer is left | The same trips as before with fewer requests, and no more health lost |
| 2. Ask the game | The shim answers "can she stand here" and "can she get from A to B" for the player | The answers match what happened on recorded walks: ways she walked, walls that stopped her, edges she fell from |
| 3. Checked ways | Each leg is checked before it is walked, at her full width and height. Furniture is gone round, hills are taken by the gentle side. No more straight lines into the unknown | No fall in all test trips. Steering by hand almost gone |
| 4. Whole trips | Rooms, floors, doors, locks and the map in one plan | One request from the gate's entrance to the Sigil Keep, apart from fights |
| 5. One way to walk | Looting, shopping, foraging, retreating and following use it. The old repairs are removed | The old code is gone: some 100 tuned numbers in `skills.py` alone |

**Step 2 is the open question.** The game's ready-made check for a straight walk (`CanActorMoveBetweenPointsFar`) only
answers for a character that is chasing the player. The smaller checks under it look general, and have not been tried for
the player. The one for obstacles needs a helper box around the character (`spAvoidBox`), and it is not known whether the
player has one. If they do not work, steps 3 and 5 need our own rays, cast the same way, which is slower to build. Steps 1
and 4 do not depend on it.

## Where step 1 stands, 2026-12-24

**Full Kvatch runs in real time,** all from `shara_kv_01_t00644`, build 357. `rt7` and `rt8` are the old walking.

| | `rt7` | `rt8` | `tr3` | `tr4` | `tr5` | `tr6` | `tr7` |
|---|---:|---:|---:|---:|---:|---:|---:|
| Result | passed | passed | **stalled** | passed | passed | passed | passed |
| Decisions | 142 | 156 | 122 | 100 | 101 | 103 | 98 |
| Requests to walk | 56 | 57 | 28 | 35 | 35 | 32 | 32 |
| Moves by hand | 28 | 26 | 36 | 3 | 2 | 8 | 8 |
| Walks cut off by our own timer | 12 | 12 | 0 | 0 | 1 | 1 | 0 |
| Stops at a trap warning | 10 | 14 | 0 | 0 | 0 | 0 | 0 |
| Health lost, lowest | 639, 87 | 720, 91 | 346, 125 | 749, 106 | 727, 98 | 826, 101 | 657, 107 |
| Falls | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

- `tr3` gave up in front of an open gate. That is fixed (see "An open door" below), and `tr5` and `tr6` both went through the
  same gate.
- The code moved between them: `tr3` and `tr4` ran on one version, `tr5` and `tr6` on the next, and the last fix (a wait
  on purpose) came after. `tr7` ran on the final code.

**How it works now**

| File in `src/vibqa/play/` | What it does |
|---|---|
| `trip.py` | One request is one continuous walk. The walkers' own timer rests. At every step `heed` asks: is an enemy coming, has the trip cost 30% of her health, did the quest move on, does she get anywhere, is there something beside the way? `past` lets her walk on past a trap. After a fall she lands before she is asked |
| `wayside.py` | Finds and takes what lies beside the way. `footing` allows only ground that the path network vouches for |
| `reach.py` | `apart`: over 250 units up or down. `stands_off`: apart for 8 seconds and neither nearer nor hurt, so she lets it go |
| `skills.py` | `go_to` and `travel` make trips, `_go_to` and `_travel` are the single walks. A shut door under the crosshair is opened before she walks into it, and watched while it swings. Falls and enemies are noticed while aiming |
| `hazards.py` | Routes avoid plants and mines. The broken spike trap at Kvatch no longer counts |
| `gather.py`, `loot.py` | Picking a plant, or a loose thing, waits half a second instead of three. Locks may be picked on any quest |

She gets nowhere when she sees no new ground for 8 seconds, or comes no nearer for 45 and a little more when it is far (10
if the target is moving away). Time she stands still on purpose does not count. After something blocked her, ground she has seen counts as new again, so that she can walk
back out of a dead end.

**Tried in real time**

| | Before | Now |
|---|---:|---:|
| Requests for the climb to the Blood Feast door, three saves, script that never fights | 14 without arriving, 11, 10 | 11, 3, 3 |
| Requests from the gate to that door with the real player | 18 and 20, and 15 moves by hand each (`rt7`, `rt8`) | 5 and 8, and 0 and 2 moves by hand (`tr1`, `tr2`) |
| A sweep of 12 foxgloves | 102 s | 74 s, same yield |

- In the first save an enemy follows her all the way, so most walks stay single.
- `tr1` and `tr2` ran on an earlier version (`kvatch_trip_4`). They were stopped half way, when the review showed that
  an enemy charging her was not noticed while she stood at something beside the way.
- No falls in the three live rounds since `footing` was added. The last round ran on the present code: seven short
  scripted games, no errors.

**Reviewed three times** by an independent agent. The first time it found 12 faults, the second time 6 more, one of them
brought in by a fix: a trip made of 8 second legs forgot what had blocked it. That is why a trip is one continuous walk now.
The third time it drove the real walkers through a small world with walls, doors and a path network, and found 9 more. All
nine are fixed and have tests (`tests/walk_world.py`, `tests/test_play_walk_world.py`):

| What went wrong | Before | Now |
|---|---|---|
| Back out of a dead end of 2,100 to 4,800 units | Cut off after 8 seconds. Every next request ran in again, 9 of 9 | 1 request |
| A plant on the way, more than 2,200 units from where she set out | Ran over it | Plans again when it comes into sight, 440 units away |
| Rocks in open country | Her three remedies were for the whole trip. Stuck at the 7th or 8th | Each rock gets them |
| A person who took a few steps and stopped | "As fast as you, let it go" | Goes by the last 5 seconds |
| Stuck far past a locked house | "The locked door is in the way" | Only a lock met within 700 units is blamed |
| A free walk round something large, over 30 seconds | Ended. 16 of 2,485 recorded walks that did arrive | 45 seconds and more when far. None of them |
| A target under water, with `go_to` | Nobody looked at her air | Asks once when it runs low |
| A door that fell shut behind her | Pushed against it | Opened again |
| Waiting for a door | Spoiled the step clear of its leaf | Counted right |

Two more came up while fixing these. At a fence across the way her own step to the side gave her the remedies back, so she
went to and fro for two minutes and never tried the jump. And an enemy on the floor above kept her from opening a door.

**An open door is a place to stand, not a thing to aim at.** `tr3` opened the gate to the Sigil Keep, asked to go to it,
and searched for it with the crosshair for 23 seconds. She walked in and out of the doorway, was told it was probably
behind bars, and gave up in front of an open gate. The reference point of these gates lies 213 units to the side of the
way through and 248 above the floor. 11 of 49 walks to an open door had ended like that. Now:

- she goes to the doorway, on the floor, and stops there. She does not touch the door, that would shut it
- the player sees the distance, direction and height of the way through, not those of the reference point
- a door that had barred a walk says so once it is open: "It barred your way to 00085FA4 before: go there again now"

**People who walk about,** tried live on 2026-12-24 with a script that only asks to go to them, in seven saves (`meet_b_*`,
`meet_c_*`). Every person was reached with one request but one, who took two.

| Save | The person | Request |
|---|---|---:|
| `nat_01_zp_t00663` | Walked all the time, 1,021 units ahead | 369 frames |
| `nat_01_zn_t05121` | Walked all the time, 761 ahead, other floor | 380 |
| `nat_01_zj_t00481` | Walked up the stairs towards her | 282 |
| `nat_01_zj_t00680` | Walked down the stairs, then stood | 708, now 477 |
| `nat_01_zx_t02929` | Stood, then walked | 1,152, now 142 |
| `nat_01_zg_t05270` | A few steps, then stood | 385 |
| `nat_01_zza_t03600` | Stood behind another guard | 226, then a second request |

The first round showed three faults, all fixed:

- She had the guard under the crosshair at 92 units, and turned back to a shelf for ingredients, three times over.
- Between any two things on one shelf she went back to the path, because the shelf itself is off the path network.
- Picking up a loose thing had her stand there for three seconds.

**A wait on purpose is not getting nowhere.** At the entrance of the Blood Feast she lets a patrol pass, for up to ten
seconds. `tr5` and `tr6` both ended that walk as a timeout after eight.

**Known gaps**

- Someone who stands exactly between her and the person she wants is not stepped round. Once in 426 recorded walks to a
  person.
- The broken spike trap `00085F71` in the Citadel Hall fills the way to the second hall door (`00085F74`). The path network
  does not know that. `rt8` and `tr3` got stuck there, near -305, -403, 2280. For step 3, and one for the fixed set of
  trips. "Stuck" should also name what she stands in front of.
- Only stops beside the way are checked for ground. Every other walk can still cross an edge the network does not know,
  until step 3.
- An unlocked door that belongs to someone is opened on the way without asking whose it is, as before.
- `open_door`, used outside trips, still waits three seconds without looking.

## How we will know it works

**A fixed set of trips,** run in real time, from saves we have. Most come from the 339 spots where walks failed in four or
more sessions: the climb and the halls at Kvatch, the caves, houses and city gates. Added to them: the lips in Sideways
Cave, the platform in the Imperial Subterrane, Fallen Rock Cave's door, Anvil harbour, the bed in the tent, the raised gate
at Skingrad, the crowded Grey Mare, a person on the way to market, an archer on a ledge, a steep hill with a way round it, and twenty ordinary
trips.

| | Now | Aim |
|---|---:|---:|
| Requests per arrival, Kvatch | about 3 | 1, plus one for each fight |
| Arrivals with a single request | 24% | 90% |
| Steering by hand, per Kvatch run | about 30 decisions | under 3 |
| Falls that cost health | 1 in 9 runs | none |
| Decisions in a Kvatch run | 142 to 202 | about 100 |

Then a full Kvatch run, and a new character's first hours in the open world, where there is no known way at all.

## Decided by the user, 2026-12-23

1. **Fast travel:** she takes the map whenever it is allowed and the place is over two minutes away on foot, unless she is
   out to forage, loot or train on the way.
2. **Locked doors:** she may pick any lock that is no crime to open.
