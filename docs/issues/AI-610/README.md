# AI-610: She looked for an offering that was already in her pack

**AI Play** · fixed · seen in `rt_life_12`, 205 to 460 s

Martin needs a Daedric artifact. The guide says that Meridia takes Ectoplasm, Bonemeal or Mort Flesh. Mazgra had Bonemeal. The planner searched for Mort Flesh, Glow Dust and Troll Fat, and saw the Bonemeal three plans later.

**Fix:** the guide's answer about a quest lists what it names and she carries (`in_your_pack`). The short text about each open quest says it too.

Test: `tests/test_play_quest_guide.py` (`test_what_a_quest_asks_for_and_she_carries_is_said`).
