# AI-608: She took the map to the town she stood in

**AI Play** · fixed · seen in `rt_shara_16`, 1,565 s

Shara had walked from the gate of Leyawiin to the door of the guild. Then a new plan came, written before that journey, with "fast travel Leyawiin" as its first step. The map took her back to the gate, and she walked the same 45 seconds again.

**Fix:** a journey to the town she is in is done already, also when it comes later in the plan.

Test: `tests/test_rt_play_life.py` (`test_she_does_not_take_the_map_to_the_town_she_is_in`).
