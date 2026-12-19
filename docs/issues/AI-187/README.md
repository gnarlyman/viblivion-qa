# AI-187 · Explain a delayed journal refresh after dialogue

_Formerly H-381._

**Harness / QA Runner · fixed locally.** On build 135 `L5_terra_107` decision 41 received a Watchman update during dialogue. The last save `t01270` predates the notice. Subsequent journal searches at 42 and 48 withheld the obsolete entry correctly but did not explain what would end the delay. The pilot [asked the same actor again](ignored.png), followed a stationary actor and finally [opened the current entry](entry.png) at 52.

When and only when a matching entry is pending and the save was deferred at the conversation site, the response now gives both options. Read the live quest tabs now, or move at least 500 units from the end of the dialogue when safe to allow a fresh save. The check and the explanation use the same constant. The journal lookup remains read-only. No distance rule or save policy changed.

`test_play_checkpoints.py` reproduced the missing information first. It checks the original position and 499 units, removes the distance message when a hostile is blocking the save and verifies the pending warning goes away after refresh.
