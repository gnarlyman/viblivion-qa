# AI-194 · Allow one selected self-heal after surfacing

_Formerly H-388._

**Harness / QA Runner · fixed locally.** In `L5_terra_107` decisions 155, 158 and 161 and `L5_terra_109` decision 92 the driver saw a recommendation to heal. `heal` immediately returned unsafe because the body was swimming, despite full air and a known self-heal selected. In `109` this happened at [98.9 HP](before.png). The player reached shore and healed later.

During clean New Game play an explicit heal request while swimming can tap a selected, learned Restore Health spell once. Require a complete spell list, only beneficial self effects, positive magicka, observed injury, air at the recorded maximum and no nearby threat or recent dangerous damage. Check for a health change in short intervals. Interrupt on losing air, damage, a changed cell or an unexpected menu. No spell changes, browsing, potion use or waiting for magicka at sea. The pilot decides whether to continue. Land, retreat and automatic post-combat recovery retain their own safety checks.

### Build 135 controls

From `L5_terra_109_t00337` (`47f7361835`), nonqualifying mock checks without saves. In `QA_surface_01` the crab passed outside the normal 450-unit encounter radius. Stopped the probe after it passed the site. To observe swimming after the encounter, two disposable processes used 625 and 550 units respectively as the early warning radius. These adjustments are confined to the probes.

* `QA_surface_02` verified [level view at the surface](level.png) after the [surfacing fix](../AI-191/README.md). A manual cast after the old tool declined spent magicka. The character was already at full HP. No evidence of health gain.
* `QA_surface_03` had 105.48 HP [after surfacing](air.png). One [Heal Minor Wounds cast](heal.png) took 45 frames and left 111.48 HP and 74.106 of 88 MP. The result correctly said partial. This covers the tool and a real HP change. It does not establish that open water is safe with enemies in range.

`test_play_care.py` failed on the old immediate refusal. Controls include a wet character with unknown air, interrupted cast, no net gain, already active healing, a different spell, hostile proximity, no magicka and legacy gameplay. The care, movement safety and danger suites passed 126 checks.
