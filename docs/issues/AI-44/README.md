# ~~AI-44 — Offscreen inventory entries displaced the menu controls~~

_Formerly H-234._

**Harness / QA Shim. Fixed locally in a separate play shim, build 135 (`5a9f1a0`).** In a moderately full inventory the shim sampled the bottom of the list first. Even a character with only 94.5 of 275 weight filled the 160 tile output slots. The game marked rows behind the footer as visible. Without the category and footer tiles the driver treated (196, 370) as an item and repeatedly clicked the weight display.

## Matched inventory

1. `MQ03_gear_02` turn 119 at Kvatch. [The pointer is below the list](miss.png). All 160 slots were used, and Iron Greaves `0001C6D0` stayed unequipped. The driver already wore the Iron Cuirass and Iron Boots. The run was stopped after the Kvatch checkpoint.
2. `MQ03_gear_03` loaded the verified `MQ03_gear_02_t00115` save with the same equipment. The [first inventory view](before.png) needed 89 tiles. The sampler retained the footer and Apparel header, correctly identifying the row at y=369.8 as clipped. The existing controller selected the apparel tab and matched the same item again at (196, 208). [Turn 4](equipped.png) shows all three iron pieces equipped and displayed armor 8 → 11. The live possessions also show `equipped=true` for all three.

The [shim](../../../tools/vib_shim/vib_sdl2_shim.cpp) drops wholly off-canvas indexed rows and their children in vision-enabled inventory, container and magic menus. Static assertions cover an offscreen row, a partly visible row, the row behind the footer and a different menu. It preserves the tile cap. [Legacy-sample controls](../../../tests/test_play_menu_gear.py) reject unsafe item coordinates when the cap is reached without a footer. [Relocation tests](../../../tests/test_play_vision.py) reject ambiguous and changed rows.

The isolated DLL is `E:\ViblivionQA\shims\play_gear\vib_sdl2_shim.dll`. The 845 exports match the earlier play copy. The default DLL is unchanged.
