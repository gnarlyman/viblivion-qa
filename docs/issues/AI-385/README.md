# AI-385: the way out led through a wall

**Status: FIXED on 2026-12-24 and checked live.**

## Seen

- `shara_after_012`, decisions 194 to 225. She had the last book, and the way to Tar-Meena began at a door of the Sunken Sewers
  that no path reaches. The nearest path point is 798 units from it. She walked into the wall three times.
- She found the other way out herself. In the Elven Garden Sewers the public exit was 2,200 units away, behind a wall again.
  Another three walks, and back into the Sunken Sewers. 30 decisions without a step forward, then I stopped her.

## Cause

The paths of an interior can fall apart into parts that no walk joins. The Elven Garden Sewers have two, and the way from one to the
other leads through the Sewer Waterworks. The harness knew this for goals inside a building (the towers behind the Oblivion Gates).
For a goal outside it only counted doors.

## Fix

- `floorroute.ways_out` follows the parts from door to door until it is outside. It takes only doors that a path leads to. Somebody's
  rooms and locked doors come last, and a door is left out when it is a crime to open or two walks to it have failed.
- Surveys, the steps she takes by herself, and the way out before a trip by map all use it. `survey exits` lists the door where the
  way outside starts first, and says so.
- An exit in sight that stands on another part is reached by the chain of doors too.
- When a walk to something on another part gets stuck, the answer names the doors that lead there.

## Checked

- **The recorded surveys again:** from five places on her way through the sewers, "Tar-Meena" now leads through the Waterworks to the
  exit, four doors from the Sunken Sewers.
- **Every interior of the game:** 2,018 parts of cells with four path points or more. In 1,411 both plans start with the same door.
  In 98 the old plan started with a door that no path from there reaches, and now does not. In 59 both work and the new one is shorter
  or avoids private rooms. For 450 there is no way out along mapped paths, and the old plan still answers.
- **Time:** a survey takes 0.5 ms in the middle, 15 ms at most, in 250 interiors.
- **Live:** `shara_after_013` went on from the save in the sewer. Waterworks, the other half of the Garden Sewers, the exit, and the
  map to the Arcane University: 13 decisions, and no walk got stuck.
- **Tests:** `tests/test_play_floorroute.py`.

## Left open

- A level gap of 228 units between two parts can be a wall, as here, or only a missing link. The data does not tell which. With a
  way through doors she takes the doors.
