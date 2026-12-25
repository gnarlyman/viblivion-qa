# AI-418: "runestone" and "Captain Burd" found nothing

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`shara_after_042`, the quest Spies. Captain Steffan says that the strangers are "near the runestone at dusk". `survey` found nothing by that
name, five times. She read the guide, the journal and the map, asked another guard, and walked out of the gate. After 26 decisions she
searched for "Hestra Rune Stone" and went there. Both spies attacked her, and she killed them. Then "Captain Burd" was not found either, three times.

## Cause

A search needs the words as the game writes them in the name. The stone is called "Hestra Rune Stone", and the captain is just "Burd".

## Fix

When a search by name finds nothing, it tries what the game calls it:

- the same letters with other spaces: "runestone" is "rune stone", "repairhammers" is "repair hammer".
- a person whose whole name is among the words: "Captain Burd" is "Burd".

`World.spelled` in `src/vibqa/play/world.py`, used at the end of the name search in `src/vibqa/play/vision.py`.

## Checked

- With the look of decision 84 both searches now lead to Burd in the barracks of Castle Bruma, and to the Hestra Rune Stone.
- `tests/test_play_world.py`.
