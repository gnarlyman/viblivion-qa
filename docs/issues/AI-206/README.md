# AI-206 · Reassess a repeated refusal when disposition changes

_Formerly H-400._

**Harness / QA Runner, build 135.** In `L5_terra_115` decisions 176 and 178 the same request received the same answer at disposition 43. Decisions 181 and 191 then raised disposition to [55](first.png) and [64](second.png). The [topic remained available](topic.png) but the driver kept receiving `same_reply_count=2`. It left without testing the request at either value. Gold fell from 70 to 53 to 36 at `t01357`, `t01424` and `t01449`. At decision 197 the saved journal still showed an outstanding request.

A completed round or bribe can now change the conditions of a previous answer. Require a verified contact, valid samples in the same cell, the named persuasion menus, a completed click and comparable actual disposition values. Ignore advertised bonuses and mid-round changes. Restart the repeat counts for that speaker. A rise attaches the observed pair to the latest topic, surviving a reopened conversation or a continuation from that point. The next reply, a lower disposition or a quest notice clears the cue. Other speakers retain their own history. The driver chooses whether to ask again.

Replaying the records retains the two refusals at decision 179. Decision 183 now reports `[43, 55]` and decision 193 reports `[55, 64]`. The old implementation failed the control for a missing change after a bribe. Tests cover completed rounds, failed clicks, unchanged scores, another speaker's name, reopening, declines and new refusals.

**Live check.** The short development branch `L5_terra_118` started from `L5_terra_115_t01424` (`63202c031085`). After repairing gear, `118_t00020` (`e84d2a0140de`) still showed the refusal. Decision 13 saw the disposition pair on the topic and selected it. [The NPC agreed](agreement.png). The earned save `118_t00083` (`be72470c1331`) recorded the agreement at 53 gold. The earlier `115_t01449` (`fdd46285d941`) after another bribe still recorded refusal at 36 gold. These are different continuations, not a controlled estimate of model reliability. No threshold or specific topic is coded.
