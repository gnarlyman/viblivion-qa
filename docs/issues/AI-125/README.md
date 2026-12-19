# AI-125 · No location leads for an absent contact

_Formerly H-319._

**Harness / QA Runner · fixed locally** in `world`, `vision` and `quest_log`. Build 135, `field_training`.

`L5_terra_40` searched for Reynald in the wrong inn. An empty living-person search could supply neither a live sighting nor a daily routine. The version 12 world index resolves fixed daily package destinations in master order. See [package fields](https://github.com/TES5Edit/TES5Edit/blob/dev-4.1.5/Core/wbDefinitionsTES4.pas#L3720-L3762) and [AI packages](https://cs.uesp.net/wiki/AI_Package). Conditions, travel and dynamic changes limit the prediction. Only an observed stage can exclude an incompatible direct requirement. A script record without a journal entry can lower priority.

An unambiguous name with no live match can return possible places and hours. These are advisory places, never actor targets or claims of life. In `L5_terra_43` decision 0 returned The Grey Mare first, 08:00–00:00. Terra went there, [targeted Reynald](target.png) at turn 108 and [spoke to him](greeting.png) at 111. Gold rose from 54 to 104 on the activation. The previous run reached its payment at decision 116, this one at 10. Different initial saves preclude a timing benchmark.

`tests/test_play_schedules.py` covers the cache, direct and ambiguous matches, unsupported packages and unknown, conditional and script-only stages.
