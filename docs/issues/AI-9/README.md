# AI-9 Preserving instructions across decisions

_Formerly H-198._

**Harness / QA Runner and WebUI. Fixed locally on build 135, game revision 5a9f1a0.**

In `NG_auto_01` the driver saw a nearby NPC and chose to approach him on turns 8 and 11. The movement skill tried a locked gate on physical sequences 40 and 67. On turn 16 the guards told the prisoner to move aside. Sonnet took one step and approached guards instead. The run used no walkthrough. It stopped after 34 decisions and $0.41217.

The first version used [structured walkthrough objectives](../../AI_PLAY_POC_SPEC.md#guided-developer-qa). Keep recent speech or notifications, require a working note from the structured model driver and stop an approach when the crosshair reports a key requirement in the way. The same retreat action works relative to any nearby reference. No driver branch names an NPC, place or quest.

In `NG_guide_04`, starting at the model's own early checkpoint, turn 1 heard the order. Sample 17 advanced the objective. The model backed away and sample 34 opened dialogue. Model turns 5 through 9 handled the conversation. Empty stretches of speech use passive game turns. In the earlier `NG_guide_02` the conversation occupied turns 4 through 35, including repeated rejected listen requests. These examples differ in tools and prompt, so they do not isolate the walkthrough's contribution.

![Turn 1 and the instruction that followed in NG_guide_04](transition.png)

The detail view shows the exact instruction included in the decision request. Expand **Hint sent** in a turn for its advancement rule and any observed transition. The green text reports the event that led to a change. Source and advancement predicates are viewer metadata. In older logs with only the resulting observation, **After turn** records what was available then. A hint being available does not prove a later decision received it.

![Live walkthrough, source, and transition on the existing server](guide.png)

Verified in Playwright Chromium with `tools/ui_check.py` on a separate no-worker server (18791) and the existing server (8770). Opened the transition row and checked for page and console errors. Controls in `test_play_walkthrough.py`, `test_play_progress.py` and `test_ai_web.py` include stale samples, unsupported model claims, unrelated cells, changed speech and legacy events.

## Searchable reference

New Game now uses a prose reference by default. The [tutorial file](../../../src/vibqa/play/walkthroughs/tutorial.json) credits the [TESGuides walkthrough](https://tesguides.com/tes4/walkthru/tutorial.htm). There is no required step number or sequence of conditions. The model can search, read ahead or return to an earlier passage. The harness can offer a short passage on arrival or difficulty. Each decision records what the model received. An earlier excerpt visible in the viewer is history.

In `NG_reference_01`, Sonnet requested the guide on turns 56 and 59. The next requests to the model included the resulting passages on turns 57 and 60. The log also identifies automatic context on turns 0, 39, 63, 65, 80 and 86. The viewer distinguishes the origin, page and delivery turn. Expanding a turn shows the advice verbatim. Older ordered guides retain their transition display. Verified with Chromium on the separate no-worker server at port 18792.

![Requested guide passage and source](requested.png)

![Most recent passage in the viewer](recent.png)
