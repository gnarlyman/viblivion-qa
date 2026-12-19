# AI-62 · Guide search favored an earlier mention of the destination

_Formerly H-252._

**Harness / QA Runner. Fixed in offline replay.**

After fast travel to the camp, `MQ03_guild_01` turn 13 searched for `Kvatch siege`. The first page of [the reference](../../../src/vibqa/play/walkthroughs/find_heir.txt) covers leaving Weynon House. It mentions Kvatch in passing. The next page opens with Kvatch and covers the road and guards. Both pages contained the same number of matching words. The earlier one won.

[Search](../../../src/vibqa/play/walkthrough.py) now uses a paragraph's opening heading to break a tie when all its words were in the query. Exact phrases, word coverage and the current place retain precedence. Replaying the same query returns page 2. The [test](../../../tests/test_play_walkthrough.py) verifies a different location, an exact phrase on another page, a place match and unchanged guide progress. The active game continued with its original reader.
