# AI-145 · Skill choices compete for a shared level budget

_Formerly H-339._

**Harness / QA Runner · fixed locally** in `play/focus_options.py`, `advancement.py` and `opportunities.py`. The overall lower bound counted the ten-major window, but the per-attribute breakdown allowed each attribute to use major capacity committed elsewhere. Comparing activities also treated a barely available source like one that could supply an entire gap.

`L5_terra_47_t03469` (`48c6039ee300`, build 135) had Strength 2, Speed 1, Agility 2, Willpower 1, three major advances, 53 gold and two potions. Six of seven remaining major gains were required for Strength. At most one was available for Endurance, so at least seven minor Endurance ranks were necessary. Athletics and Heavy Armor were at estimated 95% and 93%. If both advanced, the current focus would become impossible. The new pressure warning distinguishes this forecast from the verified window. `L5_terra_53_t00419` had two free slots and two estimates of at least 80%, so the same forecast leaves no margin.

`L5_terra_49_t03294` (`038c84df2774`) had four major gains left. With its known work the Willpower, Agility and Endurance plan needed at least two gains from another source. The comparison allocates minor headroom per attribute first, then shares the remaining major budget once. It counts repeatable opportunities optimistically, with no guarantee of timing, survival or gains. It keeps unverified single lessons and books separate. `tests/test_play_focus_options.py` covers the missing source, capped skills, reservations, removal of gear, a change in the budget and major versus minor progress.
