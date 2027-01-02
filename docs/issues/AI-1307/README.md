# At the Gatekeeper with Bone Arrows and no bow, and then shut in behind him in the gate passage

**AI play issue.** Found by `@claude-lead` from raw incidents #837 and #163 (`vanilla_new_knight_071`, Mograsha, The Fringe, 2027-01-02).

## Seen
- Mograsha has the Gatekeeper Bone Arrows from Jayred Ice-Veins (step 136: put on) and no bow in the pack. Step 162 looked for one ("Locate a legal source of a bow"). With the sword the fights end `hopeless` seven times: he heals 20 to 27 health a second.
- From step 203 on Mograsha stands in the passage of the locked gate (about -31750, -1593, 1557). The pictures show the Gatekeeper filling the only way out, 145 units away. He does not strike once (407 of 407 health for 60 steps), and Mograsha cannot pass.
- Every walk ends `stuck` or `same_blocked_route`. `repair`, `ask` and `loot` are refused (`hostile_near`). 66 steps without progress.
- `attack` ends `unreachable` ("it cannot come to you, and you cannot get to it") although 6 to 9 blows had just landed (630 -> 413). The words are wrong: he can be reached, he only heals faster.

## Causes
1. The guide says to get the arrows and does not say that they need a bow. Nothing warns of arrows of a quest without a bow.
2. Nothing says "he stands in the only way out". The character looks for another house to run to, again and again.

## To do
- Guide of "Through the Fringe of Madness": get a bow before the fight (shop in Passwall).
- `duel`: no `unreachable` after blows that landed in the same fight.
- The answer of a walk stopped by a living body in a passage should name it, so that the plan waits until it moves or lures it away.

## Correction, 2027-01-02 10:15 MST
Mograsha was not shut in by the Gatekeeper. His blow had thrown them through the closed gate (G-231). They stood behind it, out of the playable area, and struck him through it. That is why he did not strike back and the game gave no way between them: "unreachable" was the right answer. The idea of no "unreachable" after blows that landed is dropped.

What stays:
- The guide must say that Bone Arrows need a bow.
- A character that has come to the far side of a shut gate must notice it. Saves made there must not become the start of the next session. One case so far; in three other sessions checked there is one further possible crossing of a locked door (batch1_knight_246, turn 14051, door 000303D9, not looked at).
- `@agy-lead` has put the career back to the save vanilla_new_knight_071_t03378; 074 plays on from there.
