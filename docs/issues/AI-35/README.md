# AI-35 - An unrelated tutorial notification invalidated a dialogue control

_Formerly H-224._

**Harness / QA Comparator. Fixed locally on builds 135 and 151.** The Baurus experiment from `NG_crumb_03_t00580` starts at the prison checkpoint facing a living, friendly NPC. The control omits Activate.

| Build 151, shot 935 | What appeared |
| --- | --- |
| ![Control showing the quest notification](control.png) | Trial V9 showed a tutorial message. No conversation took place. |
| ![Baurus speaking](dialogue.png) | Trial V10 showed Baurus's name and speech. |

The first check required uninterrupted gameplay until the entire recording ended. In investigation `d8dc857c0eed44bc8f7008fa296fa4c7`, build 135 control V7 entered menu mode 369 frames after the expected input. V8 did so 111 frames afterward. Both failed even though neither showed the expected speaker.

An initial correction still treated a transition animation as an open menu. In `93306c82a8634ddba7a770f64b4d639e`, build 151 controls V9 and V11 entered the animation 50 frames after the expected input. The notification itself reached menu mode at +66. The positive captures reached menu mode at +1 on Viblivion and +2 on Retail.

The [check](../../../src/vibqa/probe_effects.py) now uses the same 60-frame entry window on both sides. It checks for an actual open menu, requires complete telemetry through the final scheduled dialogue shot, and checks the speaker on all screenshots. An early menu or any matching speaker fails the omission control. A positive requires sustained menu mode and the recorded speaker in at least two post-input captures.

Re-evaluating the 20 archived captures corrected the four false rejections and preserved every other verdict. [Automated controls](../../../tests/test_probe_effects.py) include early entry, a later unrelated menu, a transition animation, a visible speaker in a control and missing inputs. [Speaker recognition tests](../../../tests/test_probe_dialogue.py) cover unrelated layouts.

Fresh investigation `bbbd6ace4bca421aa9d04660d765915e` verified all 12 captures. The positive trials were R2 and R3, V6 and V8 on 135 and V10 and V11 on 151. All omission controls passed. [The registered scenario](../../../scenarios/scripts/s_probe_dialogue_00032a17_0001fbb9.txt) also passed in the shared build 151 sweep, R#9441 / V#9447.
