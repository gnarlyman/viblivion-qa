**Classification:** AI Play Issue (`AI-*`), harness code. Not a game bug. Reported by the planner (incidents #4), seen on build 397.

## What happens
The Iron Gate `0006EE29` of the Arcane University answers "No matter how hard you try, the gate will not move." `travel Raminus Polus` leads to it, the message is closed, and the next `travel` leads to the same gate again. `batch1_knight_042` met it six times in turns 453-473, and got in only when the planner named another door (`00003884`, turn 474).

## How common
Walks ended by this gate's message in the last 60 `batch1_*` sessions: **21**, in four sessions (`neutral_041` 4, `neutral_043` 8, `knight_042` 6, `neutral_044` 3).

## Cause
`ArcaneUGateScript` (`0006F3FF`) shows the message to a player whose Mages Guild rank is below 1, or who is expelled. That is the game's own rule.

The walk does not learn from it:
- `passage.activate` knows a refusal only by "is sealed", "is barred", "requires a key" and "needs a key" in the HUD lines. This one is a message box, and the event stays `attempted`.
- `session.blocked_gates`, which makes routes go round a door, is filled only from a lock prompt (`skills.remember_gate`). The gate has no lock.

## Fix to make
A door that answers its use with a message box and stays shut has refused. Remember it like a locked one, so that the next route goes round it, and forget it when it opens.

## Fix 2026-12-27
Merged in PR #110 (`7521b702`). A gate that refuses by a message is remembered. Covered by tests, not replayed in the game.
