# AI-232 · Keep clicked menu labels in the driver’s recent history

_Formerly H-426._

**Harness / QA Runner, build 135.** In `L5_terra_131`, decisions 95–100, Terra [opened Persuasion at 58](open.png), [returned to dialogue](done.png) and repeated that pair twice. [The third visit](again.png) still showed 58 and a capped free round. The next request’s recent history showed clicked indices 6, 1, 6, 1, 6, 1 without the labels. The driver gets only the current menu, where both indices refer to other choices after a transition.

Store the previous menu’s short visible label alongside its index in the same result that feeds recent history. A unique index and clicked outcome are required. Preserve the original model action, evidence for the audit and the distinction between a click and its effects. This applies across all menus. No extra selection or recovery is made.

The old summary failed the missing-label test. Controls reject a blocked selection, missing or ambiguous index and unrelated actions. Replaying decisions 93–100 through the session history yields Investigation, Stolen Painting and three successive Persuasion → Done pairs. This demonstrates the information available to a subsequent driver. The original run left the loop on its own at 101.
