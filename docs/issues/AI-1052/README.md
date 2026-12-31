**AI play issue** (raw incident #129, `batch1_good_191`).

"Travel to Althel's Ghost" was marked done because "Desideratus Annius' Ghost" had given all that was wanted. `quest_targets.done_with` compared only the last word of a name, and in "Ghosts of Vitharn" that word is "Ghost" for everybody.

**Fix:** a word that several people of the same quest share means none of them; any part that is theirs alone does. Test: `test_a_word_that_several_people_share_means_none_of_them`.
