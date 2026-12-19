# AI-191 · Finish surfacing with the camera level

_Formerly H-385._

**Harness / QA Runner · fixed locally.** In `L5_terra_107` on build 135, decision 154 restored 20.2 seconds of air. The pilot had 11.608 HP. The ascent left the [view pitched up](surface.png) by 60°. After a refused heal at decision 155, backing up for three seconds [submerged the character](dive.png) again. Height fell from −101 to −232. The pattern repeated at 157–159. Decisions 153, 156 and 159 all ended underwater. No hit caused those dives.

Once the ascent has restored air, `surface` now sends one pitch correction without movement or a change in heading, then checks for air again. Manual aim, deliberate diving and swimming toward a target are unchanged. A missing sample, menu interruption or immediate resubmersion no longer counts as success. The legacy assisted arrival path also checked for air before waiting, but ignored a failed ascent. It now returns that failure.

The failing controls in `test_play_vision.py` and `test_play_v3.py` saw only a swimming stroke and an idle after a timeout respectively. After the change the recorded angle calls for 523 counts of pitch over seven frames including the final sample. The vision, movement safety and v3 suites passed 131 tests. These checks cover inputs and observations. They do not show that a swimmer can safely heal in open water.
