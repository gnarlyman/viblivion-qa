# The way out of the Realm of Peryite led into the lava

| Field | Value |
| --- | --- |
| **Domain** | Harness / AI play, walking |
| **Seen** | `batch1_knight_224` (t585-694, ended "stalled"), `batch1_knight_225`; incidents 636, 637, 642 |
| **Build** | 415 (not a game fault) |

## What happened

- Urzara had all five souls and had to go back through Magic Portal `000E7A92` (67327, 67977, 1063).
- The survey showed the right place and the right length of the way (about 22,100), but 74,500 as the distance. Each walk ended "stuck" on the lava shore, and out into the lava.

## Cause

- A walk to a door ends where the game sets one down who comes in through it (`skills.door_approach`, from the partner's data).
- The partner of this portal, `0001ECC6`, has a place of some room in its data: (2036, 1785, 7207), 93,000 from the portal. The quest moves people by script, so the game never uses it.
- `World._uncross` corrects such places, but leaves out doors that come only with their quest.
- It is the only door of the 4,538 in the data with this fault.

## Fix

A place farther than 500 from its door is not the spot before it. The walk then goes to the door itself: 66 points, 18,411 long, ending at the portal.

## Open

- A walk whose goal is far from every path still goes straight on from the last path point, here into lava.

## Seen live (2027-01-01, `batch1_knight_226`)

- From the shore (56881, 54761) one walk led to the portal, "arrived". Out through it, back to the shrine, quest done, reward Spell Breaker.
