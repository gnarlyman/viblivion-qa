# AI-127 · A trip to a distant ingredient looked like a walk to a gate

_Formerly H-321._

**Harness / QA Runner · fixed locally** in `vision` and `world`. Build 135, `field_training`.

At turns 420 and 831 of `L5_terra_41` the plant search exposed 4,863 and 3,730 game units to gate `0001C2C6`. The search omitted the much longer onward walk. Replaying the survey retains both approach estimates and adds 52,929 units after the gate. The path estimates including the first approach are 57,826 and 56,700. These can differ from a straight-line sum. They omit the change of coordinates during a door transition and cannot guarantee passage.

`tests/test_play_onward_distance.py` checks a near gate with a remote destination, alternate routes, multiple doors, a cell transition and unknown distances. This is a correction to the driver's survey text.
