# AI-178 · Follow a newly discovered quest back to a known contact

_Formerly H-372._

**Harness / QA Runner · fixed locally.** After [discovering The Forlorn Watchman](../AI-177/README.md), `L5_terra_96` searched for the title at decisions 18 and 34. A shared article led to a generic guide chapter. A search for the named contact in the street showed only a midnight schedule from 00:00 to 02:00. Yet the character had already [met Gilgondorin](first.png) in Silverhome on the Water at 12:42 in `L5_terra_92` decision 253 and opened barter. Merely having a daily package does not constrain all his other activities.

A unique exact quest title now requires a literal guide match or a relevant job reference. When no chapter matches, identify the miss and return the available journal evidence with any matching recent briefing. Pending updates still hide stale entries. Empty living-person surveys include the character's own last meeting place and game clock for a unique name. Never turn a past conversation into a current target.

**Live check.** `L5_terra_97`, build 135, same driver and level goal from `L5_terra_96_t00212` (`350a0dadb2b5`). At decision 1 the saved entry identified the innkeeper. The survey at decision 2 carried the 12:42 meeting and partial schedule. Terra returned to the previously visited inn and [spoke to him at 13:06](again.png). Decision 8 [asked about the Watchman](topic.png). A [continued reply](reply.png) carried the update. The saves at `t00058` (`70cdce61ac59`) and `t00122` (`76f4095c5b12`) show quest `00033E93` advancing from 10 to 18. `work_review.json` independently audited the interval as 17 decisions with unchanged gold and skill ranks.

A notice in the second part of a long answer used to lose its selected topic. Replay now carries the topic through a contiguous listen with the same speaker, joins overlapping subtitles once, and keeps the response through a repeated notice after zero-time lookups. Ordinary reminder age still advances. Covered by `test_play_new_game.py` and `test_play_curiosity.py`, including ambiguous speakers, incomplete dialogue, stale entries and available chapters.

**Permanent dialogue check.** The investigator chose the approach save and [registered the scenario](../../../scenarios/scripts/s_probe_dialogue_0000a129_0002ff55.txt) with the [earned fixture](../../../scenarios/fixtures/70cdce61ac59770a954894ebdd2b5437d8ecbdc57f18a706e4ed920991f1817d.ess). Investigation `6e5905695d0842a49a09a31c68c16cd4` used the following private run IDs. Both builds used the same Retail captures.

| Engine | Activate | Omit |
| --- | --- | --- |
| [Retail](retail.png) | 4, 2 | 1, 3 |
| [135](build135.png) | 6, 5 | 7, 8 |
| [151](build151.png) | 10, 9 | [12](omit.png), 11 |

Gilgondorin appeared in every dialogue trial. No omission opened the conversation. At frame 935 Retail had reached the topic list and both Viblivion captures still showed a spoken greeting. Both comparisons verified the interaction. The scenario checks conversation entry and displayed speaker. It does not test the choice of topic or subsequent journal change. No game defect found.
