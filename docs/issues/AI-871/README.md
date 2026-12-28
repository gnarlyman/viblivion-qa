# Stepped back from single enemies in the middle of a pack, instead of running to the door

| Field | Value |
| --- | --- |
| **Domain** | AI Play Issue / Tactics, flight |
| **Status** | Open |
| **Seen** | `batch1_good_085` (Elara, level 31, build 398, code `be6c1779b87e`), turns 84â€“125, "The Battle for Castle Kvatch" |

## What happened

- Turn 84: ran 130 m past seven Daedra to the body of Berich Inian for the guard house key. The run cost **9 health** (447 â†’ 438).
- Turn 85: took what was on the body. 9 enemies within 100â€“550 units. `fight_outlook`: "To kill all 10 would â€¦ cost you about 2619 health. You have 438".
- Turns 86â€“90: five `retreat` in a row, each from another single enemy ("pull & isolate â€¦ away from 9v1 pack"). Each ended in `danger` after 1â€“2 s, at the first scratch.
- The door to the Chapel Undercroft, where the run had started, was only tried at turn 99, with 337 health. That run was broken off twice (117 health lost). Dead at turn 125.

## Measured

Last 40 career sessions, 256 retreats:

| End | Count | Seconds | Health lost |
| --- | --- | --- | --- |
| `danger` (first scratch) | 162 | 1.3 | 9.8 |
| `retreated` | 74 | 4.2 | gained 6.8 |
| other | 20 | | |

45 of the 58 retreats from four or more enemies ended in `danger`. Of four chains of four or more retreats, three are in sessions that ended in death (`batch1_good_083`, twice `batch1_good_085`).

## What the rule should ask

Stepping back from one enemy makes room only when the others are not in reach. When the fight costs more than the character has and a way out is known, the first move is the run to that way out, past the enemies, at once and without breaking off for a scratch.

### 2026-12-28, a second case, and the first part fixed

`batch1_knight_084`, decision 48: `attack` with 378 health against four to six Daedra outside the Chapel Undercroft, the door 133 units away at the start. 78 seconds, 68 blows taken, eight healing potions, dead 1,260 units from the door.

- The fight code has a way out for this: two or more on her and losing, then through the nearest door, and whoever follows is fought alone. It had worked one minute before (decision 45: one Clannfear followed and was killed).
- After it all four that had been on her were marked as enemies that a door does not shake off, though one had followed. So the way out was barred in the next fight.
- Recorded: 17 deaths against two or more enemies in 176 sessions. In two of them the wrong mark barred a door in reach (this one, and `batch1_good_038` with 127 health, 160 units), in `batch1_good_083` possibly.
- 18 of 88 runs to a door ended because another enemy of the same pack came near.

Fixed in PR #143: an enemy counts as a follower when it turns up in another place than where it was left; a kill after an escape renews the three escapes of a place; the run goes on past the rest of the pack.

Still open: back-steps from single enemies in the middle of a pack, and a run to a way out farther off than 1,200 units (the case above, `batch1_good_085`).

### 2026-12-28, second part fixed

- 659 recorded steps back: with three or more enemies within 600 units (163) 72% ended under a blow within seconds, and three moves later 35 health were gone. With one or two near they cost none on average.
- PR #144: a step back is not offered with three or more that near. The door the character came in by is offered as a run past the enemies, as far as the game reports it. It was missing because the list of what is near ends with the twelfth thing.
- Live so far: `batch1_knight_086`, decision 32, left a fight through a door ("outnumbered"), one enemy followed and was killed alone (343 to 257 health). It was the first escape of that session, so it does not show the change of PR #143 yet.

Correction: the second part is PR #145, not #144.

## Live check, 2026-12-28 (sessions with PR #143 and #145)

- **No small steps back in a pack:** `batch1_knight_087` and `batch1_neutral_093` took 12 decisions with three or more enemies within 600 units. None was a step back.
- **Run out:** at decision 117 of `batch1_knight_087` Urzara, 163 health, three enemies within 130 units, ran for the door (37 units) and was through for 2 health. The move was already on the list as "Approach P1", so the new line was not needed there.
- **Not seen yet:** a second escape from the same enemies after one of them has followed (the change of PR #143), and the new line itself.

**Second escape seen (corrects "Not seen yet" above):** in `batch1_knight_087`, Urzara escaped at decision 116 from `FF004E08` and `FF004E09`, another one followed and was killed. At decision 130 a second escape from the same two was allowed, and the Spiderling that followed was killed (health 149 before, 148 after, with a potion and a heal). The old rule would have refused it. The gain was small: both Spider Daedra lived and came after Urzara again (AI-873). The new line "Run back out" itself has not been chosen yet.

## The line "Run back out" in play (2026-12-28)

Chosen twice since the fix:

- `batch1_knight_087`, decision 156: chosen at 98 health with 40 m to go. Died on the way.
- `batch1_neutral_093`, decision 96: stopped on the way by the rule "it keeps up with you", 298 to 242 health.

Two cases are too few to judge the line. The first one was chosen late, not wrongly built.
