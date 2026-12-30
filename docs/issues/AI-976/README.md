**AI Play Issue.** Incident 113, `batch1_neutral_165` / `166`, "Ghosts of Vitharn" (SE32).

**Seen:** at stage 130 the guide said "Give Hloval Dreth the ghostly Dagger". Hloval was helped already. Althel (stage 95 not done) and Desideratus (60 not done) were not mentioned, and the plan went on with "Althel and Hloval are ready".

**Cause:** the guide goes by the highest stage alone. The three defenders of Vitharn can be helped in any order, each with stages of their own (30-60, 70-95, 100-130). A look through the journals of the careers' last 400 saves found no other quest with an entry and such independent parts.

**Fix:** a step can be marked `any_order`. It stays "to do now" until its last stage is among the done stages of the save, and is named as done after that.

**Checked:** on Veyra's save `batch1_neutral_166_t01627` the guide gives the doll and the arrows, with "Done: Hloval".
