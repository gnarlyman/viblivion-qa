# AI-768: A run that leaves the sewers is judged "unverified"

**Type:** AI Play / Judge. **Status:** open. Found on 2026-12-26 in `start_03_001`.

**Seen:** Mirelle opened the gate to the City Isle (turn 5045), confirmed race, sign and class (turn 5047) and stood outside (turn 5049). The session ended as `exited` and the career went on to its next part, which is right. The verdict still says `unverified`: "no verified physical activation from the required interior to the exterior", with `exit_turn` empty and 0 of 10 samples outside.

**Likely cause:** the last question of the tutorial comes between the key press and the new place. The judge looks for the change of place right after the activation. The run also ends before ten samples outside have been taken.

**Harm:** only the label. The career does not use it.
