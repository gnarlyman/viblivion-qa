**AI Play Issue.** `vanilla_new_evil` (level 12-13) died five times in the street battle after the Kvatch gate was closed (sessions 030, 031, 032, 035, 036). It was won in 037.

## What happened
- The other careers won this battle at level 5-9 on the first try, against Scamps and one or two Caitiffs. At level 13 there are four Clannfears (180 health each) and a Flame Atronach.
- In 035 and 036 there were about 25 visits through the city gate, and almost no blow was struck. A Clannfear with 36% health stood there for 20 minutes. Each visit cost 30 to 150 health.
- `duel` gave up as `outnumbered` three times after 42 frames with no swing (`ESCAPE_MARGIN`, `ESCAPE_MAX` 3 per cell). The other visits ended by choice: the texts say "OVER BUDGET ... split them through a door first", and the ways out rank first.
- 037 was won because one enemy was killed on each of four visits (decisions 112, 134, 138, 141), with healing outside between them. What is hurt stays hurt, and what is dead stays dead.

## Tried from `vanilla_new_evil_036_t04943` (build 407)
| Way | Runs | Result |
| --- | --- | --- |
| `ESCAPE` on | `lab_kv3` | one swing, left, nobody killed |
| `ESCAPE` off, fight to the end | `lab_kv5`, `6`, `7`, `8`, `9` | 2 won (198 and 55 health left), 3 died; the first duel killed one enemy in 4 of 5 |
| `ESCAPE` and `CORNERED` off, leave below 55% | `lab_kv10`, `11`, `12` | 3 died: `duel` only gave back at 25 to 33 health of 229, too late to walk to the door |

`lab_kv4` stalled through a fault of the test driver and does not count. Few runs: this shows a direction, not a rate.

## Causes
1. **Fight layer.** The question asked at a door is "can I beat all of them?". With a door behind her and healing outside it should be "can I finish this one and still get out?". For the fight layer plan, with AI-1082.
2. **Preparation asks for nothing new.** After three deaths in one place the part is set aside for `prepare_kvatch`. Its targets are fixed numbers from a level 8 character (Blade 46, 176 health + 18 for each time set aside). Session 034 began at 95 of 100, mended armor, brewed a few potions, was "ready" and went back. Nothing asks whether she could now win the fight that killed her, though `prospects` can price it (128 s, about 1,050 health). `career.py` must not change for now (H-528).

Nothing is built yet.

## 2026-12-31: Veyrala's death in Benirus Manor (`vanilla_new_evil_049`, build 415)
Two ghosts in the basement, health 265 -> 0. What the trace shows (`duel_trace.jsonl`, `strikes`):

| blow | damage at the start of the manor | damage at the end |
|---|---|---|
| tap | 6.4 | 2.5 |
| lunge | 33 | 12 |
| power | 36 | 12–14 |

- **Tapping only.** In the last fight 75 of 79 blows were taps. One power blow or lunge did as much as four taps.
- **Stamina used up.** It stood at 15–40 for the whole last stretch, and damage falls with it. The taps kept it there.
- **The blade wore down** over about 380 blows in the manor and was never mended in between.
- **No end to a lost fight.** In 5,491 frames Veyrala went from 200 health to 0, and the ghost from 206 to 103. The result says "losing" only after the death.
- **Leaving was cut short before that.** For 20 decisions (230–249) Veyrala walked to the door upstairs and was stopped by `hp_drop` or `hostile_near` each time, 16 to 52 m from it. Only one of those walks ran past enemies.

For the fight layer plan: choose blows by damage per stamina and time, let stamina come back, and compare both health bars during the fight, not after it.

**Correction to the note above (same day)**
- Two blades were used. The first column of the table is the Debaser. From decision 228 on it was the Blade of Woe (194 blows, two fights): taps fell from 4.2 to 2.5, lunges and power blows stayed at 9–14. How much of the fall is wear and how much is stamina was not separated.
- Of the 20 decisions 230–249, five were walks to the door upstairs (0001496E), and all five were cut short. None of the five ran past enemies. The one walk that did went to the Sealed Portal.

## Brienne, `vanilla_new_good_043`, died 2026-12-31 16:24 (Howling Cave, two Dread Zombies)

| turn | health | what |
|---|---|---|
| 420-423 | 241 → 219 | leaves the Lower Galleries by the door; one zombie follows, alone |
| 424-426 | 226 | `heal` (partial), then `retreat` twice; the zombie is 104, 230, 246 units away |
| 428-430 | 226 → 204 | `travel Necromancer`: back through the same door, to the second zombie |
| 431-433 | 204 → 136 | `retreat` three times, each "danger", 23 health lost each time |
| 434 | 112 | `travel Necromancer` again, with both beside her |
| 435 | 112 → 38 | the first `attack`: 5,334 frames, 24 swings, one zombie down to 46 % |
| 437 | 0 | dies on the way out |

With both on her she took 54 % off one zombie for 74 health. Alone with it at 226 health she would very likely have won.

**What the fight layer has to answer:** a pursuer that came through the door alone is the fight to take, there and
then. A retreat that does not shake it off costs health and wins nothing, so after one of those the choice is between
fighting and leaving for good. A step of the plan does not lead back to the enemies she has just left.

### Brienne, Howling Cave: two deaths in a row from the same two enemies (2026-12-31, build 415)

| Session | Started from | Decisions | Death |
|---|---|---|---|
| `vanilla_new_good_043` | - | 437 | turn 437, two Dread Zombies (`FF0033C5`, `FF0033C6`) |
| `vanilla_new_good_044` | `043_t28418`, a save taken with both zombies close by | about 25 | the same two zombies |
| `vanilla_new_good_045` | `043_t27261`, one save further back, chosen by the career itself | playing | left the cave area at 346 health, fast travelled to Skingrad |

What the records show (`situation/choices.jsonl`):

- 044, turns 8-23: health went from 143 to 14. The character chose the door between the two cave halves 5 times (turns 12, 14, 16, 18, 23) and "Get away from" 3 times (10, 11, 21, each time `danger`). The offers themselves said that a zombie follows through the door and that one side is a dead end.
- The only attack in 044 (turn 9) ended `hopeless`: the offer said the zombie healed as fast as it was hurt with this weapon.
- 043, turns 425-433: "Get away from" 5 times while health fell from 226 to 136; the first attack came at 38 health (turn 435).
- Both times the way out to The West Weald (about 250 m) was tried once and broken off by `hp_drop`: 044 turn 8, 043 turn 437.

Two questions for the fight layer plan:

1. When an enemy cannot be killed with what is in hand and follows through doors, short retreats only cost health. The one useful move is to leave for good, early, and to keep going when hit.
2. A save taken with enemies close by leads straight back into the same death. The career's step back to an older save worked, at the price of one more death.

## More evidence (2026-12-31)

- **`vanilla_new_evil_053`, died 01:32:03 UTC, turn 275** (quest "Lifting the Vale", near The Sentinel, cell `00004494`), against a Brown Bear and a Will-o'-the-Wisp. 277 health were gone in about 40 s. 106 of them went in two retreats that led nowhere: both enemies are as fast as the character, and the card for the retreat had said "costs about 7 health".
- **`batch1_good_208`**, Moss Rock Cavern, against a Skeleton Champion and a Wraith: the same kind of retreat, and the Champion followed out of the cave to Roxey Inn.

So two things belong to this row: when to leave (early, or not at all), and the price shown for a retreat from somebody who keeps up with the character.

## 2026-12-31: what `retreat` did, and the getaway (#444)

With an enemy within 500 units, 168 sessions: `retreat` (410) lost 3.5 health a second and was rid of them in 5 %. `evade` 2.4 and 9 %. `travel` past enemies 0 and 46 %. A door 98 %. Of 720 retreats none that began beyond 200 units gained distance. Brienne (047, turn 238) and Veyrala (055, 056) died in such retreats against the ogres of Pale Pass.

#444: new `play/getaway.py`: through a door that they reach first, else a run along the paths. In the game lab, from the save of Veyrala's ogre: 84 to 1,834 units. Brienne in the Serpent's Trail: through the door in 52 frames, then 386 to 1,650 units.

**Open:** when to break off a fight at all, stamina and power blows; the price of the offer `retreat_from_hostile` in `situation_v1/options.py` is still a guess.

## `rt_play` companion to #444 (2026-12-31, PR #446, `210fdcf4`)

- `src/vibqa/rt_play/moves.py`: updated `leave_*` label to `"Get away from {called}: out by a door or a run along the paths"`; added `retreat_pointless(seen)` and filtered pointless non-plan `retreat` moves (`leave_*` and `retreat_from_hostile`) after `blocked`, `"kept up with you"`, or `retreat_failing` **before** `_no_lost_cause()` so `attack` stays available when no escape exists. Door crossings with `followed_by` stay eligible.
- `src/vibqa/rt_play/pilot.py`: forwarded `retreat` hints (`escaped`, `danger`, `blocked`) into `since_plan`, persisted `_no_getaway` across intervening actions (e.g. `heal`) in the same cell while those foes remain alive, and cleared it on `escaped`, foe death, cell change, or `invalidate_planning`.
- Verified: 361 targeted tests, ruff clean, replay-gate 32/32 + 4/4, `_CHECKED_BY` overlap 0, full 8-shard suite (8,784 passed, 6 skipped, 0 failed across 373 files), and 67 passed on `main` (`210fdcf4`).

**Another case, 2027-01-01, `vanilla_new_evil_064` t78-83 (Darkfathom Cave, died).** Two Clannfears (180 health each) against 289 health. In the last fight Veyrala dealt 125.5 and lost 349.5 (`duel_trace.jsonl`, `margin` -510), partly by reflected damage. The only Restore Health potion was drunk. At 102 health, without magicka, the fight went on. At about 64 health a row of staggers began (`act` 8), and no step was possible any more until death.

Open question for the rule: a fight in which more is lost than dealt should be broken off while the character can still move (here above 100 health, nearest way out checked first), not at a low health mark. Two enemies with stagger blows make the low mark useless.

## Veyrala, `vanilla_new_evil_069`, died 2027-01-01 03:53 (Fallen Rock Cave, two Skeleton Champions and one Wraith)

| turn | health | what |
|---|---|---|
| 394-395 | 306 -> 204 | one Skeleton Guardian killed |
| 396 | 190 | `heal` refused, "unsafe" |
| 397 | 190 -> 298 | one Skeleton Champion killed |
| 399 | 298 | the walk to the quest's goal ends at the next Champion |
| 400 | 298 -> 0 | `attack`, "tactical", 5,118 frames, 14 swings: dealt 336, lost 385, two potions drunk |

Near the end three enemies were at hand, with 204, 306 and 337 health left. The trace's last `margin` was -898.

From reading the code: the way out of a fight against two or more (`ESCAPE`, end "outnumbered") asks for a door within 1,200 units, and "hp_low" does not leave while an enemy is within 250 units. So deep in a cave nothing ends a fight that is being lost. Not checked step by step for this fight.

## Data point 2027-01-01: a fight to the death with 90 magicka unused
`vanilla_new_evil_071` (Veyrala, Darkfathom Cave, Spider Daedra `FF005923`): 2,860 frames, 19 blows taken, health 319 to 0, magicka 90 of 90 from 64 health to the end, `mend: ["ok", 0, 0, 20]`, nothing drunk. `mend_ready` wants every foe beyond its reach + 20 or blocking, recoiling or staggered; this one stood 100 to 250 away all the time.
Measured over the last 130 sessions, fights that cost 80 health or more with a heal spell at hand: 18 ended at low health or death, 6 of them without one heal, 5 of these with a potion instead. So it is rare, and a question for the fight redesign: near death, with magicka left and no window for seconds, a heal under blows may beat a raised shield.

## 2027-01-01: what each blow earns and costs (measured, six careers, one enemy alone)

From `duel_trace.jsonl`. Low = Veyrala 040–072, Brienne 030–053, Mograsha 025–049. High = Elara 195–216, Urzara and Veyra 195–218. Counted from the start of the blow until she is free again, at most 2.5 s.

| move | enemy is | low: lost / dealt | ratio | high: lost / dealt | ratio |
|---|---|---|---|---|---|
| lunge | idle | 13.8 / 39.6 | 2.9 | 4.4 / 58.3 | 13 |
| lunge | in his follow-through | 12.2 / 33.8 | 2.8 | 3.7 / 47.0 | 13 |
| power | reeling (recoil) | 6.8 / 40.1 | 5.9 | 1.3 / 71.2 | 54 |
| power | staggered | 4.6 / 32.9 | 7.2 | 1.3 / 47.7 | 36 |
| jab | in his follow-through | 2.5 / 7.5 | 3.0 | 1.4 / 16.5 | 11 |
| block | winding up | 3.7 / 2.3 | 0.6 | 1.5 / 9.0 | 5.9 |

- A block costs little, but earns only when the enemy reels from it, which is roughly two blocks in five (power blows on a reeling or staggered enemy, divided by blocks; an estimate). One whole cycle of block and counter then gives about 17 dealt for 6 lost: **a ratio of about 2.8, the same as the lunge.**
- 84 % of what the low three lose to blows they answered with one of their own comes from both swings beginning in the same observation, mostly at the end of a lunge from outside reach. It is not a swing begun against a wind-up already seen: those are 5 %.
- **So no other choice of blows clearly wins these fights.** What separates the two groups is strength. This speaks for the other half of this issue: which fight to take, in what state, and when to leave it. It is no proof: the moves were not chosen at random.

**Veyrala, `vanilla_new_evil_072`, died 12:54 UTC** against Havilstein Hoar-Blood (Dark Brotherhood contract). 246 health against his 242, and a companion, who was killed. One heavy potion drunk, magicka 7 after three heals. From 144 to 0 in 3.4 s: eight hits of 18.5, each from a swing of its own, 0.3–1.0 s apart. Such quick chains are usual for armed people (median of 156 enemies 0.8 s, shortest 0.2–0.3 s), so this is not a sign of a game fault. She went into an even fight at ten in the evening, awake enemy, without the sneak attack or poison an assassin has.

## Case: Veyrala 080, Fallen Rock Cave (2027-01-01, t333-348)

Four undead (Wraith, Faded Wraith, Skeleton Hero, Skeleton Champion) at 187 of 319 health and 6 magicka. The plan's `heal` ended `unsafe` after 18 s, and the next step ran past all four. In the last fight (47 s) 311 damage was dealt and 334 taken; six healing potions were drunk. Magicka rose from 5 to 85 and no healing spell was begun: `others_clear` forbids it while a second enemy is in reach. The heal costs 20, so four casts stayed unused at death. The forecast at the end was -710.

Open: whether a weak heal is worth a blow when death is sure otherwise, and whether one should turn and fight the lone pursuer (the Faded Wraith was 1,800 units ahead of the others for 50 s) instead of running back through all four.

## 2027-01-01: what bad flights have in common (634 flights, 140 sessions)

| how the flight ended | flights | bad within six decisions |
| --- | --- | --- |
| rid of them | 264 | 2 |
| the enemy kept up all the way | 143 | 18 |
| danger, no reason given (struck while running) | 60 | 10 |
| through a door, one came after her | 54 | 1 |
| no way off | 17 | 4 |
| stuck at a door | 7 | 3 |

Flights from an enemy that keeps up are the largest group of the bad ones, many after 100 to 180 steps of running. Question for the owner of the flight rule: after how many steps without gaining ground is turning round the better choice?

## 2027-01-01: what bad flights have in common (634 flights, 140 sessions)

| how the flight ended | flights | bad within six decisions |
| --- | --- | --- |
| rid of them | 264 | 2 |
| the enemy kept up all the way | 143 | 18 |
| danger, no reason given (struck while running) | 60 | 10 |
| through a door, one came after her | 54 | 1 |
| no way off | 17 | 4 |
| stuck at a door | 7 | 3 |

Flights from an enemy that keeps up are the largest group of the bad ones, many after 100 to 180 steps of running. Question for the owner of the flight rule: after how many steps without gaining ground is turning round the better choice?

**2027-01-01, two deaths, sorted by cause**
- `batch1_good_231` (Elara, Fetid Grove, step 444): two Grummite Deathdealers of more than 800 health each. The armor was broken and could not be mended, because the enemy followed through the door twice ("Pull & isolate" parted nobody). In the last 38 steps of the trace she was staggered nearly all the time (`act` 8) and went from 189 to 40 health with full magicka: no moment to heal. She had started that fight with 399 of 499 health.
- `vanilla_new_evil_118` (Veyrala, Deep Bramblepoint Cave, steps 551-555): fled from five enemies through a door with 32 magicka left, met an Ogre behind it and fought it at once. 15 blows, 3 heals, then no magicka. The Ogre had 169 of 520 health left. Open question: does anything weigh the magicka left for heals before such a fight begins?

## 2027-01-02: Urzara's death in Knifepoint Hollow (`batch1_knight_245`, steps 634-638)

One Mended Flesh Atronach at a time (two in the room), 465 health to 0 in 520 turns.

- Steps 634, 638: Urzara did not leave one spot for most of both fights ((4379,261,-386), then the corner (1333,1428,-258)).
- In the corner most turns were `duel_recover`, with 11-25 health lost in each blow taken.
- Each heal gave 23, each blow took 15-25. Magicka was at 166-200 of 200 through the last 90 turns, at 11-90 health.
- `retreat` worked once (16159-16187, about 100 health healed on the way), then Urzara stood still to heal and the atronach was there again 15 turns later.

Bad reasons: no step out of the corner, and the magicka left over.

## 2027-01-02: Veyrala's death in Rending Halls (`vanilla_new_evil_131`)

350 health to 0 in about 38 seconds against five Daedra at once, the Xivilai with 260 health each.

- Several pieces of armor were broken. The repairs before it had each ended after one click: AI-1311.
- 90 magicka was left over in the last 30 seconds. Three healing potions were drunk.

Bad reason: the armor. Open as before: magicka left over while health falls.
