# AI-217 · Refresh a repair opportunity when tools or equipment change

_Formerly H-411._

**Harness / QA Runner, build 135.** At `L5_terra_123_t00415` the Steel Shortsword was at 98% condition with no hammer in the pack. The character had 39 gold and a prior quote for 17 from Tadrose Helas. The lead was suppressed because Armorer had already appeared twice at the same 85% estimate.

The reminder now distinguishes partial skill progress, an affordable earlier offer and a tool in the pack. It checks for a worn unenchanted item still equipped. Small changes in condition and extra copies of a hammer do not restart the same reminder. The driver still chooses how to spend gold. A prior price does not guarantee stock.

Replaying the earned checkpoint through `local_lead` previously returned no suggestion. It now pairs the saved damage and estimate with the prior offer and 22 gold remaining after one hammer at that price. A failing control held progress at 85% and moved from no equipment damage to an offer to a carried tool. Tests also cover enchanted gear, no accessible hammer, menus and suppression after two equivalent suggestions.

**Independent live evidence.** The original run later found a hammer on its own, before this change. In The Dividing Line, [the menu](before.png) showed 97 condition, followed by [the skill notice](after.png). From `L5_terra_123_t01712` (`8d0f1c9d5d25`) to `t01733` (`ae94e0e24d65`) Armorer went from 13 to 14. Gold stayed at 21 and major advances at nine. This is evidence of a useful opportunity and a candidate for a separate repair probe. It cannot demonstrate that the reminder improves play.
