# "Get away" leads back through the door to the enemies just left

**Domain:** AI play, flight (`play/getaway.py`, `play/duel.py`, `play/reach.py`). Found by incident 623.

## What happened
`vanilla_new_good_056` (Brienne) walked out of Vanua (`01001850`) away from five undead at t189, through Wood Door `01001857` into the Shrine of the Crusader, the place the quest asks for. One Dread Zombie (`FF005C60`) followed. At t190 `retreat` from it took the nearest door: straight back to the other four. The note there said "Dread Zombie alone came after you ... the others are not with it", with three of them within 500 units. Brienne lost 161 of 316 health in that step and died in Vanua a minute later.

The rule "a door does not shake off whoever followed through one" was there, but it only knew of enemies left by the escape step itself, not by a walk through a door.

## Fix
- `reach` notes at every change of room which enemies were about: they count as left behind there, however the character came through the door.
- `duel.escape_door` takes no door to a room where enemies were left within the last 3,600 frames.
- The note after an escape counts the other enemies on this side.

## Evidence
150 recent sessions of six careers: `retreat` led back to the room just left 17 times. All 17 ended in "danger", none in "escaped"; with two or more left there it cost up to 197 health. Tests: `tests/test_play_getaway.py`.

## Open
- Earlier in the same incident (t179 to t185) the walk to the shrine was "stuck" three times among six undead on a walkway, with 340 health each and healing themselves.
- "no cure for Astral Vapors" keeps magicka from coming back; the plan used potions for it.
