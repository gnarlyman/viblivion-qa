# AI-199 · Retire stale estimates from the driver's goal summary

_Formerly H-393._

**Harness / QA Runner.** On build 135 Terra planned in `L5_terra_111` decision 0 with three Willpower ranks left. Decision 19 and `L5_terra_113` decision 88 on a child branch both showed two remaining in `last_checkpoint` while repeating the earlier three in `your_plan`. `L5_terra_112` decision 235 repeated two available major ranks when its last save had only one.

Record the saved level, remaining major gains and chosen attribute gaps visible when the model set its plan. If comparable fields change, keep the ranked goals and live checks but withhold old free-text reasons from the short driver summary. Show a review cue. The full recorded reasons remain available through `consult goals` and session records. Replacing the plan resets the comparison. Missing data, unchanged counters, fractional changes and danger retain the regular behavior.

The new test failed when the old summary repeated an obsolete estimate. Replaying the parent and child observations now flags both without changing the original plan. The focused agenda and investigation checks passed 93 tests. This verifies information delivery, not a change in Terra's decisions.

In the live pilot `L5_terra_115` the first decision replaced the old plan with one listing a single Endurance rank and two Willpower ranks. The inherited agenda in `L5_terra_114` decision 0 showed a review cue and retained the long-term level target.
