# ~~AI-43 — A supply offer could end in repeated attempts on a locked chest~~

_Formerly H-233._

**Harness / QA Runner. Fixed locally on build 135 (`5a9f1a0`).** The guide suggested optional supplies after the instruction to leave. Later, the driver heard permission but still treated it as immediate access. It also compared each item with worn clothing even after taking better gear for the same slots.

## Evidence

* `MQ03_terra_01` left Weynon House on its first decision. `MQ03_terra_05` reached Rending Halls with zero armor, two gold and a Steel Shortsword. The character died there and again on recovery.
* `MQ03_gear_01` selected Assistance. It approached Jauffre's Chest (`00024E5E`), tried to open it five times and left without supplies. The [Hard prompt](locked.png) remained. Each activation produced [the lockpicking screen](lockpick.png). The driver closed it without using picks. The branch was stopped after departure.
* The [walkthrough](https://www.tesguides.com/tes4/walkthru/jauffre.htm) describes Jauffre walking over to unlock the chest. In the QA master, `JauffreScript` (`0001EE20`) unlocks the chest and changes its ownership when package `0005D2CE` finishes. Hearing the offer does not establish completion.
* `MQ03_gear_02` also reached the lock screen once. After another guide lookup, the driver [stepped away and waited](wait.png) for five seconds. The Hard prompt cleared and the same reference opened [the container](open.png) at turn 28. The driver transferred three iron pieces and [then took leather pieces](duplicate.png) for the same slots. It left the two Potions of Healing in the chest. The [greaves click](../AI-44/README.md) needed a separate correction.

## Changes and checks

The [local guide](../../../src/vibqa/play/walkthroughs/find_heir.txt) explains Assistance and what to expect before travel. Shared observations now label an exact lock prompt on a targeted container or door. Only a unique guide passage naming both the place and target is eligible. An ordinary pickable lock does not mark the route impassable. See [delivery and rearming tests](../../../tests/test_play_new_game.py) and [wrong place and chest controls](../../../tests/test_play_continuation.py).

The [gear comparison](../../../src/vibqa/play/apparel.py) now lists the best base protection already packed for those exact slots separately from what is worn. Enchantment, weight and actual condition can change the choice. [Tests](../../../tests/test_play_apparel.py) cover partial slot overlap, equipped items, uncertain inventories and actual equipment changes. Equipment choices remain with the driver.

## Repeat from the same Weynon save

`MQ03_supply_01` used the updated guide, comparison, lock advice and [inventory sampler](../AI-44/README.md). Turn 31 delivered a lock hint for Weynon House and Jauffre's Chest. Terra backed away, waited twice and opened the chest on its first activation. No sample showed the lockpicking menu. At turn 52 the comparison for Leather Boots showed +2.5 over the sandals but −1.5 against the Iron Boots already in the pack. Terra left all leather pieces, switched to [Alchemy](potions.png), took two Potions of Healing, one Potion of Sorcery and one Weak Potion of Fire Shield. All three [iron pieces were worn](worn.png) by turn 75. The player still had two gold. Several inputs changed together. This confirms the workflow and leaves its success rate unmeasured.
