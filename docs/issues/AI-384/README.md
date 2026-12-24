# AI-384: sitting down as asked, and four other things that cost her decisions

**Status: FIXED on 2026-12-24. Live check: see each part.**

## She could not leave a chair

- **Seen:** `shara_after_009`, decisions 40 to 57. Baurus says "Sit down". It took nine decisions to get the crosshair on the
  stool beside him, and then six more to walk on the spot.
- **Cause:** nobody gets up by walking. `PlayerCharacter::ProcessControls` lets a seated player use the chair again, with the use
  key, while there is nothing else to use under the crosshair. The harness refused that key because nothing was under the crosshair.
- **Fix:** the shim reports the state (`body.sit`), and the observation says `sitting`. Whatever is done on foot gets her up first.
  Stools and chairs are aimed at in the way beds are. If somebody sits on it, the answer says so.
- **Then:** `shara_after_010` never searched for a stool. She looked around for it ten times and the session stalled. `sit` now does
  it in one request: the free seat nearest to whoever asked, the next one if that fails, and it waits until the game has her seated
  (`play/seats.py`). The game data knows 5,500 chairs, stools and benches.

## "Lower" was sent as "higher"

- **Seen:** `life_01_011` before a sack, `shara_after_009` before the stool. Of the looks whose reason named a direction, half went
  the wrong way: 5 of 10 meant to go down, 4 of 6 meant to go up. A positive `pitch_deg` looks down.
- **Fix:** turns are asked for, and told, as `right_deg`, `left_deg`, `down_deg` and `up_deg`.

## "Completed" was taken for the goal

- **Seen:** `shara_after_008` claimed five times in a row that the goal was met. Every answer said `stop_reason: "completed"`,
  which was about the step.
- **Fix:** it says `step_done`.

## A wall near the goal, outdoors

- **Seen:** `shara_after_009`, twice before Luther Broad's door. Within 500 units she walks straight at things outdoors, and there
  was a wall. In 200 sessions 11 walks outdoors got stuck, 5 of them on the last 330 units.
- **Fix:** a straight walk that is stopped asks the paths for a way. This one had four corners. It replaces an older rule that did so
  for a second try at a door only.

## Things she cannot reach

- **Seen:** `life_01_011` spent twelve decisions on one sack: first from the floor above it, then from behind a beam. In 60 sessions
  `loot` searched 263 things and left 86 as out of reach. 22 of those ended with a missed aim.
- **Checked:** 140 containers were ever caught by the crosshair, none from more than 25 above it.
- **Fix:** a container on the floor below is not in reach, so the walk goes on down the stairs. After a missed aim indoors she looks
  once more from another side, if the paths lead there. `loot` names what it could not reach and why.
- **That look from another side did not work at first:** `go_to` found the way round and then aimed again from the same spot, as she
  was still within reach. A detour round somebody earlier in the walk also used up the one try. `life_01_015` stood in the foot of a
  staircase before its own trusted sack, where every look ends at the stairs, and set the sack aside. Now the way round is walked
  first (`tests/test_play_walk_world.py`). Not yet seen in a live game.
- **Open:** three ingredients on a shelf in the Chorrol Mages Guild fail in every session. Skipping the neighbours of something out
  of reach is no rule: of those within 40 units, 122 failed too and 27 did not.
