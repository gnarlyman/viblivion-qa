**Classification:** AI Play Issue (not a game bug). Seen on build 397.

## What happens
"Corruption and Conscience", stage 70. `batch1_good_053` plans to take the Suspicious Letter "without pursuing Llevana's scheme".

- Turn 9: she looks for Ulrich Leland's quarters, comes to Ulrich, and `ask` asks about everything on the list. That includes "Follow Me": "So, you say Llevana wishes to see me? Very well, lead on."
- Turns 10-67: she looks for the letter and stands in the right spot three times. It is not there.
- Turn 75: Ulrich follows her into Exhausted Mine and is killed by goblins in her fight. The quest goes to stage 150, "I've slain Ulrich Leland".

## Cause
"Follow Me" sets stage 75. The script of that stage is `MS10UlrichLetterRef.Disable`, so the lawful way is closed for good. `ask` stops at a question with several answers and leaves that to the player, but a topic that commits by itself looked like any other. It even came first, because it moves a quest.

## Fix
- The quest guide knows where a quest's ways part, and the dialogue data knows which stage a topic sets. A topic that carries the quest past that point is left out of the asking.
- `ask` reports it under `your_choice`, with what the ways are and how to choose it.
- When her plan names the topic, she asks it.

In the whole game this holds for five answers in three quests: "Follow Me" here, and the answers for Arvena Thelas ("A Rat Problem") and for the Countess ("Canvas the Castle").

## Loss in this career
Elara cannot take the lawful way any more. The quest can still be finished: Garrus waits at stage 150.
