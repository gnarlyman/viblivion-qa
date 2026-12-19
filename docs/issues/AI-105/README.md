# AI-105 · An interrupted group encounter disappeared from memory

_Formerly H-299._

**Harness / QA Runner. Fixed locally.** In `L5_terra_28`, turn 1169 had three live hostile actors. Aenvir was dead by 1220. At turn 1257 the player reached [the inn door](escape.png) at 15 health with two pursuers outside. Dranas was dead inside by 1354. The player had lost sight of Storn. In later decisions the driver began preparing to face all three again.

The [encounter history](../../../src/vibqa/play/danger.py) keeps up to eight nearby opponents from observations on the selected branch. It reports at most three missing contacts, their life state when seen, place and the departure door when known. It never supplies an actionable reference to an absent actor. A current threat takes precedence. Confirmed deaths, now-friendly actors, quest updates and expiry after 48 decisions retire reminders. [Tests](../../../tests/test_play_danger.py) cover a pursuer, a missing actor, a neutral actor, distance, death and expiry.

Replaying `L5_terra_28_t01355` (`1bf2a05c0321`) produced two observed deaths and exactly one earlier sighting, Storn by the door to The Flowing Bowl. The [journal update](update.png) superseded the reminder at `t01486` (`47470777b0f6`). The quest advanced to 30 and later 100. The trace does not establish who defeated the third burglar.
