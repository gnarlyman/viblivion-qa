**AI Play Issue** (`quests/quest_things`). Raw incidents 285 and 286, `vanilla_new_evil_026`.

"Fingers of the Mountain, Part II" waits for the book that Teekeeus has locked away in his room (chest `00024A69`, Chorrol Mages Guild Living Quarters). `travel` with the quest's name led to the burnt body on Cloud Top, where the book had been once.

**Cause.** What a quest puts into a chest was read from its stage results only. Here the quest's own script does it: `if GetStage MG05Fingers == 100 ... MS19TeekeeusChest01.additem MG05FingersMiscBook`. With stage 200 it is Earana's chest in the Grey Mare instead.

**Fix.** Scripts are read as well, with the quest stage they ask for. Such a chest counts once that stage is reached, and then it is the only place; of several it is the one of the latest stage. The game data has two such things: this book, and the staff of "A Mage's Staff" (chest `00099A10`).
