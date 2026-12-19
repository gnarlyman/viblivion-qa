# AI-166 · Show location, level and the saved character on AI Sessions

_Formerly H-360._

**Harness / WebUI · fixed locally.** The AI Sessions overview showed cost in place of useful character context. Finding a session's current location or comparing loadouts and guild progress required searching observations and saves.

[Active and recent sessions](overview.png) and the [session header](detail.png) now show level and location. A named place comes from game state. Outdoors, “Near” identifies an approximate landmark in the same worldspace within 8,192 units. Otherwise the view identifies wilderness. A last-save fallback is labelled. Cost is retained in accounting. This display does not expose new information to the model or enable quest markers.

[Character stats](stats.png) and [Guilds & records](records.png) use the latest verified session checkpoint, falling back to its starting node. Polling preserves both open sections. The saved location and node are shown separately because the live player can already be somewhere else. Unknowns are omitted or marked unavailable. The bonus beside an attribute is a projection. In `L5_terra_74_t01109` the Imperial Crusader had 98 gold, one major increase, 21 skills and eight attributes. The save shows Pit Dog, Apprentice and Associate, six people and 32 creatures killed, no murders and five training sessions. `L5_terra_73_t01964` shows Journeyman.

The player record supplies general counters and a separate current bounty. The [arrest](arrest.png) in `20261216_033953_7a20` provides a control. Checkpoints `t00223`, `t00270` and `t00286` span a 40-gold bounty clearing after jail while the largest bounty stays 40. `MQ03_gear_01_t00094` records 15 for both. See [ExtraCrimeGold](https://github.com/llde/xOBSE/blob/master/obse/obse/GameBSExtraData.h#L175), [miscellaneous statistics](https://cs.uesp.net/wiki/ModPCMiscStat) and [faction ranks](https://oblivion-db.elderscrolls.top/factions/).

Verified in Chromium against a separate no-worker server. Opened both panels, checked refresh while playing, active sessions at three different locations and narrow screens. The old cost assertions failed before the new browser check. Tests cover absent and malformed records, unknown memberships, session isolation and ambiguous locations.

The live server initially returned the old session summary, leaving a dash in the new level field. After the requested web-only restart, Chromium on the [live page](https://viblivion-qa.tail2c5648.ts.net/#ai) showed level 2 on both active sessions. [Live check](live.png) captured the cards and an expanded sheet. The location of `L5_terra_92` changed from the guild hall to Bravil on refresh. The worker and games continued running.
