# AI-298: a schedule place shared by many towns ("Fighters Guild") did not say which town

- **Domain:** AI Play / schedules (`src/vibqa/play/world.py::World.schedule`)
- **Status:** Harness fix in place; live check pending.
- **Seen in:** Haiku v17bv-v17bw, `20261219_080919_7ed4` (t198-t209) and `20261219_083104_04f6` (t90-t101), build 135, goal `kvatch_gear`.

## What happened

- Haiku wanted Fighters Guild work from Modryn Oreyn. `survey "living Modryn"` returned his `schedule_leads`: "Fighters Guild 18:00-20:00", "Modryn Oreyn's House 00:00-06:00". No town was named.
- Haiku was in Skingrad, so it took these to mean the Skingrad guild. It waited hours, shuttled between the guild's two doors, and searched by surname over 100+ turns. Modryn's guild is Chorrol's.

## Fix

- Each `possible_places` row now adds `town`: the cell's region, the same one `world.region` gives. It is added only when the place name does not already contain the town's name.

## Verification

- Real `Oblivion.esm`: every Modryn Oreyn place reads `"town": "Chorrol"`.
- `tests/test_play_schedules.py::test_a_schedule_place_shared_by_many_towns_names_its_town`.
