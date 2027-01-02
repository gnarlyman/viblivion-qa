**AI Play Issue (harness).** When the way a quest could go on is shut for good in this save, nobody says so. Incident 660.

- **Seen:** `batch1_knight_233` steps 181-214. Urzara went to Eridor again with Vampire Dust ("Information at a Price", stage 30), asked, heard only the old questions, then looked through Bloodcrust Cavern once more.
- **Cause in the game's data (no game fault):** her earlier answer "Yes, Bloodcrust Cavern" set `MG13Information.tipoff` to 1. Both lines of Eridor that lead to "Yes, here's some Vampire Dust." ask for `tipoff == 0`. What is left is to kill the hunters, which a lawful good character does not do. See AI-1227, which keeps the other characters from giving that answer.
- **What works:** the brake for quests that do not move held at step 212 ("leave it alone, look there again in 168 hours"), and the planner turned to other work. Cost: about 30 steps, and again after a week.
- **Open:** `play/dialogue_gates.py` does not read conditions on quest variables (`GetQuestVariable`, function 79). With them and the variables from the save (`quest_log.progress_now`) it can tell that no answer of a person can move a quest any more, and the quest can rest for good instead of for a week. First measure how many quests of the careers this touches.

## 2027-01-02, incident 807
Again about 38 steps in `batch1_knight_245`, 555 decisions since session 234. Counted in the six careers: talk that a quest variable has shut for good touches this quest only ("Work is Never Done" is shut for the day), so no reader for function 79. The cost came from the brake, which forgot its count: AI-1297, #603.
