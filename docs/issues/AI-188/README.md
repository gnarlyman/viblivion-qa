# AI-188 · Finish an exterior route around its last corner

_Formerly H-382._

**Harness / QA Runner · fixed locally on build 135.** In `L5_terra_108` at decision 25 Terra tried to reach The Fair Deal. The path preview had the turn via the street and back up to the shop. As soon as the player came within 500 horizontal units of the door, the walker switched to going straight. From (66486, −33176) it turned east before the steps. The player was [caught at the railing](rail.png). Turns 35, 41, 56, 68 and 74 had the same failure, ending at distances of 163 to 165.

Use the distance to decide when to start a route. Keep following the remaining waypoints for a fixed target on land even after crossing that radius. Preserve direct approaches starting nearby and normal handling for moving actors, swimming, a lost target or a confirmed pick. No knowledge of a city, specific door or path is used.

## Matched controls

From `L5_terra_108_t00081` (`0e1a03e23ccc`), Bravil. No game edits. For each mock transport check the campaign judge correctly failed the level objective. The probe checks only the target and stops before activation. No save or qualification credit.

| Session | Input | Result |
| --- | --- | --- |
| `QA_approach_01` | Original walker, at night | [Stuck](before.png), 33 steps, 426 frames, three recovery maneuvers, 165 away and no target |
| `QA_approach_02` | Updated walker, at night | [Targeted the locked door](night.png), 18 steps, 176 frames, no recovery |
| `QA_approach_03` | Updated walker, recorded ten-hour wait like decision 19 in the original pilot | [Targeted the unlocked door](day.png), 18 steps, 176 frames, no recovery |

The exact target was `0002FF9A` in both positive runs. On another development branch `L5_terra_109` independently requested trade information, chose to wait until morning and [reached the same door](pilot.png) at decision 8 in 18 steps. It activated the door and [reached the merchant](merchant.png). The [sale evidence](../AI-185/README.md) is a separate result.

`tests/test_play_v3.py` failed with two straight steering decisions instead of the required turn. The regression checks steering across the threshold and the five control cases above.
