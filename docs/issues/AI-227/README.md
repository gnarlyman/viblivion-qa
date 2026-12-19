# AI-227 · Checkpoint an approach after residual motion stops

_Formerly H-421._

**Harness / QA Runner, build 135.** The two Terra pilots reached Withershins at `L5_terra_128` turn 43 and `L5_terra_129` turn 915. After 100 ms and 500 ms of neutral waiting the player was 2.43 and 2.03 units from the initial position, respectively. The previous one-unit limit stopped both attempts. Neither had a quiet pre-reading save. Discovery returned no qualifying activation.

These disposable scripted checks started from `L5_terra_126_t00946` and used the same approach on build 135. No model cost or campaign credit.

* `L5_shelf421_01` allowed four checks. The player was still moving. It captured only the post-reading save.
* `L5_shelf421_wait` kept waiting without activating. The fifth check reached [−220.9743, 101.8645, −2.0997] and the sixth matched. Repeated idling ended in the expected stall.
* `L5_shelf421_02` used the revised sampler. Turns 48 and 49 had identical position, camera and target `00074912`. The audit accepted each of the six waits. [Before](before.png), `t00050` (`2a96e99662c1`) showed Restoration 30 and nine major advances. [After](after.png), `t00054` (`a48858f70c85`) showed Restoration 31 and ten advances. Willpower credit went from seven to eight in the queued level. All 35 inventory entries matched. The gate sampled a transition without an Exit click. No autonomous investigation or Retail verdict is claimed.

Allow up to six checks in total. Never extend a continuing fade beyond four checks. Bound drift to one unit per 100 ms or two per 500 ms and four units overall. Still require two identical positions, unchanged aim, cell, health, target and permission and all existing safety checks. The audit checks the matching arrival, short initial wait, exact frames, delivered inputs and limit. Tests failed on the longer drift and six-check audit before the change. Negative controls include pending motion, excessive drift, a seventh long wait, wrong targets and input during a wait.
