# AI-60 · Alchemy hid the ingredients in occupied slots

_Formerly H-250._

**Harness / QA Runner. Fixed locally in replay of build 135.**

In `MG_brew_01` the screen showed [Add Ingredient](empty.png). The transparent parent tile exposed `IngredientOne` instead. After a [selection](choices.png), the same identifier persisted. Even with [two ingredients selected](filled.png) the observation gave no indication of which slots were filled. The effect preview was readable and Terra managed the craft despite the missing information.

Clean alchemy observations now read the visible child label and retain the parent as the click target. An empty slot and an occupied slot have different labels. The separate item picker also gets the same single-click protection as alchemy. Repeating a selection when two consecutive menus look the same could consume another item.

Replaying turn 622 through the corrected reader returned Cairn Bolete Cap, Lady's Mantle Leaves and two Add Ingredient choices. The original returned four internal names. The [label and click tests](../../../tests/test_play_alchemy_menu.py) include a hidden child, an unchanged selection and a dialogue retry control.
