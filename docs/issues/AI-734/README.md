# AI-734: An old errand sent her to a Countess who had already promised

**Type:** AI Play / Goals, Planning. **Status:** fixed, seen in `rt_shara_58`. Found on 2026-12-26 in `rt_shara_57`.

**Seen:** The goal named the three people that "Allies for Bruma" still points at ([AI-730](../AI-730/README.md)). The planner sent Shara to the Countess of Chorrol all the same, who had promised her soldiers long ago.

**Cause:** Her errand, written in the life before, said "Seek Chorrol's aid instead: ask Countess Arriana Valga". An errand outlives a life, and the planner trusts it more than the goal beside it. Nothing told it that the errand was out of date.

**Fix, for every quest with targets that are each settled by a stage of their own, every character and both drivers:**

- `quest_targets.settled` lists who has given all that an open quest wanted of them, when no such quest wants more.
- An errand that names one of them now says so: "Out of date: Countess Arriana Valga has given all that "Allies for Bruma" wants of them. Write it anew."
- In `rt-play` a step that goes to such a person *for that quest* is closed. For any other reason she may still go.

**Checked with a real save:** for Shara it lists the rulers of Bravil, Chorrol, Anvil, Leyawiin and Cheydinhal.

**Tests:** `tests/test_play_quest_targets.py`.
