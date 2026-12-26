# AI-758: rt-play could not begin a new character

**Type:** AI Play / rt-play. **Status:** fixed, seen in `start_03_001` (from the title screen to outside the sewers in 22 minutes, 397,000 input tokens). Found on 2026-12-26: "why is it pausing during ai thinking, is it using the rt-play feature?" "no. stop all. use rt-play all the way".

**Seen:** The first part of a career, character creation and the tutorial, ran in the old mode. There the game stands still for every decision. `life_01_001` needed 280 decisions, 1.8 million tokens and 55 minutes for it. 95 of the decisions were single clicks in the menus.

**Fix (`src/vibqa/play/creation.py`):**

- **One question:** While the intro runs, the planning model is asked once who the character is: name, race, sex, birthsign and class. It gets the words of the character file. The harness does every click after that.
- **Lost clicks:** A page that has just come up takes no click yet. The harness waits a moment first. It reads the question at the end ("Are you sure you want to be ...?") and answers No when it names something else.
- **Kept with the save:** The class and the birthsign are asked for much later. The answer is stored in every save node as `character_sheet`.
- **The prison cell:** The guards come in when the character stands in a box under the window (trigger `00097A3B`). The harness goes to the gate, waits until the prisoner across the hall has begun to talk, and then stands in that box. `life_01_001` needed nine tries to find it.
- **For every driver:** All of this hangs on `onward`, so the other modes get it too. When the model gives no usable answer three times, it has to pick the rows itself as before.
- **Career:** `vibqa play career NAME --decision-mode rt-play` plays the new game in `rt-play` too.

**Tests:** `tests/test_play_creation.py` plays through a copy of the menus, also with lost clicks. `tests/test_play_career.py` checks the command.
