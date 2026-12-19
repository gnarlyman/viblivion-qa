# AI-112 · Repair rows below the list received clicks in the footer

_Formerly H-306._

**Harness / QA Runner & Scripts · fixed locally.** In `L5_terra_33` the driver selected Iron Greaves at 68% four times (decisions 200, 255, 256 and 263). A visible row in the tile tree extended underneath the footer. The click missed. No rank or repair was earned for selecting that label.

![Original menu with the intended row beneath the footer](miss.png)

In `v3.py` the personal repair list now respects its own scroll bar and the visible inset of the pane. A clipped entry is reached by scrolling, reading the menu again and locating the intended item. Controls in `tests/test_play_menu_gear.py` failed for the old geometry. Replay of the old menu now moves the thumb instead of clicking around pixel (306,345).

Terra chose the same repair independently on decision 13 of `L5_terra_36`, resumed from `L5_terra_33_t01753`. It took two input steps (81 frames). Condition rose from 68% to 75% and the last hammer was consumed. Earned save `L5_terra_36_t00026` (SHA-256 prefix `52c7336fbac8`) confirmed Armorer 11 to 12, seven Endurance gains, still seven major gains. This checks the harness on build 135 only.

![Iron Greaves in view after scrolling](scroll.png)
![Condition after a real repair and skill increase](repaired.png)
