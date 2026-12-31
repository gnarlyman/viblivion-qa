**AI Play Issue.** In the battle for Bruma Urzara (`batch1_knight`) killed Viera Lerus, a guard with 7 health left, with a heavy blow meant for a Dremora. That counted as murder, and it closed the Knights' armor to them.

**Cause:** a power attack or lunge takes about a second to come down and carries the attacker forward. `companions.in_the_way` looked only at where everyone stood when it began, and took a sound foe in between as a shield. The Dremora stepped aside.

**Rule (owner `play/companions.in_the_way`):** before a heavy blow, a friend within the blade's cone and reach counts even behind a sound foe, if such a blow would kill them (100 health or less). Quick blows are unchanged.

**Measured:** 10 of 391 heavy blows in 8 recorded sessions (5 Bruma tries, 3 of Elara's) would have been held back.
