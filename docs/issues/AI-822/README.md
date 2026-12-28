**Type:** AI Play Issue (`AI-*`), harness code. Not a game issue.

## Seen

`batch1_neutral_048` (Veyra, build 397) had a plan with the step "travel Garrus Darelliun", which needs the Suspicious Letter. She did not have it. At turn 32 she went to him all the same, "Give Garrus the evidence against Ulrich without bloodshed". The next plan took the handover for done: she brewed, walked to the Cheydinhal Bridge Inn, waited until 23:00 and went back to Garrus, who had nothing new (turns 40 to 60).

## Cause

`belongings.lacks` answers correctly for her pack at that turn. It was not asked. `RtPilot._settle` checks the first open step, and `_moves` checks the later ones only when a step is already on the list. The first step here ("travel Corruption and Conscience") was used up and left out, so the list was still empty, and the next step went on it without a check.

This holds for every reason in `_in_vain`, not only for things she lacks.

## Fix

Check every step but the very first open one, whatever is on the list.

**Code:** `src/vibqa/rt_play/pilot.py` (`_moves`).
