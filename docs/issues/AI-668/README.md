# AI-668: Went round for seven minutes at the foot of a lift

**AI Play / Navigation** · fixed in code and tests · found on 2026-12-26 in `rt_shara_43`

The tower Blood Well in the plane behind the Bravil gate has a lift (a "Corpse Masher") up to a door that leads on to the Sigil Stone. The lift was known, but no way over it: the path data has a ring round the lift on the ground floor and nothing above, and [AI-586](../AI-586/README.md) joined two rings only. A walk to the door ended below it with "wrong floor". Shara used the lift by hand three times, waited on it until it went down again, and called it from the switches.

**Fix:** with paths on one level only, the plate itself is the place on the other level. The way to the door is then: onto the plate, up, and a few steps to the door. Of the 22 lifts in the game two are like this. All 22 are joined now.

Test: `tests/test_play_lifts.py` (`test_a_lift_with_paths_on_one_level_only_leads_to_the_other`).
