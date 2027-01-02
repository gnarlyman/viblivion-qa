**Class:** AI Play issue (harness, `play/levers.py`).

**Seen:** `vanilla_new_good_065` (raw incident #701), "Vahtacen's Secret", Vahtacen Lorsel `0004B77B`. Brienne walked to the plate `0004D475` again and again. Each time the walk ended `shut_gate` at the Hidden door `0004B800` with "Something else has to happen first, such as the fight before it". In between she was sent after two wraiths behind walls ("unreachable"). The brake put the quest aside after step 297.

**Cause**
- The plate (`MG10PressurePlateScript01`) works once: it sets `activated` to 1 and never back. Its three walls `0004B7D7`, `0004B7D8`, `0004B800` shut again when the place is reset.
- Brienne had set it off on an earlier visit (hour 3397; now 5273). The save `vanilla_new_good_065_t07813`, made before she came near it this time, says: plate `activated` 1, walls `0004B7D7` and `0004B800` shut.
- `levers._for_good` knows such plates only when the script activates something by name (`x.activate`). This one says just `activate`.

**What it means for her:** the helm is shut away for good. The other way in, door `0004CE32`, starts behind the wall `00099B1D` one floor up, which opens only from within. This follows from the scripts of the original game and is no fault of the engine.

**Fix:** the rule also reads a bare `activate`. In the whole game data this changes the three walls above and nothing else (gates with such a plate: 2 before, 5 now).

**Open:** the quest belongs to the Mages Guild line. Nothing tells a character on the *first* visit to finish it in one go, before the place is reset.
