# AI-373: AI play did not run the game with a player's thread settings

**Status: FIXED, scripted checks and two full Kvatch runs passed.**

The user: "iRHIWorkerThreads should be 1 i believe" and "one of the main purposes of ai play is to catch issues".

| Setting | Game default | AI play before | Now |
|---|---|---|---|
| `[Display] iRHIWorkerThreads` | 1 | 0 | 1 |
| `[BackgroundLoad] bBackgroundCellLoads` | 1 | 0 | 1 |
| `[BackgroundLoad] bLoadHelmetsInBackground` | 1 | 0 | 1 |
| `[PathFinding] bUseBackgroundPathing` | 1 | 0 | 1 |
| Loading threads made to finish | never | every frame | only for a picture or a hold |

`bPhysicsInterpolation` (1) and the game's render thread (on) were already right. Scenario runs keep background loading
and pathing off, to be repeatable.

## Why the setting alone was not enough

With the worker on, frames reach the screen later. The shim paired pictures with game state by counting presents. Loading
screens present more than once per frame, so the count ran ahead and the shim stopped waiting. In `wk_*_w1_*` the
pictures were 1 to 32 frames early, once 105, and nothing reported it.

The shim now reads the game's own record: the render thread is idle (`g_bRtBusy`), and the last frame the worker executed
is the last one handed over (`m_uiApiFrame`, `m_aExecutedApiFrame`). DLL: `E:\ViblivionQA\shims\play_target_e8fd0b7e`.

## Checks

Scripted sessions on build 357, old settings against new (`wt_*`, `wu_*`):

- Every picture in the new setup is from the same frame as its state. The old setup was sometimes one frame behind.
- Same step, same view: old and new differ by 0.1 grey levels, one step and the next by 8 to 104.
- Fight, menus, new game, fast travel, waiting and a long walk: all sessions with the new settings finished cleanly.
