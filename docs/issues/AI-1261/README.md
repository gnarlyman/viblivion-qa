# A topic with another answer since the quest moved on counted as heard, and chains of questions were booked under the greeting

**Domain:** AI play (harness). Not a game fault.

`vanilla_new_good_066` steps 868-879 and `vanilla_new_good_067` steps 7-30 (incident #266): "Order of the Virtuous Blood" stands at stage 80. Brienne can no longer get Roland Jenseric (`0001DB1D`) to talk: `nothing_new`, "You have given every answer, 3 times over".

## Causes
1. At stage 80 or later the topic "Vampire" has another answer (`0001E071`): "Are you going to kill me?", with "I'm not going to kill you." (stage 82). Brienne had heard "Vampire" before Roland's tale set stage 80. What is new was kept per person, and only from one talk to the next, so "Vampire" stayed heard and she said goodbye.
2. Since #537 (AI-1225) `talk.follow` booked nearly every chain of questions wrongly. The view is made twice after a step, the second time without the decision. That one took the same question for a new talk, put it under the greeting and counted passes twice. So Roland was "tired" after a single visit. Any person with a chain of questions could be shut off like this for 24 game hours.

## Fix
- `Gates.staged`: for each answer of a person to a topic, the quest stages it asks for. The book of talks notes which one she has had. Another one for an open quest is news, also within the same talk, and the list says `new_answer`.
- The same question looked at again changes nothing in the book.
- The stored books of 1 January are dropped, because their greeting rows are wrong.
- Somebody "tired" is asked once more for each state of her quests when one of the topics has another answer.

## Open
- Answers that depend on quest variables (condition 79) are still not read (AI-1241).
