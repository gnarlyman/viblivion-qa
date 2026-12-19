# AI-76 · Later launches exceeded the shared game limit

_Formerly H-267._

Recurred on December 16 in `L5_terra_10`. At 07:31:27 UTC the admission record showed nine existing processes, zero reserved slots and a cap of twelve. By 07:43:54 UTC twelve independent `s_repro_idle_long` captures were active alongside this game. A second process count confirmed thirteen. Stopped the play session through its normal channel. Its result recorded a clean sandbox removal and no owned game left. The host returned to twelve. Database readback showed only those other captures running, IDs 9930 and 9934–9944. The paired investigation will wait for those captures to clear.

**Harness / QA Runner. Open.** On December 16, 2026, the admission record in `L5_terra_08/result.json` showed one existing process, no reserved sweep slots and a cap of 12 at 07:03:55 UTC. This play session started one game on build 135. At 07:11:38 UTC PowerShell listed 13 games. Grouping `Get-Process Oblivion*` by process name at 07:11:47 confirmed 13 `Oblivion64` processes. We stopped the play session through its normal control channel and verified sandbox removal and no owned game left. The host count at 07:11:54 was 10.

The active runs endpoint showed independent `s_repro_idle_long` captures including runs 9878–9882 and 9884 across multiple builds and owner PIDs at 07:12:28. No active sweep reservation was visible. The game total includes processes outside that endpoint. The exact launcher responsible for the last slot is unverified. Leave other users' processes alone.

[Play admission](../../../src/vibqa/play/store.py) counts current games and reservations before launch. That check cannot reserve capacity against later launches that bypass admission. Check every game launch path against the same host limit. Test contention with simulated process counts and concurrent launchers. Do not intentionally overload the host to reproduce this issue.
