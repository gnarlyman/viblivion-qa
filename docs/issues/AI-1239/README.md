# The search leads to the locked secret door of Xaselm again and again, even from inside by the front door

**Class:** AI play (harness), finding the way. 2027-01-01, 17:25 MST.

## Seen
`batch1_neutral_227` (Veyra, steps 526-558) looked for Relmyna Verenim. The way led to the secret entrance of Xaselm (`0001AE39`), which opens with the Key to Sanctum and Gardens only. Veyra waited there for 21 hours, then went in by the front door. Inside, the search for Relmyna led straight out again and back to the same secret door.

Four days of records: 21 visits to this door, 13 by Urzara (`batch1_knight`, sessions 216 to 226) and 8 by Veyra (217 to 227). Over all outside doors that need a key: 61 doors, 96 visits, 35 of them by somebody who had been there before.

## Why
`levers.no_passage` remembers a door to another place that she found locked, and the ways then leave it out. It did so only indoors, because "the doors of a town open in the morning".

## Fix
An outside door is remembered too when it has no lock to pick ("Needs a key") and nobody whose day is spent in that house unlocks it (`World.opened_daily`, from the packages of the people: 375 houses). The old rules for another look stay: the key, its quest, or after three hours, then six, and so on where somebody lives there or a script may open it.

## Checked
On the stored map of the game, with the door left out, the way is: front door `00013178`, `0001866D`, Root Door `0001868D`, Relmyna. Found in 0.8 s.
