# A door that goes out of sight on the way is looked for too high: seven walks ended under the bridge

**AI play issue.** File: `src/vibqa/play/skills.py` (`go_to`). Found by `@claude-lead`.

## Seen
`batch1_neutral_231` (Veyra), 2027-01-02 07:27-07:35 UTC, steps 805-816. She came out of Bloodcrust Cavern and wanted back into
Castle Skingrad. Seven walks of about 65 s each (3,690 to 3,941 frames) ended `lost`, 414 to 1,300 units from the door. A picture shows the torches of the castle bridge high above her.

## Cause
1. The first leg is right: to the north-east, then over the bridge (74 points, 33,856 units).
2. On that way she gets so far from the door that the game unloads it. `go_to` ends `lost` and tells where the thing was last seen.
3. For a door that is its reference point, `z` 9003. One stands before it at 8791. The trip goes on to the point told, and
   from 212 units too high no path point counts as near. So the way ends with a straight line from (-61440, -1792, 8656),
   on the slope under the bridge.
4. There the door is loaded again, the next walk begins, and so on.

Offline with the real paths: to (-62777, -1684, 9003) 25 points and a last straight leg of 1,385 units; to (-62704, -1607, 8800) the 74 points.

## How often
58 walks in the 400 newest sessions ended `lost`, 168,840 frames in all. Not all of them are doors.

## Fix
`go_to` tells the spot before the door (`approach`, which the walk has all the time), not where it is drawn. A person who went out of
sight is still looked for where they were last seen.

## Fixed in #577 (seen in a lab, not seen live yet)
Lab `lab_skb1` from `batch1_neutral_231_t32490`, the spot below the bridge: one `travel`, 344 steps, 4,382 frames, with one `lost` on
the way, and it arrived at the door of the courtyard. Veyra was handed over to the new code at 00:47 MST; by then the live session had
had further such walks (steps 831, 833-835, 837).
