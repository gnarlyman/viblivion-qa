# AI-250 · Stop the tutorial journal loop and expose the HUD spell icon

_Formerly H-445._

**Harness / QA Runner & Scripts / AI play senses and model guidance.** In run `20261216_195621_898d` (DeepSeek Flash, effort `medium`), the driver killed the rats in Imperial Substructure and then spent dozens of decisions on the Tutorial journal entry *"Click on the spell icon at the bottom of the journal to bring up the magic tab."* It opened and closed the magic menu, selected the already-equipped spell, cast healing spells, and re-read the same saved journal entry until the run was stopped after 103 decisions.

## Cause

- The tutorial journal keeps its old lesson lines after they are done. Its saved entry is the newest *recorded* line, not a checklist of unfinished objectives. The driver treated that line as mandatory and repeated the same loop.
- While a main menu was open, the clickable bottom HUD icons were sampled only for their icon filenames, not their click geometry. The driver therefore had no `menu_select` option for the literal "Click on the spell icon" instruction. Pressing the magic shortcut opens the magic menu but is not the mouse click the hint describes.
- `menu_select` already clicks screen coordinates; the missing part was exposing the HUD cover tiles.

## Change

- `vib_sdl2_shim.cpp` now emits visible, clickable HUD cover tiles (`hud_targets`, ids 9-12) alongside the existing `spell_icon` / `equipment_icon` paths.
- `v3.menu_of` adds those HUD icons to the visible menu options for clean sessions while inventory, stats, magic or map is open. They are labelled `Status bars`, `Inventory icon`, `Spell icon` and `Map icon`. The prompt explains that `Spell icon` opens the magic tab like a real mouse click.
- The clean driver prompt and `consult journal` result for the `Tutorial` quest now state that tutorial entries are optional lesson tips, a completed lesson can leave its line in the journal, and a repeated entry after two honest attempts should not become a loop. The bundled tutorial guide says the same.
- Rebuilt and installed the updated shim into the configured WebUI shim path `E:\ViblivionQA\shims\play_wheel2\vib_sdl2_shim.dll` and the default `tools/vib_shim/out` path (old DLLs kept as `.bak_pre_hud_icons`).

## Verification

- Offline v3 tests confirm the new options appear only in clean main menus and are sorted by their click points; public menu output still hides private coordinates.
- An external-driver replay from checkpoint `20261216_195621_898d_t00069` (`hudicon_replay_01`, `_02`, `_03`, `_04`) opened the journal, clicked the new `Spell icon` option and observed the game change from the map menu to the magic menu (`menu_class` 1022). It also confirms the existing guard/jail tests.
- The replay does not claim the whole tutorial passed: it did not run a fresh paid model session to completion. The next New Game launch uses the updated guidance and shim.
- Ruff passes. Full suite: 2474 passed, with one unrelated working-tree scenario-index failure (`s_tree_canopy_shadow_reset` missing `qa_end`); the walkthrough, new-game, v3, session and all touched tests pass.
