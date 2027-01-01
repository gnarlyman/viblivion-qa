**Classification:** AI Play Issue (`AI-*`).

## Observed (`batch1_knight_228` step 48, incidents #661, #671)
"Information at a Price", stage 30. Eridor asks where the vampires are. Options: "Yes, Bloodcrust Cavern", "No.", "They're already dead." The fast choice took the first one (0.68 sure, in 0.16 s). Then about 250 decisions at Eridor, whose greeting has only "I have some questions." and "Nevermind." left.

## Root cause
- "Yes, Bloodcrust Cavern" sets `MG13Information.tipoff` to 1. Eridor's two lines that ask for information need `tipoff == 0`. Only they lead to "Yes, here's some Vampire Dust.", which sets stage 50. So the peaceful end is shut for good. What is left is to kill the hunters (stage 40), which a lawful good character does not do. This is how the game's data is built, no fault of the build.
- Nothing told the choice which answer leads on.
- The brake for a quest that does not move did not count this one: H-539.

## Fix
`dialogue_gates.Gates.goes_on`: when only one of the answers shown leads to a later stage of a quest she has, at once or by further questions, that option says so. 278 questions in the game have exactly one such answer. In 306 recorded questions of 93 sessions 31 are marked. 23 of them were chosen anyway; among the other 8 are Eridor, Roland Jenseric and Eldamil.

## Open
- Urzara cannot end this quest in peace any more, and the Mages Guild's story stands still with it. The brake lays it aside now.
- Nothing tells the planner that a line is shut for good (the quest's variables are known at each save).
