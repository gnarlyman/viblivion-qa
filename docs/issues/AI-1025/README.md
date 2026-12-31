**AI Play Issue (minor).** A swimmer keeps attacking an enemy who stands out of reach on the ledge above, and tries to heal where no spell works.

`vanilla_new_evil_014`, turns 634-657, water at Fort Cedrian (`0000605C`). Veyrala swam below a rock shelf. A Bandit stood 116 units away and 157 above, health 100%. For 2.5 minutes: four attacks ended `stuck` without a swing, seven tries to heal ended `unsafe`, four walks ended `stuck`. Then a step to the left led to the shore, and the health was restored. The session ended as `stalled` just after that (last gain 28 decisions before).

What is missing: none of these answers says "you are swimming: get to where you can stand first". `care` has that text (`AFLOAT`) for resting.

How often: in the last 78 sessions of the six careers there were 1,011 kills, and 9 attacks repeated from the same spot after `stuck` (81 s in all). 4 of them are the shut door of AI-1023, 3 are this case. So no new rule for repeats now.
