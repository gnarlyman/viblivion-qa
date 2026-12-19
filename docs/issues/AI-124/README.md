# AI-124 · Waiting can skip a meeting after the guide reminder expires

_Formerly H-318._

**Harness / QA Runner · fixed locally** in `opportunities.wait_preview`, the session observation and the job reference. Build 135, `field_training`.

`L5_terra_41` consulted Unfriendly Competition at decisions 24 and 33. By decision 43 the reminder had expired. At [22:49 the slider showed eleven hours](duration.png). Terra confirmed and skipped the late evening encounter.

Replaying the menu with the active job title in the driver's note produces `09:49` the next day alongside the 11 pm to midnight guide entry. This gives Terra a chance to change the duration. It retains full control over waiting. Job details also support a title or unique contact lookup. See [the quest reference](https://www.neoseeker.com/elder-scrolls-iv-oblivion/faqs/131750-oblivion-quest.html).

`tests/test_play_jobs.py` checks midnight, invalid or ambiguous clocks and durations, countdowns, ambiguous jobs and expired tasks. The advice does not establish that the NPC arrived.
