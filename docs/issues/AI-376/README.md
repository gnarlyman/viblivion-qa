# AI-376: play in real time, and stop the game only while the model chooses

**Status: BUILT, on with `--real-time`. Two full Kvatch runs passed on the final version (`shara_kv_rt7`, `rt8`).**

The user: "one of the main purposes of ai play is to catch issues" and "it would be ideal if ai-play was not causing
abnormal issues". The game used to be stopped for every step of her code: about 6,500 times in one Kvatch run. No
player's game does that.

## What it does

- **The game runs on.** At the end of a step the shim writes what it sees and goes on. The next step's input is taken in
  the frame it arrives. Only a decision of the model stops the game (`hold 0` in the act file; `session.stand_still`).
- **The real clock.** The game reads the real time, less the time it was held. Its own limiter keeps 60 frames a second.
- **Keys stay down between steps.** A walking key let go on a step's last frame is kept for the next one, at most 0.1 s.
- **Pictures** for the record are taken twice a second. The model still gets the picture of the very frame it stops at.
- **Time is counted whole.** `frames_run` holds the frames that passed between two steps as well.

Without `--real-time` nothing changes: that mode stays for comparing two versions of her code.

## Measured (build 357, `rt_fight_*`, `rt_road_a1`, `rt_door_*`)

| | Stopping at each step | Real time |
|---|---|---|
| Stops in one fight | about 300 | 2 to 4 |
| Her code answers after | the world stands still | 1 frame (median and 9 of 10) |
| Pace | - | 55 to 56 frames a second |
| Same fight, won | 11 of 11 | 9 of 9 |
| Health it cost | 28 on average | 36 on average |

## Full Kvatch runs from the portal

| | Stopping at each step (5 runs) | Real time, final version (2 runs) |
|---|---|---|
| Passed | 5 of 5 | 2 of 2 |
| Decisions | 160 to 202 | 142 and 156 |
| Lowest health, of 219 | 91 to 101 | 87 and 91 |
| Health lost per kill | 24.2 | 24.3 |
| Shield up when a blow landed | 32% | 30% |
| Stops | about 6,500 | 153 and 197 |

On earlier versions `rt1` passed with the shield fault below, and `rt2` failed ([AI-377](../AI-377/README.md)). `rt3` to
`rt6` were stopped by hand to change the code.

Most blows that meet no shield come while her own swing is under way: 85 percent of them, with stops. That is a matter of
tactics in both modes, not of real time.

## Found on the way

- **The game's "can reach its target" flag goes stale.** A Clannfear 110 units away was biting her with the flag at "no".
  She gave up such enemies as unreachable. Now one that comes closer by its own steps, or stood beside her in the last
  ten seconds, has a way (`reach.py`). The enemies that truly could not reach her are still recognised in the recordings.
- **Holds waited 0.2 s for loading threads that were asleep** (172 times in `shara_kv_set1`). The shim took a thread for
  just woken after it had gone back to sleep. Gone in `rt_door_c*` to `e*`.

- **Her shield went down unseen.** The user asked whether she still deflects blows. In `shara_kv_rt1` she did much less:
  when she was on guard as a blow began, the shield was up at the hit in 35 percent of cases, against 100 with stops.
  Letting go of the walking keys between two steps also let go of the shield button, and the fight code went on believing
  it was down. Now only the walking keys go up, the shim reports which buttons are down (`buttons`), and the fight raises
  the shield again when it is not. In `rt_door_f*` it was up in 196 of 196 steps, before that in 505 of 627.
  The first real-time figures above (health lost, `rt_fight_*`) are from before this fix.

## Next

Step 2: no stop for the model either. Her code looks after her while it thinks.
