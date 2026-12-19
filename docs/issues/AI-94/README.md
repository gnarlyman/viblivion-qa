# AI-94 · The Codex driver could not express a combat style

_Formerly H-288._

**Harness / QA Runner. Fixed locally.** The clean protocol allowed an optional style for an attack. The strict schema used by the Codex CLI only allowed the target. In both `L5_terra_12` and `L5_terra_19` the only attack variant in `driver_cwd/reply.schema.json` has required keys `type` and `ref` with additional properties forbidden. A reminder of guarded combat could never work with this schema. Earlier runs tell us nothing about the driver's preference among those styles.

The [parser](../../../src/vibqa/play/v3.py) and the [Codex schema adapter](../../../src/vibqa/play/codex_driver.py) now use the same field definitions. Plain attacks remain valid. The [coverage check](../../../tests/test_play_codex_driver.py) compares the union of fields in all closed variants against the entire public schema for each protocol. Before the change only clean v3 failed, with `style` missing. Now both attack variants pass. No other action receives this field.

### Recorded decisions

Replayed the exact prompt of each decision with the repaired structured output and the existing text-only driver rules. All four earlier answers omitted style. All four new answers chose guarded, including the decision with two hostiles. Saved the replies under `scratch_probes/field_training/style_9066c49900`. Four calls, 16.8 seconds total, cost unavailable. No inputs sent. These choices do not establish a survival advantage.

| Build 135 run | Decision | Situation |
| --- | --- | --- |
| `L5_terra_12` | 75 | Lion in the basement |
| `L5_terra_14` | 34 | Bandit |
| `L5_terra_19` | 99 | Lion in the basement |
| `L5_terra_12` | 159 | Two nearby hostile lions |

### Live comparison

`L5_terra_19_t00642` (`edea9d23143e`) at stage 20 provided the earned start. In the original run, turn 680 recorded three Cold Touch casts, 80 to 5.809 magicka, no swings, 86.08 health before care and [the quest update](auto.png). Reopened `L5_terra_19_t00684` (`f72f5087e502`). Stage 30, Light Armor 5 to 6, Block unchanged at 11, 5/10 major gains.

On the same build from the same start, `L5_terra_20` independently chose guarded on turns 57 and 75. Seven swings and eight block attempts. The first attack timed out. The second led to [the same quest update](guarded.png). Health was 79.692 and magicka was 80 before Heal Minor Wounds. Reopened `L5_terra_20_t00080` (`b849ca5feaed`). Stage 30, Light Armor 6 and Block 11. The estimated progress of Block rose from 0 to 17% of the next rank. Both branches still had five major advances. No credit for an unearned rank. One encounter each, with different approaches, is insufficient for a safety comparison.
