# AI-83 · Finding training equipment and magic for the current build

_Formerly H-276._

**Harness / QA Runner. Fixed locally.** At `L5_terra_10_t00677` the Crusader had Intelligence in its focus and skill 5 in both Conjuration and Mysticism. Turn 677 contained no ordinary spells for either skill. The existing services search covered trainers and potion sellers. A first search by spell name alone missed Minor Life Detection when asked for Detect Life.

[Service search](../../../src/vibqa/play/world.py) uses the master file's [AI service flags](https://cs.uesp.net/wiki/OffersServicesC), repeated NPC spell references, normal spell records, school and effect names. `survey spell merchant novice Detect Life` searches by effect and [recorded mastery](https://cs.uesp.net/wiki/GetSpellMasteryLevel). `base_min_skill` follows the [classic mastery bands](https://assets.ctfassets.net/rporu91m20dc/34fPWpZYSQYmqaGG2yySAe/bcd18019c35900062ea00363ab3653b6/manual_oblivion-goty_ps3_en-us.pdf#page=13). Query `armor merchant` or `repair service` to find other providers. Paid repairs do not prove player Armorer progress.

From the Skingrad checkpoint position, the offline search returned Druja for Conjuration with Summon Scamp, base minimum 25. The novice query instead returned Tumindil with Turn Undead. Calindil was a lead for Minor Life Detection. Both novice records had a base minimum of zero. These are historical placements and capabilities, with no evidence of stock, current location, availability, affordability or casting success. Confirm actual services in-game. [Vision](../../../src/vibqa/play/vision.py) requires a matching living, non-hostile actor for a live contact and never returns the same loaded reference as an alternative static match.

[World controls](../../../tests/test_play_world.py) exercise both fresh and cached indexes, repeated spell fields, missing records, passive powers, the wrong skill tier and dead, hostile, unknown or mismatched people. [Opportunity controls](../../../tests/test_play_opportunities.py) exercise the saved rank and a previously learned spell.
