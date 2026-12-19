# AI-308: chapel altar activation missed: aimed at the rim, beyond reach of the bowl

- **Domain:** AI Play / aiming (`src/vibqa/play/skills.py::low_fixture_reach`, go_to arrival)
- **Status:** Harness fix in place; live check pending.
- **Seen in:** Haiku v17cg `20261219_102530_8513`, build 135, Anvil Chapel of Dibella, t453-t597. It was trying to cure Wither, Helljoint and Witbane.

## What happened

- Haiku went to the Altars of the Nine, Talos, Zenithar, Mara, Kynareth, Stendarr and Dibella. Activation "completed" with no menu, the diseases stayed, and the AI-284 inert guard refused 3 further tries.
- Every altar script (read from `Oblivion.esm`) shows a MessageBox on any activation: a blessing, a refusal for crimes, or "already blessed". The Altar of the Nine cures afflictions ("Rejoice! Through faith, your afflictions are banished!"). No message at all means the script never ran.
- Failure frame: the crosshair is on the octagon rim, 80° down, with no hand icon or name label.

  ![fail](fail_rim_no_prompt.png)

- The one success (`20261218_170516_83a8` t1186) stood about 70 units from the altar's center, with the crosshair on the bowl, the hand icon and "Altar of the Nine" showing:

  ![ok](ok_bowl_prompt.png) ![rejoice](ok_rejoice.png)

- Geometry: go_to stops at `ARRIVE_DIST = 110` xy. Haiku stood about 100 xy from the center, and the bowl was about 123 units below the eye, so about 169 units from the eye, beyond the game's 150-unit activate pick (`InterfaceManager` pick). The aim fell back to `SWEEP_PITCHES` and landed on the rim.
- The shim's `target` (from `InterfaceManager::pActivateRef`) still named the altar there, but activate had no effect. Treat a missing HUD prompt as the stronger signal. Why the two disagree is not yet known.

## Fix

- `low_fixture_reach(obs, ent)`: for an `ACTI` below eye level, go_to walks in until the xy distance satisfies eye-to-center ≤ `PICK_DIST - 8` (at least 45 units). For the Anvil altar this is about 71 units, matching the success.
- If the walk stalls against the fixture's own body within `ARRIVE_DIST`, it aims from there instead of starting the unstuck ladder.

## Verification

- `tests/test_play_vision.py::test_a_low_activator_is_approached_within_reach_of_its_center`. Full suite: 2659 passed; ruff clean.
