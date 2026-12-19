# AI-74 · A previous quest update kept appearing after the player read the journal

_Formerly H-265._

**Harness / QA Runner. Fixed locally on build 135.** `L5_terra_07` turn 289 opened the [active journal at 10:42 pm](watch.png). It said to guard the shop. The entry disappeared from observations when the menu closed. An earlier quest update remained in `recent_speech_and_notices` through turn 297. Terra changed its note to reporting the incident. The actual stage stayed 20. The driver later reopened the journal at the inn and returned to the shop. The trace establishes conflicting information, not the precise cause of the model's choice.

For New Game play, [the session](../../../src/vibqa/play/session.py) retains one entry visible on the Active Quest tab or in a journal popup. The field `last_read_quest` identifies the source as a previous reading. It can carry across an area change or a checkpoint on the same goal. A new quest notice clears the entry and appears in the current observation. Old quest changes no longer occupy the persistent speech summary. No private watch state, marker or hidden stage is sent to the driver.

The [regression test](../../../tests/test_play_new_game.py) distinguished a completed quest list, the active entry, an older entry, ordinary speech and a fresh update. Replaying raw observations from turns 289 and 296 retained the instruction to stay in the store along with the recent farewell. The [popup](../../reports/main_quest/burglar-update.png) at turn 609 supplied the instruction to report back without a HUD line. The replay of turn 611 retained that new entry. Adding a fresh notice cleared it.
