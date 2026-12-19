# AI-233 · Surface learned Charm effects when conversations stall

_Formerly H-427._

**Harness / QA Runner, build 135.** During `L5_terra_131` the free round was [capped at 58](../AI-232/open.png). Paying 17 would have left 6 gold. The driver could query spells but the current exchange omitted a relevant third possibility. The complete list included a target Charm power, Voice of the Emperor (`00047ADD`). Its single effect in the game data is 30 points for 30 seconds.

At a capped offer, a repeated reply after a verified gain or a dialogue already indicating persuasion as an alternative, surface a known temporary Charm option. Require a complete spell list and a single nonhostile, nondetrimental, non-area Charm effect of positive magnitude and duration on touch or target. Reject passive entries. Keep the name, range and timing visible. Learning a spell does not establish it can be used right now. Casting, checking the intended speaker and obtaining a different reply are separate decisions.

The old view failed the missing-option test. Controls cover missing, partial, mixed, passive, harmful and untargeted profiles. Replaying the actual observations gives no extra suggestion on decisions 50 and 55, then shows the power at 59, 81 and 96. No person, quest, form ID or desired score is specified in the behavior.

[The last round with Orok](practice.png) displayed a Speechcraft increase after the last saved checkpoint. The ability and the skill are separate. No rank increase is credited to this save.
