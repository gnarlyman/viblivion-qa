# {ID}: Storing things ends the session when a staff with shots is in the pack

**Domain:** AI Play Issue (harness). Not a game bug.

`batch1_neutral_112` and `batch1_neutral_113` (Veyra) ended with `KeyError: '00091326'` at the chest in Benirus Manor.

**Cause:** `stash.check_action` looks up everything that must stay in the pack among the weapons and the armor. A staff with shots left must stay too (AI-496), but is in neither list. It has been so for as long as staffs are kept; it showed when Veyra's Greater Staff of Fire was recharged (AI-901).

**Fix:** a thing in neither list is known by its name alone. The staff stays, and the rest can be stored.
