**AI play issue** (`batch1_good_187` to `_191`, Vitharn Bailey).

The ghosts of Vitharn fight their last battle again and again. Althel (`00016823`) stands at the post for 12 to 17 seconds, is slain, and stands there again within 40 seconds. `ask` said "is dead and tells nobody anything", plans dropped the step, and while Althel waited in the wings (9,000 units off) the step became a journey to there with no route.

- The game's scripts name 33 people who are brought back with `resurrect`. For those `ask` now waits (`play/revived.py`), they are never "all dead", and they can be asked by name while dead or in the wings.
- Lab `lab_rise2`: the wait works, but `go_to` ended 200 units below the post, at the foot of the wall. The talk now takes the planned way up when the person is above or below.
