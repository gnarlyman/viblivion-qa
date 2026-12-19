# AI-183 · Show a learned protective spell when a threat approaches

_Formerly H-377._

**Harness / QA Runner · fixed locally.** In `L5_terra_101` on build 135 the pilot acquired Protect, an Alteration spell, but the combat view omitted its purpose, duration and selection state. At decision 140 [a living wolf approached](approach.png) from 437 units away. The player had 113 HP and 88 MP. The pilot chose a [guarded exchange](guarded.png). The choice alone cannot establish why a spell went unused.

In a clean campaign the driver sees one learned, beneficial, timed shield on self only while above half health with magicka, usable effect data and a nearby living hostile. A timed effect from the same spell is reported separately. This observation costs no game time. It never dispatches a cast. No checks depend on an encounter, location or spell name.

Replaying decision 135 returned nothing. At 140 the same code identified Shield 5 for 30 seconds, Alteration, unselected. In `L5_terra_105` from `L5_terra_101_t01476` (`0f9dc292d07b`) both decisions 6 and 7 received this information. The pilot chose guarded then auto. HP moved from 113 to 87.859 then back to 113. The selected ID after both actions was `00000136` and neither sample had an active Shield. This verifies presentation only. The wolf reference differed between runs.

`tests/test_play_combat_magic.py` covers the live, active and absent observations, unknown death state, passive and harmful effects, vertical separation, incomplete reads and low resources.

## A pilot can now request the cast

In `L5_terra_107` from `L5_terra_101_t02740` (`8d5663cd08b3`), decision 5 used `protect` before meeting a bandit. The driver selects this action. The tool opens [the magic menu](magic.png), checks the displayed price against half current magicka, selects the exact known spell, rechecks health and threat and sends one cast. It will leave an unexpected dialogue open and return control. At a posted cost of 14 with 41.749 MP initially, the key-release observation still showed no effect. A subsequent [sample](cast.png) showed 28.898 MP and a timed Shield from `000A97A7` with 29.9167 seconds left. A cast can land after the key is released.

The first version repeated the base strength of 5 in the active observation. The live effect measured 4. The menu shows 83% spell effectiveness. Separate the catalog value from the measured magnitude even if one is unavailable. A different source, spent magicka or key delivery alone cannot establish activation.

`L5_terra_107_t00141` (`7a0305097321`) confirms Alteration 6 to 7, Willpower 4 to 5 related ranks, still eight major advances. At `t00486` (`f5d77c9904e5`) the next use raised partial progress from 0.2 to 4.2, without another rank. Only a rank counts toward the bonus. Skill and effect evidence support this use. No conclusion about the effect on survival follows from a single fight.

Added failing controls for game-only validation, an ambiguous offer, insufficient reserve, interrupted selection, hit during selection, already active, lost threat, wrong active spell, missing cost and no measured effect. The action never casts again while waiting for its result.
