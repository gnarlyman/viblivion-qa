# AI-10 The driver could not tell which item it had equipped

_Formerly H-199._

**Harness / QA Shim and Runner. Fixed locally on build 135, game revision 5a9f1a0.**

In `NG_guide_02` Sonnet took the Steel Shortsword from Captain Renault. The equipment change on turn 50 left the same row text in the inventory menu. On turn 60 the model picked that row again and unequipped it. The game still reported a ready stance during combat.

[Renault's container](loot.png) · [First click, frame 182](equipped.png) · [Second click, frame 192](unequipped.png) · [Combat, frame 349](fists.png)

Read the row's user10 trait from the inventory and magic menus, where the game encodes selection. Keep false, true and unavailable distinct. Expose the active HUD icons separately from readiness. Never retry a click on an inventory, container or magic row simply because the displayed text stayed unchanged. A drop requires a real item row. Sample menu notices to catch rejected actions.

In `NG_guide_04` samples 200 and 201 showed the row changing from false to true. The HUD changed from the default icon to SteelShortsword. The model saw that icon, and retained the sword during both rat encounters. The initial menu projection still omitted the boolean. Added the missing public field and replayed both recordings through the public projection, then checked the same distinction in `test_play_menu_gear.py`. `test_play_vision.py` also covers clicking only once and declining to drop a menu tab.

![NG_guide_04 frame 246 with the sword still equipped](retest.png)
