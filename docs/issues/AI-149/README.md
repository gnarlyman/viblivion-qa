# AI-149 · Stance and the cost of an interview

_Formerly H-343._

**Harness / QA Runner · fixed locally** in `play/v3.py`. In `L5_terra_55` decisions 68–69 Terra pressed Ready twice because equipment still appeared drawn after the first press. `L5_terra_57` reached disposition 55 after [three free rounds](../AI-148/README.md), hit a refusal and eventually spent 9 of 53 gold.

In the separate operator test `QA_L5_social_01` from `L5_terra_57_t00165` (`f19bd5ef7784`), [55](drawn.png) produced a [refusal](refused.png). We closed dialogue and pressed Ready. The stance flag was unchanged after 30 frames and clear after another 1.25 seconds. Reopening the same conversation showed [65](relaxed.png) and produced [the account](account.png). Gold remained 53 with no persuasion attempts between readings. The difference is observed for this character and witness. This branch is excluded from the campaign.

For a living, explicitly nonhostile person under the cursor, report the disposition risk of drawn equipment and the pickpocket risk of sneaking. After a Ready press with equipment still drawn, suggest giving the animation time. Suppress the cue when a live hostile is present. The model retains control. `test_social_stance_reports_risk_and_allows_the_animation_to_finish` failed before the change. All 38 focused tests passed.

Autonomous replay `L5_terra_59` started from the same earned save. Terra pressed Ready, observed the new stance immediately, opened dialogue and asked the question. [The response](pilot.png) and the quest text at decision 6 recorded Orok's account. Gold stayed at 53 through the interview. Neither the precise delay nor a particular disposition threshold is assumed.
