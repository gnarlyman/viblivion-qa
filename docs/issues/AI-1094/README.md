**Harness / QA issue (AI play).** The user, 2026-12-31: "it keeps reexploring the same cave over and over ... IT NEEDS TO MAKE PROGRESS NOT DO THE SAME THING OVER AND OVER." Second layer after AI-1086; goes with AI-1087. Incident #313.

**What happens.** Each new plan knows nothing of the visits that earlier plans led to. Six careers, 2,610 recorded indoor visits, 91 hours indoors:

- 496 visits (9.7 hours) were the third or a later one to the same place, for the same quest, with no quest news, no new room and no service since the last result.
- 17 of these 496 brought news.
- Examples: Vitharn Keep for "Ghosts of Vitharn" 52 min (Veyra), House of Dementia for "The Lady of Paranoia" 42 min, Priory of the Nine 33 min (Elara), Swampy Cave (Urzara).

These figures come from a replay by place name, without the rest period. They are an upper bound for the time saved.

**Rule** (`play/quests/visits.py`, asked through `play/revisits.py`). For each quest, and as long as its journal entry stays the same, the save keeps the hours of the visits to each room that brought nothing. A result is: any quest went on, a room never seen before, a thing that was still wanted, a trade. Whoever comes out on the other side has only gone through. After two visits without a result the place rests for 24 game hours, then 48, and so on up to 30 days. A room not seen yet stays open. Somebody who keeps hours may be tried at another time of day.

- The planner reads the list (`been_there_for_nothing`), and a step that leads there fails with the reason.
- `onward` does not carry a trip on into such a place.
- The quest binds her no longer while a place of it rests.

**Not covered:** visits without a quest (gathering: AI-1087), places outdoors (`quest_spots.silent` covers those a quest points at), and visits that ended with a death, because the save before it is loaded.
