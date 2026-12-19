# AI-285: Activating a shop door opened the Load menu

**Unclassified: AI Play harness input or Game Issue (`UI / Menu / Input`).** Open; needs a repro.

## Problem

DeepSeek v15cg (`20261219_021044_1ab4`) was outside Morvayn's Peacemakers in Anvil, door `0x000308E0`. It had just waited from 6:06 to 8:06 for the shop to open.

| Turn | Action | Input | Result |
| :--- | :--- | :--- | :--- |
| 201 | activate | Space down at frame 0, up at frame 3 | 180 frames, no menu, moved 30 units |
| 202 | confirm (skill) | none | nothing |
| 203 | travel option 0 | none | "arrived", 175 units from the door |
| 204 | activate | the same Space press | `menu_opened` after 38 frames, `top_menu` 1038 |

Menu 1038 is the Load menu. Frame `t0150.png` shows "Choose a save game to load". The session stopped with `load_menu`: the harness never lets the driver reload.

The only key sent was Space (`0x39`), the normal activate key. Nothing in the input should open the Load menu.

## Next steps

- Load the `20261219_020506_f420` node at the Anvil shop door. Activate the door in Viblivion, then in Retail `Oblivion.exe`, at the same game hour.
- If Viblivion opens the Load menu and Retail does not, file it as a game issue.
- If both do it, look for a shim key mapping or a stuck Escape.
