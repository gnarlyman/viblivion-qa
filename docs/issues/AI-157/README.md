# AI-157 · Connecting practice to an actual opportunity

_Formerly H-351._

**Harness / QA Runner · fixed locally.** On build 135, `L5_terra_63` followed a person it meant to observe while standing. Querying a location or a name takes no game time. In an unrelated comparison the pilot could see a prior level and recent fight but needed to check each skill separately to find activities with verified minor gains on its own branch.

A named observation in the driver's own note can now bring up one Sneak option for a matching live, non-hostile person at a distance. It requires an open minor goal, an explicit standing stance, a quiet moment and one unambiguous nearby first name. It neither identifies a required quest target nor changes stance. A match is only a suggestion. `consult opportunities compare` also includes up to three previous minor activities with saved rank gains in current or alternative gaps. Prior success does not supply today's equipment or ingredients.

The same starting save `L5_terra_60_t00845` (`15a30e16257d`) produced a different choice in `L5_terra_66`. At decision 17 the person was 28 units away. At 18 the gap was 341 and the pilot received the option. It pressed Sneak, followed 1,059 units, took the door and followed another 1,193 units [inside the chapel](chapel.png). The image shows the crouched stance and a bystander on the crosshair. Neither proves concealment. The model stood up at 25. `t00321` (`08a5e492c5cb`) and `t00434` had no increase in Sneak rank **or usage**. Do not count this as successful training.

Both the named observation test in `test_play_opportunities.py` and the prior work test in `test_play_focus_options.py` failed before the change. Controls include ambiguous, missing and unsafe people, partial skill use without a rank, and previously productive activities without current supplies.
