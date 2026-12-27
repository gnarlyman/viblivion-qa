# AI-800: Fled into an Oblivion Gate

**Type:** AI Play / Fleeing. **Status:** fixed (`9b6336da`, #74), tests only. Found on 2026-12-27 in `batch1_neutral_033` (Veyra), where it was a death.

**Seen:** outdoors she was losing against a Flame Atronach and a Clannfear, with 148 health. Both had come out of an Oblivion Gate. The rule for fleeing took the nearest door, and that was the gate itself. Behind it stood two Frost Atronachs with 280 health each, and the Clannfear came after her. She died after 211 seconds, 61 blows and 22 potions.

**Cause:** any door to another place counted as a refuge. The gate was also described to the model as a "local gate", because the game draws where it leads only when somebody goes in.

**Fix, for every character and driver:** a door that leads from Tamriel into Oblivion is no refuge. The master file has 96 of them. This holds for the flight and the pull in a fight, for the hint after a blocked retreat, and for the list of places to withdraw to. The model now reads "a plane of Oblivion" as the place behind such a gate. From inside Oblivion every door still counts, and the gate back to Tamriel is a good one.

**Code:** `world.py` (`into_oblivion`), `skills.py` (`refuge`), `duel.py`, `vision.py` (`door_context`), `situation_v1/tactics.py`. **Tests:** `test_play_planes.py`, `test_situation_v1.py`.
