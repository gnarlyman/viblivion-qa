# While the planner thinks, she goes back and forth through the same door; and plans search places without the plant

**Kind:** AI Play Issue (decision model and planner input). Minor: about half a minute lost. Not fixed.

`batch1_good_207` (Elara), steps 844â€“874, 2027-01-01 00:51â€“00:53 UTC, in Bravil on "Seeking Your Roots" (28 of 40 Nirnroot; one more found at step 842).

- Steps 844â€“853: Chapel Hall â†’ Great Chapel â†’ Chapel Hall â†’ Great Chapel â†’ Chapel Hall â†’ Great Chapel, each time because "the next door on her way" or "back to where she came from" was on offer while no plan stood. Steps 862â€“874: the same at the City Swimmer's House and at the city gate.
- The plan that came then sends her to the 3rd floor of the Mages Guild "to search for Nirnroot". `survey Nirnroot` in Bravil had not listed that floor. The planner guesses, because the survey does not say that its list is all there is.

To look at: a door she has just come through should not be the move that fills the wait for a plan; and a survey for a plant should tell where the nearest ones that are left stand, and that there are no others in this town.
