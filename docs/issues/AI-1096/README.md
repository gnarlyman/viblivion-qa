**AI Play Issue.** In a fight a character ran over an edge, flew past the ledge below it and ended in a hole with no way out. Seen twice at the same place (Realm of Oblivion, outdoor cell `00039D76`): `vanilla_new_good_033` (incident #329) and `vanilla_new_knight_029` (turn 441, ended "stalled").

### Cause
- The ledge guard (`edges.mind`) allows a drop in a fight if a way leads back up from the first floor below. Here that was a small ledge 100 units down.
- She ran (5 units a frame) and flew over that ledge: steep rock 283 units below, then down to a hole at (-1037, -2394, 3058).
- Second gap: a run at a shooter that is held at an edge counted as "stuck" and answered with a hop. No jump is guarded there.

### Fix
- `edges.landing`: where she comes down at a run, from her speed and the pull measured in the recording. There must be a way back from there too.
- `chores.charge` ends with "stuck" and the hint about the edge, and does not hop.

### Evidence
113 recorded falls in fights (60 sessions), judged by the old and the new rule: 20 count as drops. The one fall into this hole is now held. The 12 harmless ones that the old rule allowed are still allowed. The 6 that were held before stay held.

### Open
The hole itself has no way out on foot. The session ended as "stalled" after 2.5 minutes and went on from an earlier save, which is right.
