# AI-148 · Comparing rotating persuasion choices

_Formerly H-342._

**Harness / QA Runner · fixed locally** in `play/v3.py`. Build 135. `L5_terra_55` decision 74 chose a loved reaction on a 25% wedge. Two picks later a disliked response had the largest wedge. [Start](start.png) 16, then 21, 28, 18 and [end](end.png) 11 at unchanged 53 gold. The game can reduce disposition when a round goes poorly.

Twenty observed intermediate rotations across `L5_terra_47`, `_54`, `_55` and `20261216_063606_0262` agreed with clockwise rotation. Compare up to 24 orders using the current four sizes, rotating the sizes beneath already selected responses too. Weights are +2, +1, −1 and −2 for the four ordered reactions. These are relative preferences, not a formula for disposition. Recompute from live evidence on every turn. The model still chooses each response and whether to play another round. No automatic clicks or spending.

`tests/test_play_persuasion.py` covers the recorded opening, the next rotation, hidden and inconsistent evidence and the last remaining wedge. [AI-136](../AI-136/README.md) covers disposition readings.

Terra retry `L5_terra_57` from `L5_terra_55_t00463` (`90ec17d69ed9`) saw [disposition 6](retry_start.png), then 0, 11, 9 and [32](retry_end.png). It chose Admire, Boast, Coerce and Joke, with no bribe. Decision 11 reported the correct +26. The initial rotation differed from `_55`, and the character had its equipment drawn when starting the conversation in `_57`. These are observations of different rounds. A successful round alone does not establish cooperation, a skill rank or a general success rate.

Two more free rounds in the same session brought disposition to 42 and then [55 with a Speechcraft notice](speechcraft.png). `L5_terra_57_t00165` (`f19bd5ef7784`) confirmed Speechcraft 15 → 16, 53 gold and two healing potions. The witness still refused at 55. See [AI-149](../AI-149/README.md) for the stance test.
