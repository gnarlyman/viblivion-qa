# AI-292: a vampire fast travelled into daylight and burned at refused Arena doors

- **Domain:** AI Play / survival (`src/vibqa/play/session.py`)
- **Status:** Harness fixes in place; live check pending. Game: Non-Issue (vanilla sun damage).
- **Seen in:** DeepSeek v15cq, `20261219_055513_3ed6`, model turns 370-388 (build 135, goal `kvatch_gear`). The run ended `dead`.

## What happened

- DeepSeek is a vampire (VAMP 75, Sun Damage active). Since AI-285 it is told the sun rule every turn.
- At 1:30 it fast travelled from Anvil to the Imperial City Arena, about 191,000 units. The clock read 8:31 on arrival, and it was outdoors in daylight.
- It ran for the Arena Bloodworks door and the Arena Entrance gate for shelter. The Arena guard (AI-251) refused both, because it had no instant healing potion. It tried them five times and burned to death.

## Fixes

- `PlaySession._sun_travel`: a vampire's `fast_travel` is refused when the estimated arrival hour is in daylight.
  - The trip time is `world.walk_estimates(...)` at 25,000 units per game hour. This run measured about 27,000, so the estimate errs long.
  - With no estimate, it assumes 12 hours.
  - The hint says to go nearer on foot at night, or to wait indoors until evening.
- `PlaySession._arena_pit_unready`: when `care.vampirism(obs)["now"]` says the player is burning, the Arena District doors are allowed as shelter. The Bloodworks "Door to Arena" (`00127671`) and the pit gate (`00091B7E`) stay guarded.

## Verification

- Test: `tests/test_play_care.py::test_a_vampire_fast_travel_into_daylight_is_refused_and_burning_opens_arena_doors`.
  - The 191,000-unit trip at 1:30 is refused (arrival about 09:09).
  - A 30,000-unit trip is allowed.
  - A trip with no estimate is refused.
  - A non-vampire is never refused.
  - Burning opens a district door but not the fight door; at night the district door is still guarded.
