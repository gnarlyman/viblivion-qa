# AI-122 · A level-ready bed approach could lack a replayable save

_Formerly H-316._

**Harness / QA Runner · fixed locally** in `checkpoints.ready_bed` and `session`. Build 135, `field_training`.

`L5_terra_36` reached bedroll `00132A97` at turn 2674. It [leveled successfully](selection.png), but its most recent save still faced a different part of the building. A similar arrival at `L5_terra_39` turn 87 had a usable save by coincidence. The independent `dialogue_ended` checkpoint was deferred until that moment.

The runner now requests a milestone once per level and bed in a session, with a saved ready flag, a quiet arrival, a matching live furniture pick and two clear permission readings. Existing safety checks still govern F5. This is independent of the eight optional approach samples. The next decision is the driver's. Replaying both arrivals identifies the correct references. `tests/test_play_checkpoints.py` covers missed, mismatched, unavailable and unsafe picks.
