# Every pass under a blade on a track costs a sixth of the health

**AI Play** Â· Rending Halls (`000489B5`) Â· `batch1_knight_067` and `_068`, `batch1_good_060`

**Seen:** the hall has three blades (`HallwayTrackBladeTrap01`: `000489D9`, `000489EC`, `000489EB`). They hit on nearly every pass: 45 health for Urzara (348), 59 for Elara. A crossing costs 135 to 180. In `batch1_good_060` the last two took Elara from 146 to 48.

**Why nothing avoids them:** `swings.py` takes a blade for one that hangs and swings on by itself. At rest, the middle of this one is 91 units above its own point, so `look` skips it. Its zone uses `onTriggerActor`, which `hazards.classify` does not know as a trigger.

**How it works (script `OBHallBladeTrapSCRIPT01`):** whoever steps into the zone below releases the blade at once. It does damage for 2.5 seconds and is drawn up again. The zone cannot release it a second time until 5 seconds after the first.

**So the way through:** set it off from the edge of the zone, step back, wait until it is up, and run through before the 5 seconds are over.

**How common:** 9 of these in 4 halls (Rending Halls, Dead Halls, Corridors of Dark Salvation, Vaults of End Times), and 11 of a second kind (`HallwayTrackBladeTrap02`, `02B`) in 6 cells.

## Replays on 2026-12-28: the way through above does not work as written

All four start at node `batch1_knight_067_t00958` (Urzara, 281 health) on build 398 and cross the first two blades.

| Replay | What she does | Hits | Health after |
| :--- | :--- | :--- | :--- |
| `lab_ai857_old` | runs straight through (merged code) | 2 | 190 |
| `lab_ai857_new` | sets the blade off, then waits | hit at the first blade, then `go_to` ended as stuck | not a full crossing |
| `lab_ai857_b` | creeps to the edge of the zone, steps back, waits about 210 frames | 3 | not compared |
| `lab_ai857_c` | creeps to the edge, steps back at once, sets out after 50 to 90 frames | 1 | 235 |

- **The edge of the zone is not safe.** Two of the touches in `b` and one in `c` cost a hit, others did not. She was 31 to 34 units from the middle of the blade when hit.
- **The hall is barred for a while after a release.** She stood still about 30 units before the middle: at the first blade for some 180 frames in `c` and over 200 in `b`, at the second for about 100 in `c`. The pictures of `b` (`t0016`, `t0017`) show something large and dark low across the way, probably the lowered blade. An invisible wall is not ruled out, and retail was not compared, so this is no game bug so far.
- **One pass in `c` worked fully:** second touch of the first blade, back at once, through about 75 frames after the release, no hit and no stop. The same timing at the second blade ended before the barred spot.

**Still valid:** `hazards.classify` and `swings.look` miss these blades, and a run straight through costs a hit per blade.

**Next:** measure where the blade itself is, frame by frame (the recorded middle hardly moves), before trying another timing. The attempt is kept in the local branch `claude/ai-857-track-blades`, not merged: no tests, and its times are guesses from these replays.

**Correction to the notes above:** where she was hit after a touch, she stood 34 to 43 units from the middle of the blade (x = -1006 at `000489EC`, x = -1509 at `000489EB`), not 31 to 34. And at the second blade in `c` the same timing (setting out about 70 frames after the release) did not get her through: she was stopped about 34 units before its middle and got by some 100 frames later, without a hit.
