# Goes back and forth through a door although the enemies follow each time

**Classification:** AI Play Issue / Tactics. Not a game issue. Seen on build 399.

## What was seen
`batch1_knight_087`, decisions 114 to 130 (The Brooding Fortress and Corridors of Dark Salvation, Oblivion Gate near Skingrad). Two Spider Daedra and their Spiderlings came through the door after Urzara every time. Urzara went back through it at once, five crossings in 17 decisions, with small steps back in between. Health was 163 of 358 after the first fight and 149 when Urzara stood and fought. That fight killed one Spider Daedra and cost about 1 health, with a healing potion and a heal in it. Magicka was full (188) from decision 116 to 129, and no heal was cast.

## How often (all `batch1_*` sessions)
- Crossings with an enemy within 700 units: 236. In 144 at least one of them was there again within three decisions, in 92 none was.
- Two or more such crossings in a row, with the same enemies: 38 times. Mean loss 47 health from the first crossing to three decisions after the last. Two ended in death within those three decisions (`batch1_knight_046`, `batch1_neutral_042`).

This is a count, not a comparison: what standing and fighting would have cost in the same places is not known.

## Likely cause
"Approach P1 (door) to funnel or disengage" (`situation_v1/options.py`) is offered whether or not the enemies near have already followed through a door. The fight code knows who has (`duel._followed`), the list of moves does not use it.

## Next
Say on the move, or drop it, when those near have followed through a door before, and offer the heal first when they are a moment away. Test on the 38 recorded cases before it is merged.

Script: counts from `events.jsonl` (place change with a living hostile within 700 units, the same reference near again within three decisions, crossings at most six decisions apart).

## Correction and what followed (same session, decisions 130 to 148)

- **Wrong above:** the fight of decision 130 did not kill a Spider Daedra. It ended as "outnumbered", Urzara left through the door, and a Spiderling that followed was killed. Both Spider Daedra (`FF004E08`, `FF004E09`) were still alive at decision 148.
- **It went on:** eleven crossings from decision 114 to 145. Health went from 342 (decision 131, after four healing potions) to 142 (decision 148). Of that, 140 was lost in one fight, which ended as "hopeless".
- **The time works for the enemy.** The fight results count what the opponent got back: 240 health at decision 131 and 86 at 133. Each pause at a door gives a Spider Daedra time to recover and to summon again.
- **The fight code does not know about these crossings.** `_followed` compares with where an enemy was left at an escape inside a fight. Doors taken as a move of their own are not recorded, so it still allowed an escape from two enemies that had already followed several times.

## Fixed in PR #147, live check pending

Two more deaths on the same day showed two more faults at doors, fixed together with this one.

**Does a door shake them off?** (crossings with an enemy within 700 units, all `batch1_*` sessions)

| | Crossings | Came again |
| :-- | --: | --: |
| None of them had followed before | 154 | 38% |
| One or more had | 86 | 86% |

Now who has followed is remembered, and a door offered as a way out says so. It stays on the list: the records do not show that fighting is safer there.

**A locked gate as the way out** (`batch1_neutral_093`, Morimath, King of Miscarcand). The gate `00022906` has a Very Hard lock. It was the way out of the fight at decisions 90, 92 and 98. The mark "locked" was taken away as soon as the door was in view without the word for its lock, and that word comes up to 77 frames late. It was lost 56 times in the recorded sessions, 51 times with no text on the screen. Now it needs evidence. And a door marked as locked is no way out any more.

**Stopped on the way to a door** (`batch1_knight_088`, The Brooding Fortress). Seven walks to the door of Sigillum Sanguis, 470 units off, each ended after a few steps because an enemy was near. With three or more enemies within 600 units 38% of 151 walks got there, and 71% of 42 runs. Such a way is a run now, unless the rule for enemies at the heels says that it would be fatal.

**Still open:** a `travel` in a pack has the same trouble (none of 26 arrived), but runs over a longer way cost more: 26 health each, and 13% were dead within three decisions. Not changed.

## Live (2026-12-28)

`batch1_knight_090`, decision 36, Sancre Tor: with two Faded Wraiths at 182 and 188, `travel` with `past_enemies` out through the door to the outside. Arrived with no enemy near, at 346 health. This session ran the code of PR #147. The way out was the planner's own choice, so it does not prove the new rules by itself. The note about followers, the locked doors and the run to a door in a pack have not been seen yet.

**Correction to the note above:** the locked doors *have* been seen live. `batch1_neutral_095` kept both gates (`00022906`, `00024E76`) marked as locked at 14 of the decisions listed between 87 and 139. Before the fix the mark was lost at the next prompt. Still not seen: the note about followers and the run to a door in a pack.

## The note about followers, live (2026-12-28)

`batch1_knight_092`, decision 109, Sancre Tor: the option to run to the Old Wooden Door `00096A34` said "[Wraith followed you through a door before and will most likely ...]". Urzara took it all the same, as the way on.

The run to a door in a pack was seen twice in `batch1_neutral_097` (decisions 10 and 11). Both ended early between the zombies, 137 and 71 health lost (see AI-876). Two cases are too few against the 71% of recorded runs.
