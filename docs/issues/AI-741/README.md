# AI-741: The planner went by an old answer about her pack

**Type:** AI Play / Planning. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_shara_59`.

**Seen:** Shara bought the Glow Dust that Azura asks for, for 77 gold. Two plans later the planner wrote "Inventory reports no Glow Dust" and sent her to another alchemist. On the way it looked in the pack again, found the dust, and turned round.

**Cause:** What the planner reads stays with it for some plans (`looked_up`). The answers about her pack came from before the purchase: "No row matched", "count 0". Answers from the journal were already dropped when the quest moved on ([AI-636](../AI-636/README.md)), those about the pack were not.

**Fix, for every character:** An answer about her pack, supplies, goods, ingredients or gear is read again when what she carries has changed. This asks no model.

`situation-v1` keeps no such answers.

**Tests:** `tests/test_rt_play_life.py`.
