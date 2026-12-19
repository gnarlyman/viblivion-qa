# AI-116 · An older saved instruction persisted after a new quest notice

_Formerly H-310._

**Harness / QA Runner & Scripts · fixed locally.** On build 135, `L5_terra_38_t00239` recorded the task of visiting Thoronir. A [quest notice](update.png) appeared during the actual interview at physical turn 260. On decisions 27 and 30 Terra asked about the quest. It received the old assignment. `t00289` later recorded the new objective, watching his movements after closing. Neither a live marker nor the active tab was needed to establish the sequence.

The [journal](../../../src/vibqa/play/quest_log.py) now tracks newly observed titles in HUD updates and quest popups. Until a quiet save, requests for an affected entry, a matching guide chapter and jobs search mark the change as pending. Other quests remain readable. No guessed replacement text is returned. A notice can request a checkpoint without being a watched objective. The quiet-save and distance checks on an existing dialogue checkpoint remain in force. The driver can consult newer dialogue in the meantime.

Replayed the recorded physical samples at turns 240 through 288 against the actual two saves. The sequence changed from the old instruction twice to the old entry, `pending_checkpoint` with no stale entry after the notice, then the new task from `t00289`. [Observation](../../../tests/test_play_new_game.py) and [checkpoint](../../../tests/test_play_checkpoints.py) controls additionally cover duplicate notices, other quests and deferral near a conversation.
