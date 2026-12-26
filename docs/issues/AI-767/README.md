# AI-767: The page shows raw form ids in the plan's words

**Type:** AI Play / WebUI. **Status:** open. Found on 2026-12-26 in `start_03_001`.

**Seen:** "NEXT STEP of the plan: follow 00032A17", "ask 00032A17", "go to 00032A16". A reader cannot tell that this is Baurus or Glenroy. The planner's own text has them too ("the outdoor exit 0004BED7").

**Idea:** put the name from the senses in place of the id wherever a step is put into words (`rt_play/pilot.py`), and fall back to the id when no name is known.
