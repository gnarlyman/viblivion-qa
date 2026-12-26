# AI-528: Every start read the whole history of the character again

**AI Play / Session start** · fixed, checked in the game

Before the game opens, `checkpoints.clean_progress` checks that a save goes back to a clean new game. For Shara's saves it read 132
sessions with 15 GB of turns, 76 to 148 seconds each time. `situation-v1` had the same wait.

Fixed: the result is remembered for each run of whole sessions, under a key made of the checking code and the size and time of each file
it read. A changed file or changed code is checked again. The check fell from 119 to 3 seconds. In `rt_shara_03` she played 30 seconds after
the start.

Tests: `test_the_next_start_remembers_the_history_it_already_checked`, `test_a_changed_history_is_checked_again`.
