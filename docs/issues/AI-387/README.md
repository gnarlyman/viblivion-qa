# AI-387: she stood at the ladder and could not find it

**Status: FIXED on 2026-12-24, seen live the same day.**

## Seen

- `shara_after_024`, decisions 36 to 50, the passage under Kvatch. She walked the 3,700 units to the ladder that leads up to the
  gatehouse, stood 86 units from it, and searched the wrong half of the tower with the crosshair. After two walks, five looks and a
  talk with a soldier she set the quest aside. The user saw it as well.
- Before that she had spent 15 decisions at the other end of the passage, because a search for "Castle Gatehouse" found nothing
  ([AI-379](../AI-379/README.md)).

## Cause

The reference point of this ladder is in the middle of the tower, and the ladder hangs on the wall, 256 units away. The shim reports
where a thing is drawn. The harness used that only for things of up to 150 units in radius, because the middle of an altar or a gate
hangs in the air. The ladder has 176, so she aimed at the reference point.

## Fix

A door whose reference point lies outside of what is drawn for it is where it is drawn (`protocol.nearby_raw`). The crosshair goes to
its part at eye level (`skills.aim_pitch_deg`).

## Checked

- In 2,705 sessions 16 doors are like that: five ladders, five old gates, four doors in citadels and two tent flaps. One is the ladder
  in the well where `onward_try_005` drowned ([AI-381](../AI-381/README.md)).
- From where she stood the new rule turns her to the south wall and 8 degrees up. She had found the first ladder of the passage in the
  same way, by chance, while looking for something else.
- `shara_after_025`, decisions 2 to 6: she walked to the ladder, climbed it at the first try and pulled the Gate Lever.
