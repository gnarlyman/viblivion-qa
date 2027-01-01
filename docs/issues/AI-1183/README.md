# Traps and enemies that do not let go of a walk (Fanacas)

**Domain:** AI play (harness), `play/reach.py`, `play/swings.py`, `play/nav/traps.py`. Incident #566, `batch1_good_216`.

## What was seen
Elara, in Fanacas, 18 decisions without progress and 28 blows by traps in a quarter of an hour.

1. **The flag of the game flickers.** A Vampire Sorcerer stood behind a gate. `can_reach` came on 46 times, for up to 25 seconds, and the enemy came to her not once. Each time threw away the settled "no way between you", so `travel` ended with `hostile_near` and `attack` with `unreachable`.
2. **The heights of the falling blades held for one size only.** `swings.FALLS` was measured on the five blades of the Test of Perception, which are 1.63 times as large as made. The other 65 of the 70 in the game never come up so far, so the sign "up, go" never came: she waited 900 frames before each, then ran under it.
3. **She waited below one blade for the next.** They hang in pairs, 96 or 128 units apart, and she waits 150 before one.
4. **She healed and got ready for fights below a blade.** They were not known as areas that hit again and again.

## Fix
- `reach`: once it is settled that an enemy has no way, the flag alone is not believed for a minute. New ground broken, nearness, an opened door, or a way on our own map still count at once. Measured on ten sessions: the flag came back to 11 such enemies, 4 of them came, all noticed 194 to 1,007 units before they were beside her.
- `world`/`hazards`: each scripted trap now carries its size and turn. `swings` scales the heights with it.
- `swings`: only the next blade counts (and one so close behind it that there is no room between). Below a blade she does not wait, and takes as short a step as is needed to stand clear of both.
- `nav/traps`: a falling blade is an area that hits whoever stands there, so she leaves it before anything else.

## Evidence
Recorded hits: none farther than 40 units from a blade, 242 looks at 70 units with the blade down and no hit. Simulated corridor with the recorded rhythm: 21 starting times, both ways, both spacings, no hit.
