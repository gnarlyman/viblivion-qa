# When somebody else answers, the one she wanted counts as asked

**Class:** AI Play Issue (harness), not a game bug.

## What happened
`batch1_neutral_069`, model turn 45 (turns 464-493), The Count's Arms in Anvil. Veyra asked for Velwyn Benirus (`00003A98`). Jesan Sextius (`0000BC83`) stood in the same spot. The crosshair was on Velwyn for one frame, and the talk opened with Jesan ("Jesan Sextius, singer, composer, ..."). The result named Velwyn as the speaker, so Velwyn counted as asked and everything Jesan said was kept as Velwyn's. Found by incident #15.

## Cause
`talk.ask` replaced the name in the conversation window by the name of the person she wanted.

## Is the name in the window right?
Yes. In 444 recorded talks with 136 people, 135 people have one name only. The one with two is Velwyn: 19 times Velwyn, and this one time Jesan.

## Fix
When the window names somebody else, and somebody of that name is near, that person is the speaker: their answers are kept as theirs. The result says that the one she wanted was not asked, so the step in the plan stays open.
