# Every pass under a blade on a track costs a sixth of the health

**AI Play** Â· Rending Halls (`000489B5`) Â· `batch1_knight_067` and `_068`, `batch1_good_060`

**Seen:** the hall has three blades (`HallwayTrackBladeTrap01`: `000489D9`, `000489EC`, `000489EB`). They hit on nearly every pass: 45 health for Urzara (348), 59 for Elara. A crossing costs 135 to 180. In `batch1_good_060` the last two took Elara from 146 to 48.

**Why nothing avoids them:** `swings.py` takes a blade for one that hangs and swings on by itself. At rest, the middle of this one is 91 units above its own point, so `look` skips it. Its zone uses `onTriggerActor`, which `hazards.classify` does not know as a trigger.

**How it works (script `OBHallBladeTrapSCRIPT01`):** whoever steps into the zone below releases the blade at once. It does damage for 2.5 seconds and is drawn up again. The zone cannot release it a second time until 5 seconds after the first.

**So the way through:** set it off from the edge of the zone, step back, wait until it is up, and run through before the 5 seconds are over.

**How common:** 9 of these in 4 halls (Rending Halls, Dead Halls, Corridors of Dark Salvation, Vaults of End Times), and 11 of a second kind (`HallwayTrackBladeTrap02`, `02B`) in 6 cells.
