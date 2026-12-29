# {ID}: Defense of Bruma: Martin dies beside her while she fights somebody else

**Domain:** AI Play (fight, choice of target)

## What happened
`batch1_good_111`, 06:10 to 06:12 UTC: Elara fought well in the field (eight kills, never below 424 of 485 health). Martin fell from 179 health to 0 about 400 units away. The plan said to protect him, and `follow` was its first step. Its last version named the Xivilai that was attacking him, about 20 s before the end; the fight went on with a wounded one 14 m away first.

"Martin has been slain. All hope is now lost." ends the game with the load menu. The career went back to `batch1_good_111_t00221`.

## The question the code should ask
In a fight beside somebody whose death ends the quest: which enemy is on *them*, and how long do they last? The choice of target knows only what threatens her.

## Not checked yet
Whether a healing spell on Martin would have been possible, and how other targets were ranked at each choice.
