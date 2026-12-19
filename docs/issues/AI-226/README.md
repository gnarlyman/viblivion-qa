# AI-226 · Visiting hours disappeared from dialogue recall

_Formerly H-420._

**Harness / QA Runner, build 135.** In Castle Chorrol `L5_terra_130` heard [the visiting hours](hours.png) on decisions 18 and 55. The steward said the Countess receives visitors from 08:00 to 18:00. Searches of the daily routine also suggested the Great Hall from 20:00 to midnight. A routine does not establish public availability. At 20 and 58 Terra queried `briefings` for the speaker. Both requests returned zero because the reply did not trigger a quest notice.

Remember up to 64 time-bearing replies by speaker and topic in the branch's contact memory. Require a verified conversation and a line in both the observed speech and the topic response. A newer answer replaces the old one. Keep quest notices and unfiltered quest history separate. A specific briefing query with no quest hit can recall the reported hours. When a unique schedule is available but a living actor search comes up empty, show a matching named topic with the schedule. The driver chooses whether and where to wait.

The original recording eventually used Wait for twelve hours on decisions 65–67. At 08:30 the Countess appeared in the loaded sample. Terra [spoke to her](morning.png) at 08:34. The pilot reached this decision without the change.

Replaying the original turns through the fix recovered the spoken line at 20 and 58, plus the nine evening misses at 21, 24, 33, 34, 38, 42, 49, 52 and 64. The test initially found nothing. Controls exclude unverified speech, a different person with a similar name and a superseded reply. No faster completion or game defect is claimed.
