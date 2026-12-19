# AI-176 · Reconcile a late quest notification with a paid interval

_Formerly H-370._

**Harness / QA Runner · fixed locally.** `L5_terra_89` consulted paid work at decisions 137–138. Canvas the Castle had only an unfinished example of 312 decisions and a net loss of 13 gold. The earlier paid recording `L5_terra_62` failed the driver audit. It stays excluded.

`L5_terra_94` on build 135 resumed an earned late investigation at stage 60. The pilot obtained the portrait and returned it. The last measured span began with `t00160` (`1531ef0b140d`). The stage 100 entry and 260 gold were saved at `t00370` (`716fd43217df`). The hand-in paid 200 gold and the net change over 50 decisions was +190. No skill ranks changed. The first automatic `work_review.json` correctly recorded the saves but missed the notification after the inventory save. The next save `t00426` (`15f78e6a0317`) confirmed completion.

Post-session review now records the next receipt separately if the only new completion matches and journal entries, balance, class, level and ranks still agree. It does not lengthen the measured interval. A fresh audit on the same recording produced the [reviewed example](../../../src/vibqa/play/walkthroughs/work_history.json). This is the end of a previously started assignment. The older unfinished interval remains visible too.

Sampled level campaigns archive a write-once review after game cleanup. Reject failed source audits, retain diagnostics and leave the reference frozen until reviewed. `tests/test_play_work_history.py` checks delayed notices, unrelated completions, incompatible saves, write failures and stable example selection. The delayed case previously returned false.
