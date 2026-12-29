# {ID}: Veyra agreed to follow Eldamil and went looting instead; Orthe attacked

**Domain:** AI Play / Quest. Not a game bug. Found on 2026-12-28 in `batch1_neutral_108`, decisions 28 to 39.

## What happened
1. Veyra: "Fine. I'll play along." Eldamil: "Good. Follow me, and don't worry." The plan said the same.
2. Decision 29 searched a body 71 m away, 30 mended gear there. Only then came `follow`, twice `stationary`: Eldamil stood and waited.
3. Repair and practice followed. "Prisoner! Into the cage, now!" was heard at decision 39, when Orthe was already an enemy. The harness fought him, he died, and Eldamil died a little later with nobody near.

## What the game does (`OrtheScript`, quest MQ15)
From stage 58 on (the ruse is agreed) Orthe attacks as soon as the player is more than 1,500 units from the cage marker. The walk to the body most likely did that; the stage itself was not looked up in the recording.

The quest goes on without the ruse: Orthe's key opens the gate, and Eldamil comes back to life from stage 68 on.

## Wanted
Whoever has just agreed to go along with somebody ("Follow me", or a plan whose next step is `follow`) does that first. Loot, repair and practice wait until the scene is over.
