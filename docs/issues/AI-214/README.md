# AI-214 · Show whether reading a book could close the level

_Formerly H-408._

**Harness / QA Runner, build 135.** `L5_terra_121` surveyed Restoration at decisions 163 and 199. Both times it went to the same upstairs book despite needing one more minor gain before the last major rank. Neither visit established a gain. In `20261216_130107_3d60` decision 188 the driver checked the [49-gold price](offer.png) of Knightfall while considering an Alteration gain. It declined and kept the money.

Use the saved class to mark the standard skill and major status on unambiguous inventory and shop titles. An ordinary title can still have a script. Do not infer a skill from a scroll, ambiguous label or unknown title. At a skill-book search or a matching live target, identify major status and show what would still be missing if reading grants the final major rank. Never assume a book is unread or legal to activate.

Replaying the driver observations for decisions 164, 174, 175 and 200 with the level 2 plan yields zero remaining majors and one missing Willpower rank if Restoration increases. The shop replay now shows `skill_book=false` for Knightfall (`00022E65`). Controls cover same-title conflicts, scrolls, nonmatching targets, previously opened copies, capped skills, a gap closed by the last gain, and two remaining majors. The new menu test initially failed for a missing skill field.
