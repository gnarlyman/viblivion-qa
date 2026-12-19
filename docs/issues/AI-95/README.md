# AI-95 · Saved skill feedback lagged while menus remained open

_Formerly H-289._

**Harness / QA Runner. Fixed locally.** `L5_terra_17` on build 135 received an [Alchemy notice](before.png) in the inventory. Decisions 17 through 20 looked up attributes, restated a focus, looked up opportunities and consulted the guide. The character's saved Alchemy was still 6. Only after returning to gameplay could `L5_terra_17_t00039` confirm rank 7.

The [clean observation](../../../src/vibqa/play/session.py) now reports `pending_checkpoint` while a progress event is waiting behind a menu. It names the observed event, keeps the current focus if known and explains why a skill query still shows the old numbers. The existing quiet-save rules still decide when to save. The event is no proof of an increase. [Tests](../../../tests/test_play_new_game.py) failed on the missing field before the fix and check repeated reads, gameplay and cleared events.

In `L5_terra_20` the notice reached the driver on decision 4 after the lion fight. The driver closed the quest update, permitting a save. In `scratch_probes/field_training/ordered_dab138faaf` a matched pair of text-only calls re-read `L5_terra_17` decision 17. Without the notice Terra queried attributes. With it Terra closed inventory. The earlier probe `pending_800406ff5f` used the same three attributes in a different order and gave the same choices. Four calls in 17.5 seconds, cost unavailable. No live inputs from these probes.
