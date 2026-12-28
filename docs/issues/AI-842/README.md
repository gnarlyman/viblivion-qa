**Classification:** AI Play Issue (`AI-*`), harness code. Not a game bug. Reported by the planner (incident #7), seen on build 397.

## What happens
`batch1_good_043` may use the Iron Gate `0006EE29` of the Arcane University. Turns 338, 342 and 344 each end in `timeout` in front of it, with 9477-9480 units still to go. The fourth walk (347) gets through.

## Record (turns.jsonl 12983-13033)
1. She opens the gate from (38192, 48401). It is open after about 130 frames.
2. She walks on, is stopped at (38211, 48390), beside the gate's opening, and gets no farther.
3. The harness takes the open leaf for what holds her up (`_Gates._shut`) and looks for it with the crosshair for 28 steps.
4. It uses the gate at 13021. Afterwards the gate is shut.
5. She opens it again from the same spot, is not let through, and it shuts again.

The gate also shuts by itself: `ArcaneUGateScript` closes it once it has stood open for 5 seconds. So time spent aiming beside it is lost.

## Not known yet
What stops her at (38211, 48390). The leaf is drawn around (38171, 48281), so it is probably the post, not the leaf.

## Fix to make
Step back in line with the opening before walking on, instead of shutting an open gate that is not in the way.

## Fix 2026-12-28
It was the post: the middle of the gate is at (38146, 48323), and she stood 79 units beside it. She now goes before the middle first. Replay from `batch1_good_043_t12961`, build 398: before (`lab_ai842_old`) two timeouts at the same spot as in the career, after (`lab_ai842_new`) through the gate on step 36.
