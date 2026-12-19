# AI-63 · Magicka recovery did not use the one-hour Wait option

_Formerly H-253._

**Harness / QA Runner. Fixed locally on build 135.**

In the Plane of Oblivion, the driver could spend an entire decision on natural regeneration and still enter the next fight with depleted magicka. Time advances during recovery. The driver can now choose a [one-hour Wait](../../../src/vibqa/play/care.py) between fights when time is expendable. Passive recovery remains available for time-sensitive situations.

The action requires a known deficit, usable controls, a valid nearby sample, no immediate threat, no recent dangerous injury and no pending pursuit. It uses the Wait key and confirms one visible **Wait** button only at **1 hour**. If the game remembers a previous duration, it first adjusts the slider and verifies the new duration. It leaves unconfirmed durations, refusals, Rest and unrelated messages to the driver. A single click starts a bounded countdown. The result includes before and after magicka. A menu click alone cannot earn a successful refill.

## Controls

All four runs used separate fixed inputs, no quest credit and a model-turn limit.

* From `MQ03_guild_01_t01324`, [natural recovery](passive.png) in `MQ_rest_passive_01` went from 30.309 to 58.613 of 80 in 24 one-second steps. `MQ_rest_menu_01` separately verified the manual procedure.
* From the same checkpoint, `MQ_rest_hour_01` opened [Wait for 1 hour](hour.png), clicked once and returned to [80 magicka](full.png) in four physical steps, 146 action frames excluding settle frames. Health stayed at 100.
* In `MQ_rest_danger_01` from `MQ03_guild_01_t02181`, turn 86 returned `unsafe` with no input at 11.322 magicka. A separate raw key tap on turn 87 gave the [game's own refusal](refusal.png). The AI does not need to send that tap.

* `L5_terra_05` opened Wait at turn 505 and the game still showed 16 hours. `L5_wait_01` set a duration and canceled it, leaving no remembered value. `L5_wait_02` completed a two-hour wait and cast a spell before the one-hour recovery check. The [remembered two hours](remembered.png) at turn 11 changed to [one hour](reset.png) at turn 13. Only then did the harness confirm. Magicka rose from 66.547 to 80.

See [menu controls](../../../tests/test_play_bed.py) and [passive regeneration tests](../../../tests/test_play_care.py).
