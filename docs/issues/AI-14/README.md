# AI-14 Better armor could stay in the bag or receive clicks below the list

_Formerly H-203._

**Harness / QA Runner. Fixed locally on build 135, game revision 5a9f1a0.**

`NG_reference_01` took both armor pieces from the chest on turn 6. The raw worn flags still showed the sackcloth shirt and pants through the next fights. The inventory count alone was insufficient evidence.

`NG_armor_01` started at the same verified node `NG_guide_04_t00366` using Sonnet 5.5. At turn 6 the driver could compare the cuirass against the worn shirt (+4 displayed protection, weight 30) and greaves against the pants (+2, weight 18). Both were acquired. Turns 8–10 tried to click below the visible list. After opening the clothing tab, turns 12–13 replaced shirt 00027319 with cuirass 000661C1 and pants 00027318 with greaves 000661C3. Total armor rose from 0 to 6. This was an 18-turn branch, $0.213524.

![Chest before taking armor](loot.png)
![Armor zero and a clipped list](before.png)
![Both pieces equipped, armor six](equipped.png)

In the assisted retest `NG_armor_probe`, the first selection on turn 8 opened the appropriate tab and matched a unique visible item again before the click. Both pieces were worn by turn 9.

![Retest via the appropriate tab](retest.png)

Use actual worn slots and compare all displaced pieces. Report base armor separately when the current effective rating of displaced armor is unknown. Skill, wear and enchantments can affect the choice. Equipping does not dispose of anything. Unknown worn data and ambiguous labels suppress the recommendation. `test_play_apparel.py` and `test_play_vision.py` cover partial observations, multiple slots, pickup weight, repeated labels and a changed menu.
