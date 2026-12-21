# AI-338: the chapel's Altar of the Nine had no name, so survey could not find it

- **Domain:** AI Play Issue (`AI-*`), senses (`session.py` `name_of`, `world.py` `placed_name`, `vision.py` survey).
- **Session:** Haiku `20261219_201721_e479`, build 323, Chorrol's Chapel of Stendarr (`0x0000080A`).

## What happened

- After [AI-335](../AI-335/README.md) Haiku went to Chorrol's chapel to cure Blood Lung. t22 activated the side Altar of Stendarr ("does not cure disease"). From t24 it surveyed "Altar of the Nine" five times. Every result was in another town's chapel (cells `00027D5A`, `0003062D`, ...), so it travelled out through the door to Chorrol and back in, three times (t27-t44).
- The altar was 1,700 units in front of it: `nearby` had ref `0x00010491` at (960, 0, -583) with base `0x01000E6A`.
- Knights of the Nine (`Knights.esp`) gives each chapel's main altar a base of its own. The master-file names cover base `00064DAD` ("Altar of the Nine") but not the plugin's base, so the live row had no name. Survey then drops master-file hits whose ref is live (the live row is meant to carry the name), and the local altar vanished from the results. `world.search` alone ranks it first.

## Fix (harness)

- `World.placed_name(ref)`: the master file's name for a placed reference.
- `PlaySession.name_of`: when the base comes from a plugin (load order index other than 00 or FF) and nothing else names it, use the master file's placement name for the ref.
- Replay: `placed_name("0x00010491")` gives "Altar of the Nine".
- Test: `tests/test_play_vision.py::test_a_placed_object_whose_base_a_plugin_swapped_keeps_its_master_file_name`.

## Live check

- Haiku `20261219_203034_ad86` (from `e479_t01984`, inside the chapel): t0 survey "Altar of the Nine" listed `00010491`; t3 go_to arrived; t4 activate: "Rejoice! Through faith, your afflictions are banished!" It then had Sabine Laul repair all its gear (58 gold, t52-t57) and took up Legacy Lost.
