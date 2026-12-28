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
