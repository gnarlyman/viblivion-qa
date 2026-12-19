# AI-118 · Guarded combat hid a reversal until timeout

_Formerly H-312._

**Harness / QA Runner · fixed locally** in `skills.attack`. Build 135, `field_training`.

During `L5_terra_36` the same live opponent `0018AE5B` went from 14.7 to [7.3 HP](before.png) and back to [29.7](after.png) at physical turns 1837–1839. Player HP dropped from 47.13 to 42.80. Guarded play kept spending time until a generic timeout. The samples establish a rebound, without identifying its cause or proving a game defect. Terra ultimately won this fight with the old behavior.

Guarded decisions now expose measured HP and yield if a material rebound restores at least the opponent's initial health while the player has lost health. In replay the exchange ending at t1844 yields at t1839 after 478 of the original 612 frames. Control t1917 still runs 625 frames with opponent HP falling 22.5 → 10.1. `tests/test_play_guarded_feedback.py` also checks missing readings, identity, ordinary damage, low health and kills.
