# AI-144 · Useful work lost during repeated greetings

_Formerly H-338._

**Harness / QA Runner · fixed locally** in `play/opportunities.py` and `session.py`. On build 135, `L5_terra_50` repeated a greeting that closed with the same sentence at decisions 193, 204 and 213. Terra stepped aside and listened, but repeatedly returned. Its earlier Scouting and development reviews did not mention a pending assignment already in its own journal.

In a planning moment after at least three matching closed greetings, compare up to eight recent saved quests with known work that could exercise a needed minor skill. Show at most one, with the last saved instruction and risk. Omit completed, stale, ambiguous and same-contact leads. The model chooses whether to take a detour. No extra interview or journey is prescribed.

The [Chorrol guide](https://www.supercheats.com/guides/the-elder-scrolls-iv-oblivion/chorrol-quests) and the QA copy of the game master (quest `000224C7`, stages 10, 30, 40, 50, 100, 120 and 200) informed a searchable entry for The Killing Field. The outcome depends on the two sons surviving. It promises no cash.

Offline replay at decisions 214 and 230 with verified `L5_terra_50_t01288` (`16fcffbbcf14`) and completed jobs reconstructed through the parent chain surfaces Valus's request to meet at Weynon Priory. A check without completion history would incorrectly suggest A Rat Problem. `tests/test_play_jobs.py` checks eligibility, completion, newer notices, contact overlap, danger and missing skill matches. This verifies the offer only.

`L5_terra_54` from the same checkpoint received the alternative on decision 8. It stayed at the inn. A later Listen triggered the [reunion notice](reunion.png) at decision 75. `t00307` (`315fef488bc6`) subsequently recorded the completion notification, final thanks and 104 gold. The new option was visible, but the pilot finished the current errand without switching to it.
