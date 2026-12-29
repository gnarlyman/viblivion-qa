**Class:** AI play / harness issue. Not a game issue.

## What happened

Seen by the user. `batch1_neutral_118` (Veyra, build 406), 05:50:05 to 05:51:42:

| Turn | Action | Result |
| --- | --- | --- |
| 426 | travel "Strange Door" (step 1 of the plan) | the map took them to "A Strange Door" |
| 428 | through the door | in The Fringe |
| 431, 434 | ask Haskill, twice | only "Let's be civil, shall we? Please, have a seat." |
| 435 to 437 | travel "Strange Door", called the next step of the plan | back out to the Heartlands |
| 438 to 443 | gather, listen, back in | |
| 444 | sit | Haskill's talk opens |

## Causes

1. A step "travel X" that the map has brought to X itself was booked as "the map took her near it, and something stopped her there". It stayed open and led out again. AI-906 covered only a new plan that begins with the way out.
2. `ask` passed the offer of a seat on as `greeting_only`. Haskill, Baurus and the Mythic Dawn sponsor say nothing else to whoever stands (condition GetSitting on the player). AI-905 made `sit` open the talk, but somebody had to think of sitting first.

## Fix

- `pilot._at_the_mark`: the step is done when the place the map took them to has the name the step asks for.
- `talk.ask`: when the only answer is the offer of a seat, take it and go on with the talk from there.

Related: AI-384, AI-905, AI-906.
