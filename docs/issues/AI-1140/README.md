**AI Play Issue** · seen in `batch1_knight_210` (turns 391, 392; raw incident #442)

## What happened
Urzara had 15,340 gold and wanted the last two furnishing sets in Novaroma, "House Lower Wall Hangings" and "House Upper Wall Hangings" (1,823 gold each). Both stood on the open page.
`buy` answered `not_bought` at once, twice, with 0 frames played. After that she went round the shop for 45 decisions: charmed the merchant, looked at other tabs, left and came back. At last both were bought, because the page then stood differently.

## Cause
Both rows stood at the lower edge of the page, half hidden. `ui/menus.rows` promises rows "in view", but it returned these as they were. `market._purchase` leaves rows at the edge alone, since a click there only scrolls. So nothing was done.

## Fix
`rows` brings a row at the edge into view first, in one turn of the wheel. That holds for everybody who uses it: buying, wearing, healing, brewing, mending.

## Not fixed
`buy` said `not_bought` without a reason, so the planner guessed (disposition, books tab, a dining set that does not exist).
