# AI-245 · Reassess a journal search even when another priority is listed first

_Formerly H-440._

**Harness / QA Runner, build 135.** The [journal review](../AI-241/README.md) initially tracked only the leading short goal. In `L5_terra_138` the model ranked replenishing supplies first. The [job and guide checks](../AI-243/README.md) identified the castle inquiry as second. The driver kept pursuing it, repeatedly checking the same journal text.

Track the most recently checked exact title among the driver's ranked short goals. On a switch of titles start a fresh count and separate the activation evidence. Name a lower-ranked quest in the review and keep the reason for the actual first goal. A safe planning turn asks the driver to identify an activity and place. With an active attribute focus it can also compare one mapped outing, subject to access, supplies and threat checks. No destination or method is required.

The new test in `tests/test_play_agenda.py` failed without the review. After restoring the history through `L5_terra_138_t00475` (`584cd3eae3ba`), the first pages from decisions 0, 9, 21, 44 and 51 produced five reads spanning 56 decisions. The second page did not count. One delivered activation for the Unusual Painting appeared with this entry. The current journal remained at 30. No claim about the object's script.
