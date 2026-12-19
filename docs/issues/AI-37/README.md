# ~~AI-37 World map destinations missing from AI play~~

_Formerly H-227._

**Harness / QA Runner, fixed on build 135 (`5a9f1a0`).** Terra reached City Isle in `MQ02_terra_01` from sewer checkpoint `NG_models_terra_01_t02415`. At turn 129 the [open map](before.png) exposed only four tab options to the driver. The game supplied a separate named button for Weynon Priory, outside the viewport. The menu reader looked for text on the button or its children and required an on-screen center. Neither condition held. I stopped the attempt after the driver had closed and reopened the map. Its first City Isle checkpoint is `MQ02_terra_01_t00131`.

The [world map skill](../../../src/vibqa/play/world_map.py) reads enabled location buttons on the current world canvas, excluding the player and quest arrows. On the World map tab, `consult` with topic `destinations` searches by name in pages of ten. `fast_travel` takes an exact destination name, drags the map until the icon is inside its window and re-reads the button coordinates after each drag. A missing, ambiguous or immobile offscreen destination stops the action. The model has to check the game's response and decide whether to confirm. The skill cannot unlock a place or confirm a journey.

## Fast travel from City Isle

In `MQ02_terra_02` the driver requested Weynon Priory. Turn 2 dragged the map, turn 3 clicked the named button and turn 5 delivered the independent Yes click. The exterior changed from `00005E3D` to `0000F32B`. The quest then advanced to stage 40 and the model found the door to Weynon House. The game drew its normal HUD. The driver received no images, compass target data or marker actions.

| After panning | Game confirmation | Door after arrival |
| --- | --- | --- |
| [World map](pan.png) | [Weynon Priory](confirm.png) | [Weynon House](door.png) |

In `MQ02_terra_04` the same journey started at City Isle with a fresh model context. The driver selected the name at turn 3 and approved the game prompt at turn 5. The large displacement when the confirmation closed triggered an exterior checkpoint at turn 6. The [in-game arrival notice](arrival.png) appeared later, at turn 31. The second checkpoint at turn 35 records the quest update separately. Simply walking into the next outdoor cell does not trigger a map arrival.

[Tests](../../../tests/test_play_world_map.py) cover clipped locations, filtering, bounded search, blocked drags, incomplete names and rejected coordinate or marker requests. The observed menu layout is from the original English game at 640 by 480. Only locations present in the sampled tile tree are searchable. A missing button does not prove that a place is undiscovered.
