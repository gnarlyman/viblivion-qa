# AI-115 · Service charges were reported as hammers and personal Armorer practice

_Formerly H-309._

**Harness / QA Runner & Scripts · fixed locally.** Build 135 `L5_terra_36` decision 174. The [merchant's screen](smith.png) showed two gold and six gold to repair the boots at 72%. The driver saw two repair hammers and no costs. At a smith the footer tile `hammer_number_text` shows the player's remaining gold. An earlier personal repair used that same field for a [real hammer](../AI-112/README.md).

Visible costs or a Repair all control identify the paid service. The [menu](../../../src/vibqa/play/v3.py) now shows the balance as gold and separates price from condition. [Activity history](../../../src/vibqa/play/practice.py) excludes service transactions including older saved observations that showed Repair all. Selecting a paid repair cannot be credited as personal practice or counted against the method's confidence.

Replaying decision 13 returned one hammer. Replaying decision 174 gave gold two, repair price six and condition 72. Save `L5_terra_36_t01146` (`55e7b4730b4d`) recorded five gold spent since entering the shop, with Armorer still 12. Four new controls failed with the old behavior and passed in [menu](../../../tests/test_play_menu_gear.py) and [practice](../../../tests/test_play_practice.py) tests.
