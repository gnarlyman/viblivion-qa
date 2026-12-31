**AI Play Issue** (guide and `listen unseen`). Seen in `vanilla_new_good_007`, turns 530 to 561, quest "A Rat Problem", stage 70. The session ended as stalled.

**What happened:** the quest wants the player to see Quill-Weave lay out meat. Brienne listened inside Quill-Weave's house, then right at its door. Nothing came of it, and the plan had no better place to offer.

**Cause:** the script `FGC01QuillweaveScript` sets stage 80 only if, at the end of the package that lays the meat, the player is within 2000 units of Quill-Weave and `Player.GetLOS` is true. For the player that also needs Quill-Weave inside the camera's view. The meat goes to marker `00036639` behind Arvena Thelas' house, about 2,800 units from Quill-Weave's door. The guide gave neither place nor hour, and `listen unseen` never turned towards anybody.

**Fix:** the guide's step has the hour and a place to stand (530 units off, clear sight checked on the solid map). Whoever listens unseen at a quest's place now faces the person that the quest's step names (`quest_spots.watched`), at each look. This holds for every quest with such a place.

**Note:** Brienne saw the meat being laid by chance in `vanilla_new_good_008`, on the old code.

**Correction after two labs:** the package that lays the meat has a condition of its own, `GetLOS player == 0`: Quill-Weave does it only while not seeing the player. In `lab_carry53` Brienne stood in the right place, with Quill-Weave in view for three hours of the game, face to face, and nothing happened. So `listen unseen` now goes round behind the back of whom it watches, once they stand still and look towards the player and nobody has spoken. In `lab_carry55` the journal moved on the second watch.
